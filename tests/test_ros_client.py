from ros1_tui_tunner.ros_backend import NodeTarget, RospyBackend
from ros1_tui_tunner.yaml_store import ParamEntry


class FakeTransport:
    def __init__(
        self,
        services,
        service_types,
        params,
        reload_result=(True, "ok"),
        raise_on_reload=False,
    ):
        self.services = services
        self.service_types = service_types
        self.params = params
        self.reload_result = reload_result
        self.raise_on_reload = raise_on_reload
        self.set_calls = []
        self.reload_calls = []

    def get_service_list(self):
        return self.services

    def get_service_type(self, srv):
        return self.service_types.get(srv)

    def get_param(self, key, default=None):
        return self.params.get(key, default)

    def set_param(self, key, value):
        self.set_calls.append((key, value))
        self.params[key] = value

    def call_trigger(self, srv):
        self.reload_calls.append(srv)
        if self.raise_on_reload:
            raise RuntimeError("service unavailable")
        return self.reload_result


def test_discover_tunable_nodes_filters_trigger_reload_services():
    transport = FakeTransport(
        services=[
            "/earthblock_detection/reload_params",
            "/skyblock_detection/reload_params",
            "/lidar_filter/set_parameters",
            "/other/set_logger_level",
            "/custom/reload_params",
        ],
        service_types={
            "/earthblock_detection/reload_params": "std_srvs/Trigger",
            "/skyblock_detection/reload_params": "std_srvs/Trigger",
            "/lidar_filter/set_parameters": "dynamic_reconfigure/Reconfigure",
            "/custom/reload_params": "std_srvs/Empty",
        },
        params={"/earthblock_detection/config_file": "/ws/config/earthblock_detection.yaml"},
    )
    backend = RospyBackend(transport=transport)
    nodes = backend.discover_tunable_nodes()

    assert nodes == [
        NodeTarget("/earthblock_detection", "/earthblock_detection/reload_params", "/ws/config/earthblock_detection.yaml"),
        NodeTarget("/skyblock_detection", "/skyblock_detection/reload_params", None),
    ]


def test_set_and_reload_pushes_namespaced_params_and_calls_trigger():
    transport = FakeTransport(services=[], service_types={}, params={}, reload_result=(True, "Reloaded"))
    backend = RospyBackend(transport=transport)

    ok, msg = backend.set_and_reload("/earthblock_detection", {"clustering/eps": 0.08, "pose/flip_normal": True})
    assert ok is True
    assert msg == "Reloaded"
    assert ("/earthblock_detection/clustering/eps", 0.08) in transport.set_calls
    assert ("/earthblock_detection/pose/flip_normal", True) in transport.set_calls
    assert transport.reload_calls == ["/earthblock_detection/reload_params"]


def test_set_and_reload_handles_service_failure_gracefully():
    transport = FakeTransport(services=[], service_types={}, params={}, raise_on_reload=True)
    backend = RospyBackend(transport=transport)

    ok, msg = backend.set_and_reload("/earthblock_detection", {"clustering/eps": 0.08})
    assert ok is False
    assert "service unavailable" in msg


def test_fetch_live_values_reads_existing_server_overrides():
    entry = ParamEntry(("clustering", "eps"), "clustering/eps", "eps", "clustering", 0.06, 0.06, "float")
    transport = FakeTransport(services=[], service_types={}, params={"/earthblock_detection/clustering/eps": 0.09})
    backend = RospyBackend(transport=transport)

    live = backend.fetch_live_values("/earthblock_detection", [entry])
    assert live == {"clustering/eps": 0.09}


def test_set_and_reload_rejects_unsupported_mode():
    backend = RospyBackend(transport=FakeTransport(services=[], service_types={}, params={}))
    ok, msg = backend.set_and_reload("/node", {"a": 1}, mode="invalid_mode")
    assert ok is False
    assert "Unsupported" in msg

    ok_dyn, msg_dyn = backend.set_and_reload("/node", {"a": 1}, mode="dynamic_reconfigure")
    assert ok_dyn is False
    assert "Unsupported" in msg_dyn
