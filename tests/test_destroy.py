from unittest.mock import MagicMock

from utils import destroy


def test_destroy_container_checks_compose_network_cleanup(monkeypatch):
    container = MagicMock()
    container.name = "compose-service"
    container.attrs = {
        "Config": {"Labels": {"moegate.compose_project_id": "project-1"}},
        "NetworkSettings": {"Ports": {}},
    }
    manager = MagicMock()
    manager.remove_container.return_value = container
    monkeypatch.setattr(destroy, "get_container_manager", lambda: manager)
    cleanup = MagicMock()
    monkeypatch.setattr(destroy, "_remove_compose_networks", cleanup)

    ok, _image_result = destroy.destroy_container("container-1")

    assert ok is True
    container.remove.assert_called_once_with(force=True)
    cleanup.assert_called_once_with("project-1")


def test_remove_compose_networks_keeps_networks_with_attached_containers(monkeypatch):
    idle_network = MagicMock()
    idle_network.id = "network-idle"
    idle_network.name = "project-1_default"
    idle_network.attrs = {"Containers": {}}

    busy_network = MagicMock()
    busy_network.id = "network-busy"
    busy_network.name = "project-1_backend"
    busy_network.attrs = {"Containers": {"container-1": {}}}

    client = MagicMock()
    client.networks.list.return_value = [idle_network, busy_network]
    monkeypatch.setattr(destroy, "ensure_client", lambda: client)

    removed = destroy._remove_compose_networks("project-1")

    assert removed == ["project-1_default"]
    idle_network.remove.assert_called_once_with()
    busy_network.remove.assert_not_called()

def _manager_with(container):
    manager = MagicMock()
    manager.remove_container.return_value = container
    return manager


def test_destroy_reports_failure_when_remove_fails(monkeypatch):
    """容器没删掉就不能报成功，否则上层会误以为可以继续清理项目网络。"""
    from docker.errors import APIError

    container = MagicMock()
    container.name = "student-1"
    container.attrs = {"Config": {"Labels": {}}, "NetworkSettings": {"Ports": {}}}
    container.remove.side_effect = APIError("removal failed")
    monkeypatch.setattr(destroy, "get_container_manager", lambda: _manager_with(container))

    ok, _image_result = destroy.destroy_container("container-1")
    assert ok is False


def test_destroy_reports_success_when_container_already_gone(monkeypatch):
    """容器本来就不存在，属于幂等成功，不能报失败。"""
    from docker.errors import NotFound

    container = MagicMock()
    container.name = "student-1"
    container.attrs = {"Config": {"Labels": {}}, "NetworkSettings": {"Ports": {}}}
    container.remove.side_effect = NotFound("gone")
    monkeypatch.setattr(destroy, "get_container_manager", lambda: _manager_with(container))

    ok, _image_result = destroy.destroy_container("container-1")
    assert ok is True


def test_destroy_task_status_failed_when_destroy_returns_false(monkeypatch):
    monkeypatch.setattr(
        destroy,
        "destroy_container",
        lambda cid, delete_image=False: (False, {"image_id": None, "image_deleted": False, "image_delete_error": None}),
    )

    task = destroy.submit_destroy_task("container-1")

    assert task["status"] in {"pending", "running", "failed"}
    deadline = destroy.time.monotonic() + 5
    while destroy.time.monotonic() < deadline:
        if destroy.get_destroy_task_status("container-1")["status"] == "failed":
            break
        destroy.time.sleep(0.05)

    assert destroy.get_destroy_task_status("container-1")["status"] == "failed"
