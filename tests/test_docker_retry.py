"""Docker 瞬时错误重试单测。"""
import docker

from infra.docker_retry import docker_call, is_transient_docker_error


class _Recorder:
    def __init__(self, failures, exception):
        self.failures = failures
        self.exception = exception
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exception
        return "ok"


class _FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code
        self.url = "http://docker/v1.47/containers/create"
        self.reason = "Simulated"


def _api_error(message, status_code=None):
    """构造 APIError：真实 SDK 里业务信息落在 explanation 上。"""
    if status_code is None:
        return docker.errors.APIError(message)
    return docker.errors.APIError(
        message, response=_FakeResponse(status_code), explanation=message
    )


def test_retries_transient_500_and_succeeds():
    recorder = _Recorder(failures=2, exception=_api_error("server error", 500))
    assert docker_call(recorder, label="test", attempts=3, sleep=lambda _: None) == "ok"
    assert recorder.calls == 3


def test_connection_reset_is_transient():
    recorder = _Recorder(failures=1, exception=_api_error("connection reset by peer"))
    assert docker_call(recorder, label="test", sleep=lambda _: None) == "ok"
    assert recorder.calls == 2


def test_client_error_is_not_retried():
    recorder = _Recorder(failures=1, exception=_api_error("No such image: alpine", 404))
    try:
        docker_call(recorder, label="test", sleep=lambda _: None)
    except docker.errors.APIError:
        pass
    assert recorder.calls == 1


def test_network_pool_exhausted_is_not_retried():
    """地址池耗尽不是抖动，重试只会拖慢失败，必须交给上层逻辑处理。"""
    exc = _api_error(
        "could not find an available, non-overlapping IPv4 address pool", 500
    )
    assert is_transient_docker_error(exc) is False


def test_name_conflict_is_not_retried():
    assert is_transient_docker_error(_api_error("Conflict. The name is already in use", 409)) is False


def test_not_found_is_not_retried():
    assert is_transient_docker_error(docker.errors.NotFound("no such container")) is False


def test_exhausted_attempts_raises_last_error():
    recorder = _Recorder(failures=99, exception=_api_error("server error", 503))
    try:
        docker_call(recorder, label="test", attempts=3, sleep=lambda _: None)
    except docker.errors.APIError:
        pass
    assert recorder.calls == 3
