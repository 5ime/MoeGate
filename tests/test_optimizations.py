"""热路径与重复链路优化的回归用例。

这些用例守的是"改对了要能一直对"的几处：
- 启动链路只剩一条，端口预留无论成功失败都要还回去；
- 同步入口消费生成器到底，不能被 GC 触发的 GeneratorExit 误回滚；
- SSE 名额在并发上限被改掉之后仍然还到原来那个信号量上；
- 流量取证不再卡在创建接口里，而是排到后台。
"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import docker
import pytest

from services.container import compose as compose_mod
from services.container import lifecycle
from services.container.compose import _build_port_bindings
from services.container.compose_volumes import resolve_compose_service_volumes
from services.container.container_create import launch_container


@pytest.fixture
def released_ports(monkeypatch):
    released = []
    monkeypatch.setattr(
        "services.container.container_create.release_port",
        released.append,
    )
    return released


def test_launch_container_releases_ports_on_success(released_ports):
    client = MagicMock()
    container = client.containers.create.return_value

    result = launch_container(client, {"image": "x", "name": "c"}, reserved_ports=[21001, 21002])

    assert result is container
    assert released_ports == [21001, 21002]
    container.start.assert_called_once()


def test_launch_container_releases_ports_when_create_fails(released_ports):
    client = MagicMock()
    client.containers.create.side_effect = docker.errors.APIError("boom")

    with pytest.raises(docker.errors.APIError):
        launch_container(client, {"image": "x", "name": "c"}, reserved_ports=[21001])

    assert released_ports == [21001]


def test_launch_container_removes_half_started_container(released_ports):
    client = MagicMock()
    container = client.containers.create.return_value
    container.start.side_effect = docker.errors.APIError("cannot start")

    with pytest.raises(docker.errors.APIError):
        launch_container(client, {"image": "x", "name": "c"}, reserved_ports=[21003])

    assert released_ports == [21003]
    container.remove.assert_called_once_with(force=True)


def test_launch_container_wraps_error_when_requested(released_ports):
    class Boom(Exception):
        pass

    client = MagicMock()
    client.containers.create.side_effect = docker.errors.APIError("boom")

    with pytest.raises(Boom):
        launch_container(
            client,
            {"image": "x", "name": "c"},
            reserved_ports=[21004],
            wrap_error=lambda message: Boom(message),
        )

    assert released_ports == [21004]


def test_sync_compose_start_does_not_rollback_created_containers(monkeypatch, tmp_path):
    """同步入口若中途 return，生成器被 GC 时会触发回滚，把刚建好的容器删掉。"""
    compose_file = tmp_path / "docker-compose.yml"
    compose_file.write_text("services:\n  web:\n    image: nginx:alpine\n", encoding="utf-8")

    client = MagicMock()
    container = MagicMock()
    container.id = "cid"
    container.name = "cname"
    manager = MagicMock()

    monkeypatch.setattr(compose_mod, "ensure_client", lambda: client)
    monkeypatch.setattr(compose_mod, "get_container_manager", lambda: manager)
    monkeypatch.setattr(compose_mod, "_ensure_compose_networks", lambda **kwargs: ({}, []))
    monkeypatch.setattr(compose_mod, "process_service_ports", lambda *a, **k: [])
    monkeypatch.setattr(compose_mod, "resolve_compose_service_volumes", lambda *a, **k: {})
    monkeypatch.setattr(compose_mod, "create_container_from_service", lambda *a, **k: container)
    monkeypatch.setattr(compose_mod, "get_container_info", lambda *a, **k: {})

    data = compose_mod.start_from_compose(str(compose_file), "uid-1", 600, {})

    assert data["compose_project_id"] == "uid-1"
    assert data["compose_service"] == "web"
    container.remove.assert_not_called()
    manager.set_timer.assert_called_once()


def test_sse_slot_returns_to_the_semaphore_it_was_taken_from(monkeypatch):
    from core import sse_helpers

    monkeypatch.setattr(sse_helpers.config, "SSE_MAX_CONCURRENT_STREAMS", 2)
    monkeypatch.setattr(sse_helpers, "_slot_semaphore", None)
    monkeypatch.setattr(sse_helpers, "_slot_limit", 0)
    monkeypatch.setattr(sse_helpers, "_active_streams", 0)
    monkeypatch.setattr(sse_helpers, "_slot_local", __import__("threading").local())

    assert sse_helpers.try_acquire_stream_slot()
    original = sse_helpers._slot_semaphore
    assert original is not None

    # 运行期把并发上限改小：release 必须还回原来那个信号量
    monkeypatch.setattr(sse_helpers.config, "SSE_MAX_CONCURRENT_STREAMS", 1)
    sse_helpers.release_stream_slot()

    assert sse_helpers.active_stream_count() == 0
    assert original.acquire(blocking=False)
    assert original.acquire(blocking=False)  # 两个名额都回来了，没有泄漏
    original.release()
    original.release()


def test_traffic_capture_is_scheduled_instead_of_blocking(monkeypatch):
    submitted = []
    monkeypatch.setattr(lifecycle, "_submit_traffic_capture", submitted.append)
    app_config = SimpleNamespace(ENABLE_TRAFFIC_CAPTURE=True, TRAFFIC_CAPTURE_DEFAULT=False)

    payload = {"container_id": "c1", "container_name": "c1"}
    lifecycle._apply_traffic_capture(
        payload,
        app_config,
        {"traffic_capture": True, "traffic_capture_services": None},
    )

    assert payload["traffic_capture"] == {"enabled": True, "status": "starting"}
    assert submitted == [["c1"]]


def test_traffic_capture_off_is_reported_honestly(monkeypatch):
    submitted = []
    monkeypatch.setattr(lifecycle, "_submit_traffic_capture", submitted.append)
    app_config = SimpleNamespace(ENABLE_TRAFFIC_CAPTURE=True, TRAFFIC_CAPTURE_DEFAULT=False)

    payload = {"container_id": "c1"}
    lifecycle._apply_traffic_capture(
        payload,
        app_config,
        {"traffic_capture": False, "traffic_capture_services": None},
    )

    assert payload["traffic_capture"] == {"enabled": False}
    assert submitted == []


def test_traffic_capture_services_only_starts_selected(monkeypatch):
    submitted = []
    monkeypatch.setattr(lifecycle, "_submit_traffic_capture", submitted.append)
    app_config = SimpleNamespace(ENABLE_TRAFFIC_CAPTURE=True, TRAFFIC_CAPTURE_DEFAULT=False)

    payload = [
        {"container_id": "c-web", "compose_service": "web"},
        {"container_id": "c-db", "compose_service": "db"},
    ]
    lifecycle._apply_traffic_capture(
        payload,
        app_config,
        {"traffic_capture": True, "traffic_capture_services": ["web"]},
    )

    assert payload[0]["traffic_capture"] == {"enabled": True, "status": "starting"}
    assert payload[1]["traffic_capture"] == {"enabled": False}
    assert submitted == [["c-web"]]


def test_missing_bind_dir_is_created_like_compose(monkeypatch, tmp_path):
    from utils import path_validator

    monkeypatch.setattr(path_validator.config, "ALLOWED_BASE_DIR", str(tmp_path))
    compose_file = tmp_path / "docker-compose.yml"
    compose_file.write_text("services: {}\n", encoding="utf-8")

    resolved = resolve_compose_service_volumes(
        str(compose_file),
        "web",
        {"volumes": ["./data:/data"]},
    )

    assert (tmp_path / "data").is_dir()
    assert resolved == {str(tmp_path / "data"): {"bind": "/data", "mode": "rw"}}


def test_missing_bind_file_still_errors(monkeypatch, tmp_path):
    from core.exceptions import ValidationError
    from utils import path_validator

    monkeypatch.setattr(path_validator.config, "ALLOWED_BASE_DIR", str(tmp_path))
    compose_file = tmp_path / "docker-compose.yml"
    compose_file.write_text("services: {}\n", encoding="utf-8")

    # 带扩展名的缺失更像配置写错，不能默默建一个同名目录
    with pytest.raises(ValidationError):
        resolve_compose_service_volumes(str(compose_file), "web", {"volumes": ["./flag.txt:/flag"]})


def test_port_bindings_keep_ip_prefixed_specs_and_skip_duplicates():
    bindings, ports = _build_port_bindings(
        ["127.0.0.1:8080:80", "8081:80", "9000:9000/udp"],
        "web",
    )

    assert bindings == {"80": (None, "8080"), "9000/udp": (None, "9000")}
    assert ports == [8080, 9000]


def test_lifecycle_store_survives_corrupt_file(tmp_path):
    """半截文件（断电典型产物）不该让所有容器丢掉到期时间。"""
    import json

    from utils.lifecycle_store import LifecycleStore

    base = tmp_path
    (base / ".moegate").mkdir()
    (base / ".moegate" / "lifecycle.json").write_text('{"c1": {"expires_at": 1', encoding="utf-8")

    store = LifecycleStore(str(base))
    assert store.get("c1") is None  # 读不出来就当作没有，而不是抛异常

    store.upsert("c2", expires_at=123)
    assert store.get("c2") == {"expires_at": 123}
    assert json.loads((base / ".moegate" / "lifecycle.json").read_text(encoding="utf-8"))["c2"]["expires_at"] == 123


def test_atomic_json_leaves_no_temp_files(tmp_path):
    from utils.atomic_json import write_json_atomic

    target = tmp_path / "sub" / "state.json"
    write_json_atomic(str(target), {"a": 1})
    write_json_atomic(str(target), {"a": 2})

    assert [p.name for p in (tmp_path / "sub").iterdir()] == ["state.json"]
    assert '"a": 2' in target.read_text(encoding="utf-8")


def test_capture_index_is_recovered_from_directory_name(monkeypatch):
    """captures.json 丢了之后，按目录名（= 容器/项目 UUID）反查归属。"""
    from unittest.mock import MagicMock

    from services.container import tap

    container = MagicMock()
    container.id = "11111111-2222-4333-8444-555555555555"
    container.name = "11111111-2222-4333-8444-555555555555"
    container.attrs = {"Config": {"Labels": {"moegate.managed": "true"}}}

    client = MagicMock()
    client.containers.get.side_effect = Exception("not found")
    client.containers.list.return_value = [container]

    recorded = []
    store = MagicMock()
    store.record.side_effect = lambda *args: recorded.append(args)
    monkeypatch.setattr(tap, "get_capture_store", lambda: store)

    key = tap._recover_capture_key(client, str(container.id))
    assert key == str(container.id)
    assert recorded and recorded[0][0] == container.id


def test_capture_index_recovery_ignores_unknown_names(monkeypatch):
    from unittest.mock import MagicMock

    from services.container import tap

    client = MagicMock()
    monkeypatch.setattr(tap, "get_capture_store", lambda: MagicMock())
    assert tap._recover_capture_key(client, "moectf_dedecms") is None


def test_lifecycle_store_survives_corrupt_file(tmp_path):
    """半截文件（断电典型产物）不该让所有容器丢掉到期时间。"""
    import json

    from utils.lifecycle_store import LifecycleStore

    base = tmp_path
    (base / ".moegate").mkdir()
    (base / ".moegate" / "lifecycle.json").write_text('{"c1": {"expires_at": 1', encoding="utf-8")

    store = LifecycleStore(str(base))
    assert store.get("c1") is None  # 读不出来就当作没有，而不是抛异常

    store.upsert("c2", expires_at=123)
    assert store.get("c2") == {"expires_at": 123}
    assert json.loads((base / ".moegate" / "lifecycle.json").read_text(encoding="utf-8"))["c2"]["expires_at"] == 123


def test_atomic_json_leaves_no_temp_files(tmp_path):
    from utils.atomic_json import write_json_atomic

    target = tmp_path / "sub" / "state.json"
    write_json_atomic(str(target), {"a": 1})
    write_json_atomic(str(target), {"a": 2})

    assert [p.name for p in (tmp_path / "sub").iterdir()] == ["state.json"]
    assert '"a": 2' in target.read_text(encoding="utf-8")


def test_capture_index_is_recovered_from_directory_name(monkeypatch):
    """captures.json 丢了之后，按目录名（= 容器/项目 UUID）反查归属。"""
    from unittest.mock import MagicMock

    from services.container import tap

    container = MagicMock()
    container.id = "11111111-2222-4333-8444-555555555555"
    container.name = "11111111-2222-4333-8444-555555555555"
    container.attrs = {"Config": {"Labels": {"moegate.managed": "true"}}}

    client = MagicMock()
    client.containers.get.side_effect = Exception("not found")
    client.containers.list.return_value = [container]

    recorded = []
    store = MagicMock()
    store.record.side_effect = lambda *args: recorded.append(args)
    monkeypatch.setattr(tap, "get_capture_store", lambda: store)

    key = tap._recover_capture_key(client, str(container.id))
    assert key == str(container.id)
    assert recorded and recorded[0][0] == container.id


def test_capture_index_recovery_ignores_unknown_names(monkeypatch):
    from unittest.mock import MagicMock

    from services.container import tap

    client = MagicMock()
    monkeypatch.setattr(tap, "get_capture_store", lambda: MagicMock())
    assert tap._recover_capture_key(client, "moectf_dedecms") is None


def test_dockerfile_lint_flags_escaped_sed_separator(tmp_path):
    from utils.dockerfile_lint import check_dockerfile

    bad = tmp_path / "Dockerfile"
    bad.write_text("FROM alpine\nRUN sed -i 's\\|a\\|b\\|g' /etc/x\n", encoding="utf-8")
    assert any("sed" in item.message for item in check_dockerfile(str(bad)))

    ok = tmp_path / "Dockerfile.ok"
    ok.write_text("FROM alpine\nRUN sed -i 's#a#b#g' /etc/x\n", encoding="utf-8")
    assert check_dockerfile(str(ok)) == []


def test_dockerfile_lint_flags_entrypoint_without_exec_bit(tmp_path):
    from utils.dockerfile_lint import check_dockerfile

    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        "FROM php\nCOPY ./s/docker-entrypoint.sh /docker-entrypoint.sh\n"
        "ENTRYPOINT [ \"/docker-entrypoint.sh\" ]\n",
        encoding="utf-8",
    )
    warnings = check_dockerfile(str(dockerfile))
    assert any("chmod" in item.message for item in warnings)


def test_unhealthy_container_raises_alert(monkeypatch):
    from utils import container_manager, notify

    sent = []
    monkeypatch.setattr(notify, "notify_container_unhealthy", lambda *a, **k: sent.append((a, k)))

    container = MemoryMock()
    container.id = "c1"
    container.name = "c1"
    container.attrs = {
        "State": {"Status": "exited", "ExitCode": 137},
        "Config": {"Labels": {"moegate.owner": "moectf/alice"}},
    }
    container_manager._report_unhealthy(container)

    assert sent and sent[0][0][0] == "c1"
    assert sent[0][1]["exit_code"] == 137
    assert sent[0][1]["owner"] == "moectf/alice"


def test_healthy_container_is_quiet(monkeypatch):
    from utils import container_manager, notify

    sent = []
    monkeypatch.setattr(notify, "notify_container_unhealthy", lambda *a, **k: sent.append(a))

    container = MemoryMock()
    container.id = "c1"
    container.name = "c1"
    container.attrs = {"State": {"Status": "running", "Health": {"Status": "healthy"}}}
    container_manager._report_unhealthy(container)
    assert sent == []


class MemoryMock:
    """轻量替身：只保留 __dict__，避免 MagicMock 的 attrs 自动造属性。"""

    def __init__(self):
        self.__dict__["attrs"] = {}


def test_dockerfile_lint_flags_escaped_sed_separator(tmp_path):
    from utils.dockerfile_lint import check_dockerfile

    bad = tmp_path / "Dockerfile"
    bad.write_text("FROM alpine\nRUN sed -i 's\\|a\\|b\\|g' /etc/x\n", encoding="utf-8")
    assert any("sed" in item.message for item in check_dockerfile(str(bad)))

    ok = tmp_path / "Dockerfile.ok"
    ok.write_text("FROM alpine\nRUN sed -i 's#a#b#g' /etc/x\n", encoding="utf-8")
    assert check_dockerfile(str(ok)) == []


def test_dockerfile_lint_flags_entrypoint_without_exec_bit(tmp_path):
    from utils.dockerfile_lint import check_dockerfile

    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        "FROM php\nCOPY ./s/docker-entrypoint.sh /docker-entrypoint.sh\n"
        "ENTRYPOINT [ \"/docker-entrypoint.sh\" ]\n",
        encoding="utf-8",
    )
    warnings = check_dockerfile(str(dockerfile))
    assert any("chmod" in item.message for item in warnings)


def test_unhealthy_container_raises_alert(monkeypatch):
    from utils import container_manager, notify

    sent = []
    monkeypatch.setattr(notify, "notify_container_unhealthy", lambda *a, **k: sent.append((a, k)))

    container = MemoryMock()
    container.id = "c1"
    container.name = "c1"
    container.attrs = {
        "State": {"Status": "exited", "ExitCode": 137},
        "Config": {"Labels": {"moegate.owner": "moectf/alice"}},
    }
    container_manager._report_unhealthy(container)

    assert sent and sent[0][0][0] == "c1"
    assert sent[0][1]["exit_code"] == 137
    assert sent[0][1]["owner"] == "moectf/alice"


def test_healthy_container_is_quiet(monkeypatch):
    from utils import container_manager, notify

    sent = []
    monkeypatch.setattr(notify, "notify_container_unhealthy", lambda *a, **k: sent.append(a))

    container = MemoryMock()
    container.id = "c1"
    container.name = "c1"
    container.attrs = {"State": {"Status": "running", "Health": {"Status": "healthy"}}}
    container_manager._report_unhealthy(container)
    assert sent == []


class MemoryMock:
    """轻量替身：只保留 __dict__，避免 MagicMock 的 attrs 自动造属性。"""

    def __init__(self):
        self.__dict__["attrs"] = {}


def test_allowed_base_dir_keeps_posix_absolute_path(monkeypatch):
    """Windows 上 `os.path.isabs('/live/base')` 是 False，旧逻辑会拼成 `<src>/E:/...`。

    容器内跑 docker-compose 时必然踩到：compose 会把 `/live` 转成 `E:/.../live`
    再作为 ALLOWED_BASE_DIR 传进来，节点随即对所有路径校验失败。
    """
    from config.settings import _is_absolute_base_dir

    assert _is_absolute_base_dir("/live/base")
    assert _is_absolute_base_dir("/data/containers")
    assert _is_absolute_base_dir("C://data//containers")
    assert _is_absolute_base_dir("C:/data/containers")
    assert not _is_absolute_base_dir("containers")
    assert not _is_absolute_base_dir("./containers")


def test_capture_status_rejects_foreign_container(monkeypatch):
    from unittest.mock import MagicMock

    from flask import Flask, g

    from config import config
    from middleware import identity as id_mod
    from services.container import tap

    monkeypatch.setattr(config, "MOEGATE_NODE_SECRET", "Nq8vLc3Ht7Ry2Wm9ZfK4Pd1Xb6Js5Ag0")
    monkeypatch.setattr(config, "MOEGATE_ENFORCE_OWNERSHIP", True)

    other = MagicMock()
    other.id = "c2"
    other.attrs = {"Config": {"Labels": {"moegate.managed": "true", "moegate.owner": "moectf/bob"}}}
    client = MagicMock()
    client.containers.get.return_value = other
    monkeypatch.setattr(tap, "ensure_client", lambda: client)

    app = Flask(__name__)
    with app.test_request_context():
        g.identity = id_mod.Identity(user="alice", realm="moectf")
        with pytest.raises(Exception) as exc:
            tap.get_capture_status("c2")
    assert getattr(exc.value, "code", None) == 404


def test_allowed_base_dir_keeps_posix_absolute_path(monkeypatch):
    """Windows 上 `os.path.isabs('/live/base')` 是 False，旧逻辑会拼成 `<src>/E:/...`。

    容器内跑 docker-compose 时必然踩到：compose 会把 `/live` 转成 `E:/.../live`
    再作为 ALLOWED_BASE_DIR 传进来，节点随即对所有路径校验失败。
    """
    from config.settings import _is_absolute_base_dir

    assert _is_absolute_base_dir("/live/base")
    assert _is_absolute_base_dir("/data/containers")
    assert _is_absolute_base_dir("C://data//containers")
    assert _is_absolute_base_dir("C:/data/containers")
    assert not _is_absolute_base_dir("containers")
    assert not _is_absolute_base_dir("./containers")


def test_capture_status_rejects_foreign_container(monkeypatch):
    from unittest.mock import MagicMock

    from flask import Flask, g

    from config import config
    from middleware import identity as id_mod
    from services.container import tap

    monkeypatch.setattr(config, "MOEGATE_NODE_SECRET", "Nq8vLc3Ht7Ry2Wm9ZfK4Pd1Xb6Js5Ag0")
    monkeypatch.setattr(config, "MOEGATE_ENFORCE_OWNERSHIP", True)

    other = MagicMock()
    other.id = "c2"
    other.attrs = {"Config": {"Labels": {"moegate.managed": "true", "moegate.owner": "moectf/bob"}}}
    client = MagicMock()
    client.containers.get.return_value = other
    monkeypatch.setattr(tap, "ensure_client", lambda: client)

    app = Flask(__name__)
    with app.test_request_context():
        g.identity = id_mod.Identity(user="alice", realm="moectf")
        with pytest.raises(Exception) as exc:
            tap.get_capture_status("c2")
    assert getattr(exc.value, "code", None) == 404


def test_pull_timeout_is_configurable(monkeypatch):
    from services.container import image_workflow

    monkeypatch.setenv("IMAGE_PULL_TIMEOUT_SEC", "45")
    assert image_workflow._pull_timeout_seconds() == 45.0
    monkeypatch.setenv("IMAGE_PULL_TIMEOUT_SEC", "abc")
    assert image_workflow._pull_timeout_seconds() == float(image_workflow._DEFAULT_PULL_TIMEOUT)
    monkeypatch.setenv("IMAGE_PULL_TIMEOUT_SEC", "0")
    assert image_workflow._pull_timeout_seconds() == float(image_workflow._DEFAULT_PULL_TIMEOUT)


def test_build_reuses_existing_tag_when_enabled(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from services.container import image_workflow

    dockerfile_dir = tmp_path / "chal"
    dockerfile_dir.mkdir()
    (dockerfile_dir / "Dockerfile").write_text("FROM alpine\n", encoding="utf-8")

    existing = MagicMock()
    existing.id = "sha256:reuse"
    existing.tags = ["chal:latest"]

    client = MagicMock()
    client.images.get.return_value = existing
    monkeypatch.setattr(image_workflow, "ensure_client", lambda: client)
    monkeypatch.setattr(image_workflow, "register_managed_image", lambda *a, **k: None)
    monkeypatch.setattr(image_workflow.default_config, "ALLOW_BUILD_IMAGE_REUSE", True)

    image = image_workflow.build_or_get_image(str(dockerfile_dir), "chal:latest")
    assert image is existing
    client.images.build.assert_not_called()


def test_build_force_rebuilds_when_reuse_disabled(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from services.container import image_workflow

    dockerfile_dir = tmp_path / "chal"
    dockerfile_dir.mkdir()
    (dockerfile_dir / "Dockerfile").write_text("FROM alpine\n", encoding="utf-8")

    built = MagicMock()
    built.id = "sha256:new"
    built.tags = ["chal:latest"]

    client = MagicMock()
    client.images.build.return_value = (built, [])
    monkeypatch.setattr(image_workflow, "ensure_client", lambda: client)
    monkeypatch.setattr(image_workflow, "register_managed_image", lambda *a, **k: None)
    monkeypatch.setattr(image_workflow.default_config, "ALLOW_BUILD_IMAGE_REUSE", False)
    monkeypatch.setattr(image_workflow.default_config, "DISABLE_DOCKER_CREDENTIALS", False)

    image = image_workflow.build_or_get_image(str(dockerfile_dir), "chal:latest")
    assert image is built
    client.images.build.assert_called_once()
    client.images.get.assert_not_called()


def test_pull_times_out_instead_of_hanging(monkeypatch):
    """仓库不可达时同步拉取必须抛错，而不是挂到调用方 HTTP 超时。"""
    import threading
    from unittest.mock import MagicMock

    from core.exceptions import ImageBuildError
    from services.container import image_workflow

    monkeypatch.setenv("IMAGE_PULL_TIMEOUT_SEC", "0.3")
    release = threading.Event()

    client = MagicMock()
    client.images.pull.side_effect = lambda *a, **k: (release.wait(5), MagicMock())[1]

    with pytest.raises(ImageBuildError) as exc:
        image_workflow._pull_with_timeout(client, "slow:image", {})
    release.set()
    assert "超时" in exc.value.message
