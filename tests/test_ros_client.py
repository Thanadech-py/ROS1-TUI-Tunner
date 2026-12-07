import sys
import types

import pytest

from ros1_tui_tunner.ros_backend import NodeTarget, RospyBackend, _Ros1Transport
from ros1_tui_tunner.yaml_store import ParamEntry


class FakeTransport:
    def __init__(
        self,
        services,
        service_types,
        params,
        reload_result=(True, "ok"),
        raise_on_reload=False,
        dyn_descriptions=None,
        dyn_config=None,
        raise_on_dyn=False,
    ):
        self.services = services
        self.service_types = service_types
        self.params = params
        self.reload_result = reload_result
        self.raise_on_reload = raise_on_reload
        self.dyn_descriptions = dyn_descriptions or []
        self.dyn_config = dyn_config or {}
        self.raise_on_dyn = raise_on_dyn
        self.set_calls = []
        self.reload_calls = []
        self.dyn_update_calls = []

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

    def get_dynamic_reconfigure_state(self, namespace):
        if self.raise_on_dyn:
            raise RuntimeError("dynamic_reconfigure unavailable")
        return self.dyn_descriptions, self.dyn_config

    def update_dynamic_reconfigure(self, namespace, updates):
        self.dyn_update_calls.append((namespace, dict(updates)))
        if self.raise_on_dyn:
            raise RuntimeError("dynamic_reconfigure unavailable")
        self.dyn_config.update(updates)
        return dict(self.dyn_config)


