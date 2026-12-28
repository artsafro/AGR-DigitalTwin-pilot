"""new-case: Strict JSON conversion shared by MCP tool handlers."""
import dataclasses
import json
from pathlib import Path
from typing import Any


def jsonable(value: Any) -> Any:
    """Dataclasses -> dicts, then a strict JSON round trip; NaN/inf is an error, never a silent null."""
    def default(o):
        if hasattr(o, "to_dict") and not isinstance(o, type):
            return o.to_dict()
        if dataclasses.is_dataclass(o) and not isinstance(o, type):
            return dataclasses.asdict(o)
        if hasattr(o, "item"):  # numpy scalar
            return o.item()
        if hasattr(o, "tolist"):
            return o.tolist()
        if isinstance(o, (set, frozenset)):
            return sorted(o)
        if isinstance(o, Path):
            return str(o)
        raise TypeError(f"not JSON-serializable: {type(o).__name__}")
    if hasattr(value, "to_dict") and not isinstance(value, type):
        value = value.to_dict()
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        value = dataclasses.asdict(value)
    return json.loads(json.dumps(value, default=default, allow_nan=False))
