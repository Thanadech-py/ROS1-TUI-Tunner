"""Universal ROS1 discovery, parameter push, and ~reload_params / dynamic_reconfigure backend."""

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Optional, Tuple

from ros1_tui_tunner.yaml_store import ParamEntry

_MISSING = object()
_RELOAD_SUFFIX = "/reload_params"
_TRIGGER_TYPE = "std_srvs/Trigger"
_DYNREC_SUFFIX = "/set_parameters"
_DYNREC_TYPE = "dynamic_reconfigure/Reconfigure"
_DYNREC_TYPE_MAP = {
    "bool": "bool",
    "int": "int",
    "double": "float",
    "str": "str",
}


@dataclass
class NodeTarget:
    """Discovered tunable ROS1 node advertising ~reload_params or dynamic_reconfigure."""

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

    def get_dynamic_reconfigure_state(
        self, namespace: str
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        from dynamic_reconfigure.client import Client

        client = Client(namespace, timeout=self._timeout_sec)
        try:
            descriptions = client.get_parameter_descriptions(timeout=self._timeout_sec)
            if descriptions is None:
                raise RuntimeError(
                    "Timed out waiting for dynamic_reconfigure descriptions on {}".format(namespace)
                )
            config = client.get_configuration(timeout=self._timeout_sec)
            if config is None:
                raise RuntimeError(
                    "Timed out waiting for dynamic_reconfigure configuration on {}".format(namespace)
                )
        finally:
            client.close()
        return list(descriptions), dict(config)

    def update_dynamic_reconfigure(
        self, namespace: str, updates: Dict[str, Any]
    ) -> Dict[str, Any]:
        from dynamic_reconfigure.client import Client

        client = Client(namespace, timeout=self._timeout_sec)
        try:
            if client.get_parameter_descriptions(timeout=self._timeout_sec) is None:
                raise RuntimeError(
                    "Timed out waiting for dynamic_reconfigure descriptions on {}".format(namespace)
                )
            if client.get_group_descriptions(timeout=self._timeout_sec) is None:
                raise RuntimeError(
                    "Timed out waiting for dynamic_reconfigure groups on {}".format(namespace)
                )
            result = client.update_configuration(dict(updates))
            return dict(result or {})
        finally:
            client.close()


class ParamBackend:
    """Interface for parameter discovery, live sync, and ~reload_params / dynamic_reconfigure."""

    def discover_tunable_nodes(self) -> List[NodeTarget]:
        raise NotImplementedError

    def fetch_live_values(self, namespace: str, entries: List[ParamEntry]) -> Dict[str, Any]:
        raise NotImplementedError

    def load_dynamic_reconfigure_entries(self, namespace: str) -> List[ParamEntry]:
        raise NotImplementedError

    def set_and_reload(
        self, namespace: str, updates: Dict[str, Any], mode: str = "reload_params"
    ) -> Tuple[bool, str]:
        raise NotImplementedError


class RospyBackend(ParamBackend):
    """ROS1 backend communicating via Parameter Server, Trigger, and dynamic_reconfigure."""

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

        by_ns: Dict[str, Dict[str, NodeTarget]] = {}
        for srv in sorted(services):
            if srv.endswith(_RELOAD_SUFFIX):
                suffix, expected_type, mode = _RELOAD_SUFFIX, _TRIGGER_TYPE, "reload_params"
            elif srv.endswith(_DYNREC_SUFFIX):
                suffix, expected_type, mode = _DYNREC_SUFFIX, _DYNREC_TYPE, "dynamic_reconfigure"
            else:
                continue

            try:
                srv_type = self._transport.get_service_type(srv)
            except Exception:
                continue
            if srv_type != expected_type:
                continue

            ns = _normalize_ns(srv[: -len(suffix)] or "/")
            cfg_str = self._read_config_file(ns)
            target = NodeTarget(
                namespace=ns,
                service_name=srv,
                config_file=cfg_str,
                mode=mode,
            )
            by_ns.setdefault(ns, {})[mode] = target

        targets: List[NodeTarget] = []
        for ns in sorted(by_ns):
            modes = by_ns[ns]
            if "reload_params" in modes and "dynamic_reconfigure" in modes:
                if modes["reload_params"].config_file is not None:
                    targets.append(modes["reload_params"])
                else:
                    targets.append(modes["dynamic_reconfigure"])
            elif "reload_params" in modes:
                targets.append(modes["reload_params"])
            else:
                targets.append(modes["dynamic_reconfigure"])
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

    def load_dynamic_reconfigure_entries(self, namespace: str) -> List[ParamEntry]:
        ns = _normalize_ns(namespace)
        descriptions, config = self._transport.get_dynamic_reconfigure_state(ns)
        entries: List[ParamEntry] = []
        for desc in descriptions:
            name = str(desc.get("name", ""))
            if not name:
                continue
            raw_type = str(desc.get("type", ""))
            value_type = _DYNREC_TYPE_MAP.get(raw_type, "other")
            value = config.get(name, desc.get("default"))

            min_val: Optional[float] = None
            max_val: Optional[float] = None
            if value_type in ("int", "float"):
                raw_min = desc.get("min")
                raw_max = desc.get("max")
                if raw_min is not None:
                    parsed_min = float(raw_min)
                    if math.isfinite(parsed_min):
                        min_val = parsed_min
                if raw_max is not None:
                    parsed_max = float(raw_max)
                    if math.isfinite(parsed_max):
                        max_val = parsed_max

            entries.append(
                ParamEntry(
                    key_path=(name,),
                    dotted_key=name,
                    name=name,
                    group="(root)",
                    value=value,
                    original_value=value,
                    value_type=value_type,
                    readonly=(value_type == "other"),
                    min_val=min_val,
                    max_val=max_val,
                    description=str(desc.get("description", "") or ""),
                )
            )
        return entries

    def set_and_reload(
        self, namespace: str, updates: Dict[str, Any], mode: str = "reload_params"
    ) -> Tuple[bool, str]:
        ns = _normalize_ns(namespace)
        try:
            if mode == "dynamic_reconfigure":
                self._transport.update_dynamic_reconfigure(ns, updates)
                return True, "Updated {} dynamic_reconfigure parameter(s)".format(len(updates))
            if mode == "reload_params":
                for dotted_key, value in updates.items():
                    self._transport.set_param(_join_ns(ns, dotted_key), value)
                ok, message = self._transport.call_trigger(_join_ns(ns, "reload_params"))
                return bool(ok), str(message)
            return False, "Unsupported backend mode: {}".format(mode)
        except Exception as exc:
            return False, str(exc)