def test_discover_tunable_nodes_filters_trigger_reload_services():
    transport = FakeTransport(
        services=[
            "/earthblock_detection/reload_params",
            "/skyblock_detection/reload_params",
            "/other/set_logger_level",
            "/custom/reload_params",
        ],
        service_types={
            "/earthblock_detection/reload_params": "std_srvs/Trigger",
            "/skyblock_detection/reload_params": "std_srvs/Trigger",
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


def test_discover_finds_both_reload_params_and_dynamic_reconfigure():
    transport = FakeTransport(
        services=[
            "/earthblock_detection/reload_params",
            "/earthblock_detection/set_parameters",
            "/lidar_filter/set_parameters",
            "/other/set_parameters",
        ],
        service_types={
            "/earthblock_detection/reload_params": "std_srvs/Trigger",
            "/earthblock_detection/set_parameters": "dynamic_reconfigure/Reconfigure",
            "/lidar_filter/set_parameters": "dynamic_reconfigure/Reconfigure",
            "/other/set_parameters": "std_srvs/Empty",
        },
        params={"/earthblock_detection/config_file": "/ws/config/earthblock_detection.yaml"},
    )
    backend = RospyBackend(transport=transport)
    nodes = backend.discover_tunable_nodes()

    assert nodes == [
        NodeTarget(
            "/earthblock_detection",
            "/earthblock_detection/reload_params",
            "/ws/config/earthblock_detection.yaml",
            mode="reload_params",
        ),
        NodeTarget(
            "/lidar_filter",
            "/lidar_filter/set_parameters",
            None,
            mode="dynamic_reconfigure",
        ),
    ]


def test_dynamic_reconfigure_load_and_update():
    transport = FakeTransport(
        services=[],
        service_types={},
        params={},
        dyn_descriptions=[
            {
                "name": "gain",
                "type": "double",
                "min": 0.0,
                "max": 10.0,
                "default": 1.0,
                "description": "Filter gain",
            },
            {
                "name": "window",
                "type": "int",
                "min": 1,
                "max": 20,
                "default": 5,
                "description": "Window size",
            },
            {
                "name": "enabled",
                "type": "bool",
                "min": False,
                "max": True,
                "default": True,
                "description": "Enable filter",
            },
            {
                "name": "frame_id",
                "type": "str",
                "min": "",
                "max": "",
                "default": "laser",
                "description": "Sensor frame",
            },
        ],
        dyn_config={"gain": 2.5, "window": 7, "enabled": False, "frame_id": "base_scan", "groups": {}},
    )
    backend = RospyBackend(transport=transport)

    entries = backend.load_dynamic_reconfigure_entries("/lidar_filter")
    by_key = {e.dotted_key: e for e in entries}

    assert by_key["gain"].value_type == "float"
    assert by_key["gain"].value == 2.5
    assert by_key["gain"].original_value == 2.5
    assert by_key["gain"].min_val == 0.0
    assert by_key["gain"].max_val == 10.0
    assert by_key["gain"].description == "Filter gain"

    assert by_key["window"].value_type == "int"
    assert by_key["window"].value == 7
    assert by_key["window"].min_val == 1.0
    assert by_key["window"].max_val == 20.0

    assert by_key["enabled"].value_type == "bool"
    assert by_key["enabled"].value is False
    assert by_key["enabled"].min_val is None

    assert by_key["frame_id"].value_type == "str"
    assert by_key["frame_id"].value == "base_scan"
    assert by_key["frame_id"].min_val is None

    ok, msg = backend.set_and_reload("/lidar_filter", {"gain": 3.0}, mode="dynamic_reconfigure")
    assert ok is True
    assert transport.dyn_update_calls == [("/lidar_filter", {"gain": 3.0})]

    transport.raise_on_dyn = True
    ok_fail, err_msg = backend.set_and_reload("/lidar_filter", {"gain": 4.0}, mode="dynamic_reconfigure")
    assert ok_fail is False
    assert "unavailable" in err_msg


def test_discover_prefers_dynamic_reconfigure_when_reload_params_has_no_config_file():
    transport = FakeTransport(
        services=[
            "/move_base/reload_params",
            "/move_base/set_parameters",
        ],
        service_types={
            "/move_base/reload_params": "std_srvs/Trigger",
            "/move_base/set_parameters": "dynamic_reconfigure/Reconfigure",
        },
        params={},
    )
    backend = RospyBackend(transport=transport)
    assert backend.discover_tunable_nodes() == [
        NodeTarget(
            "/move_base",
            "/move_base/set_parameters",
            None,
            mode="dynamic_reconfigure",
        )
    ]


def test_load_dynamic_reconfigure_entries_normalizes_non_finite_bounds_defaults_and_empty_names():
    transport = FakeTransport(
        services=[],
        service_types={},
        params={},
        dyn_descriptions=[
            {
                "name": "",
                "type": "double",
                "min": 0.0,
                "max": 1.0,
                "default": 0.5,
                "description": "ignored",
            },
            {
                "name": "unbounded_gain",
                "type": "double",
                "min": float("-inf"),
                "max": float("inf"),
                "default": 1.5,
                "description": "Unbounded double",
            },
            {
                "name": "half_nan",
                "type": "double",
                "min": float("nan"),
                "max": 10.0,
                "default": 2.0,
                "description": "NaN min",
            },
        ],
        dyn_config={},
    )
    backend = RospyBackend(transport=transport)
    entries = backend.load_dynamic_reconfigure_entries("/dyn")

    assert [e.dotted_key for e in entries] == ["unbounded_gain", "half_nan"]
    assert entries[0].value == 1.5
    assert entries[0].original_value == 1.5
    assert entries[0].min_val is None
    assert entries[0].max_val is None
    assert entries[1].min_val is None
    assert entries[1].max_val == 10.0


def test_set_and_reload_rejects_unsupported_mode():
    backend = RospyBackend(transport=FakeTransport(services=[], service_types={}, params={}))
    ok, msg = backend.set_and_reload("/node", {"a": 1}, mode="invalid_mode")
    assert ok is False
    assert "Unsupported" in msg


def test_transport_get_dynamic_reconfigure_state_raises_on_timeout(monkeypatch):
    class FakeClient:
        descriptions_result = None
        config_result = {}
        closed = False

        def __init__(self, namespace, timeout=None):
            self.namespace = namespace
            self.timeout = timeout

        def get_parameter_descriptions(self, timeout=None):
            return type(self).descriptions_result

        def get_configuration(self, timeout=None):
            return type(self).config_result

        def close(self):
            type(self).closed = True

    fake_client_mod = types.ModuleType("dynamic_reconfigure.client")
    fake_client_mod.Client = FakeClient
    fake_pkg = types.ModuleType("dynamic_reconfigure")
    fake_pkg.client = fake_client_mod
    monkeypatch.setitem(sys.modules, "dynamic_reconfigure", fake_pkg)
    monkeypatch.setitem(sys.modules, "dynamic_reconfigure.client", fake_client_mod)

    transport = _Ros1Transport(timeout_sec=0.5)
    with pytest.raises(RuntimeError, match="descriptions"):
        transport.get_dynamic_reconfigure_state("/dyn")
    assert FakeClient.closed is True

    FakeClient.closed = False
    FakeClient.descriptions_result = []
    FakeClient.config_result = None
    with pytest.raises(RuntimeError, match="configuration"):
        transport.get_dynamic_reconfigure_state("/dyn")
    assert FakeClient.closed is True
