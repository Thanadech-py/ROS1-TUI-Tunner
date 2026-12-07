"""Universal ROS1 discovery, parameter push, and ~reload_params backend."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from ros1_tui_tunner.yaml_store import ParamEntry

_MISSING = object()
_RELOAD_SUFFIX = "/reload_params"
_TRIGGER_TYPE = "std_srvs/Trigger"


@dataclass
class NodeTarget:
    """Discovered tunable ROS1 node advertising ~reload_params."""

    namespace: str
    service_name: str
    config_file: Optional[str]
    mode: str = "reload_params"


def _normalize_ns(namespace: str) -> str:
    ns = namespace.strip()
    if not ns.startswith("/"):
        ns = "/" + ns
    if len(ns) > 1 and ns.endswith("/"):
        ns = ns.rstrip("/")
    return ns


def _join_ns(namespace: str, key: str) -> str:
    ns = _normalize_ns(namespace)
    clean_key = key.lstrip("/")
    if ns == "/":
        return "/" + clean_key
    return "{}/{}".format(ns, clean_key)


class _Ros1Transport:
    """Lazy ROS1 transport isolating rospy/rosservice imports from unit tests."""

    def __init__(self, timeout_sec: float = 2.0):
        self._timeout_sec = timeout_sec

    def get_service_list(self) -> List[str]:
        import rosservice

        return list(rosservice.get_service_list())

    def get_service_type(self, service_name: str) -> Optional[str]:
        import rosservice

        return rosservice.get_service_type(service_name)

    def get_param(self, key: str, default: Any = None) -> Any:
        import rospy

        return rospy.get_param(key, default)

    def set_param(self, key: str, value: Any) -> None:
        import rospy

        rospy.set_param(key, value)

    def call_trigger(self, service_name: str) -> Tuple[bool, str]:
        import rospy
        from std_srvs.srv import Trigger

        rospy.wait_for_service(service_name, timeout=self._timeout_sec)
        proxy = rospy.ServiceProxy(service_name, Trigger)
        resp = proxy()
        return bool(resp.success), str(resp.message)

class ParamBackend:
    """Interface for parameter discovery, live sync, and ~reload_params."""

    def discover_tunable_nodes(self) -> List[NodeTarget]:
        raise NotImplementedError

    def fetch_live_values(self, namespace: str, entries: List[ParamEntry]) -> Dict[str, Any]:
        raise NotImplementedError

    def set_and_reload(
        self, namespace: str, updates: Dict[str, Any], mode: str = "reload_params"
    ) -> Tuple[bool, str]:
        raise NotImplementedError


class RospyBackend(ParamBackend):
    """ROS1 backend communicating via Parameter Server, Trigger."""

    def __init__(self, transport: Optional[Any] = None):
        self._transport = transport if transport is not None else _Ros1Transport()

    def _read_config_file(self, namespace: str) -> Optional[str]:
        try:
            cfg = self._transport.get_param(_join_ns(namespace, "config_file"), None)
        except Exception:
            return None
        return str(cfg) if isinstance(cfg, str) and cfg.strip() else None

    def discover_tunable_nodes(self) -> List[NodeTarget]:
        try:
            services = self._transport.get_service_list()
        except Exception:
            return []

        targets: List[NodeTarget] = []
        seen_ns = set()
        for srv in sorted(services):
            if not srv.endswith(_RELOAD_SUFFIX):
                continue

            try:
                srv_type = self._transport.get_service_type(srv)
            except Exception:
                continue
            if srv_type != _TRIGGER_TYPE:
                continue

            ns = _normalize_ns(srv[: -len(_RELOAD_SUFFIX)] or "/")
            if ns in seen_ns:
                continue
            seen_ns.add(ns)
            cfg_str = self._read_config_file(ns)
            targets.append(
                NodeTarget(
                    namespace=ns,
                    service_name=srv,
                    config_file=cfg_str,
                    mode="reload_params",
                )
            )
        return targets

    def fetch_live_values(self, namespace: str, entries: List[ParamEntry]) -> Dict[str, Any]:
        live: Dict[str, Any] = {}
        ns = _normalize_ns(namespace)
        for entry in entries:
            full_key = _join_ns(ns, entry.dotted_key)
            try:
                val = self._transport.get_param(full_key, _MISSING)
            except Exception:
                continue
            if val is not _MISSING:
                live[entry.dotted_key] = val
        return live
    def set_and_reload(
        self, namespace: str, updates: Dict[str, Any], mode: str = "reload_params"
    ) -> Tuple[bool, str]:
        ns = _normalize_ns(namespace)
        try:
            if mode == "reload_params":
                for dotted_key, value in updates.items():
                    self._transport.set_param(_join_ns(ns, dotted_key), value)
                ok, message = self._transport.call_trigger(_join_ns(ns, "reload_params"))
                return bool(ok), str(message)
            return False, "Unsupported backend mode: {}".format(mode)
        except Exception as exc:
            return False, str(exc)
