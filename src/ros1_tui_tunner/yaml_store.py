"""Comment-preserving YAML loader and updater for universal parameter tuning."""

from dataclasses import dataclass
import json
import math
import os
import re
import tempfile
from typing import Any, Dict, List, Optional, Tuple
import yaml


@dataclass
class ParamEntry:
    """Single flattened YAML parameter item tracked by the tuner."""

    key_path: Tuple[str, ...]
    dotted_key: str
    name: str
    group: str
    value: Any
    original_value: Any
    value_type: str
    readonly: bool = False
    min_val: Optional[float] = None
    max_val: Optional[float] = None
    description: str = ""


def default_bounds_for_entry(entry: ParamEntry) -> Tuple[float, float]:
    """Return (min_val, max_val) slider bounds from explicit metadata or value heuristics."""
    if entry.min_val is not None and entry.max_val is not None:
        low = float(entry.min_val)
        high = float(entry.max_val)
        if math.isfinite(low) and math.isfinite(high) and low < high:
            return low, high

    if entry.value_type == "int":
        v = float(entry.value)
        if v == 0.0:
            return -10.0, 10.0
        if v > 0.0:
            return 0.0, max(10.0, v * 3.0)
        return v * 3.0, abs(v) * 3.0

    if entry.value_type == "float":
        v = float(entry.value)
        if v == 0.0:
            return -1.0, 1.0
        if v > 0.0:
            return 0.0, max(1.0, v * 3.0)
        return v * 3.0, abs(v) * 3.0

    return 0.0, 1.0


def infer_value_type(value: Any) -> str:
    """Infer scalar tuner type ('bool', 'int', 'float', 'str', or 'other')."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    return "other"


def _flatten_mapping(
    mapping: Dict[str, Any],
    prefix: Tuple[str, ...],
    out: List[ParamEntry],
) -> None:
    for key, value in mapping.items():
        key_str = str(key)
        path = prefix + (key_str,)
        if isinstance(value, dict):
            _flatten_mapping(value, path, out)
            continue

        value_type = infer_value_type(value)
        group = "/".join(prefix) if prefix else "(root)"
        dotted = "/".join(path)
        out.append(
            ParamEntry(
                key_path=path,
                dotted_key=dotted,
                name=key_str,
                group=group,
                value=value,
                original_value=value,
                value_type=value_type,
                readonly=(value_type == "other"),
            )
        )


def load_yaml_entries(path: str) -> List[ParamEntry]:
    """Load a YAML mapping file into an ordered list of flattened ParamEntry items."""
    with open(path, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)

    if data is None:
        return []
    if not isinstance(data, dict):
        raise ValueError("Expected top-level YAML mapping in {}".format(path))

    entries: List[ParamEntry] = []
    _flatten_mapping(data, (), entries)
    return entries


def format_yaml_scalar(value: Any, value_type: str) -> str:
    """Serialize a scalar value into a clean YAML literal."""
    if value_type == "bool":
        return "true" if bool(value) else "false"
    if value_type == "int":
        return str(int(value))
    if value_type == "float":
        val = float(value)
        if val == 0.0:
            return "0.0"
        text = "{:.10g}".format(val)
        if "." not in text:
            if "e" in text.lower():
                mantissa, exp = text.lower().split("e", 1)
                text = "{}.0e{}".format(mantissa, exp)
            else:
                text += ".0"
        return text
    if value_type == "str":
        return json.dumps(str(value))
    raise ValueError("Unsupported non-scalar value_type: {}".format(value_type))


def _split_value_and_comment(after_colon: str) -> Tuple[str, str, str]:
    """Split ' 0.14   # comment' into (' ', '0.14', '   # comment')."""
    leading_len = len(after_colon) - len(after_colon.lstrip(" \t"))
    leading_ws = after_colon[:leading_len]
    body = after_colon[leading_len:]

    in_single = False
    in_double = False
    escaped = False
    comment_idx: Optional[int] = None

    for idx, ch in enumerate(body):
        if escaped:
            escaped = False
            continue
        if in_double and ch == "\\":
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            continue
        if ch == "#" and not in_single and not in_double:
            if idx == 0 or body[idx - 1].isspace():
                comment_idx = idx
                break

    if comment_idx is None:
        val_part = body.rstrip(" \t")
        trailing = body[len(val_part):]
        return leading_ws, val_part, trailing

    before_comment = body[:comment_idx]
    comment_part = body[comment_idx:]
    val_part = before_comment.rstrip(" \t")
    trailing = before_comment[len(val_part):] + comment_part
    return leading_ws, val_part, trailing


_KEY_LINE_RE = re.compile(r'^("[^"]+"|\'[^\']+\'|[^:#\s][^:]*?)\s*:(.*)$')


def _unquote_key(raw_key: str) -> str:
    if (raw_key.startswith('"') and raw_key.endswith('"')) or (
        raw_key.startswith("'") and raw_key.endswith("'")
    ):
        return raw_key[1:-1]
    return raw_key


def save_yaml_preserving_comments(path: str, entries: List[ParamEntry]) -> None:
    """Update modified scalar values in-place in a YAML file while preserving comments and order."""
    updates: Dict[Tuple[str, ...], ParamEntry] = {
        entry.key_path: entry for entry in entries if not entry.readonly
    }

    with open(path, "r", encoding="utf-8") as handle:
        raw_lines = handle.read().splitlines(keepends=True)

    stack: List[Tuple[int, str]] = []
    out_lines: List[str] = []

    for raw_line in raw_lines:
        if raw_line.endswith("\r\n"):
            content, ending = raw_line[:-2], "\r\n"
        elif raw_line.endswith("\n"):
            content, ending = raw_line[:-1], "\n"
        else:
            content, ending = raw_line, ""

        stripped = content.lstrip(" ")
        indent = len(content) - len(stripped)

        if not stripped or stripped.startswith("#") or stripped.startswith("-"):
            out_lines.append(raw_line)
            continue

        match = _KEY_LINE_RE.match(stripped)
        if not match:
            out_lines.append(raw_line)
            continue

        raw_key, after_colon = match.group(1), match.group(2)
        key_name = _unquote_key(raw_key)

        while stack and stack[-1][0] >= indent:
            stack.pop()

        leading_ws, val_part, trailing = _split_value_and_comment(after_colon)
        if val_part == "":
            stack.append((indent, key_name))
            out_lines.append(raw_line)
            continue

        key_path = tuple(k for _, k in stack) + (key_name,)
        if key_path not in updates:
            out_lines.append(raw_line)
            continue

        entry = updates[key_path]
        try:
            disk_val = yaml.safe_load(val_part)
        except yaml.YAMLError:
            disk_val = object()
        if type(disk_val) is type(entry.value) and disk_val == entry.value:
            out_lines.append(raw_line)
            continue

        formatted_val = format_yaml_scalar(entry.value, entry.value_type)
        ws = leading_ws if leading_ws else " "
        new_line = (" " * indent) + raw_key + ":" + ws + formatted_val + trailing + ending
        out_lines.append(new_line)

    new_text = "".join(out_lines)
    yaml.safe_load(new_text)

    parent_dir = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(prefix=".yaml_tuner_", suffix=".tmp", dir=parent_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_handle:
            tmp_handle.write(new_text)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
