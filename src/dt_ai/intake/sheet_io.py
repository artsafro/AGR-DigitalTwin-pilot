"""new-case: Shared review sheet input, encoding and error contract."""
import json
from pathlib import Path

from dt_ai.core.io import read_json

ROOT = Path(__file__).resolve().parents[3]


class StageSheetError(ValueError):
    """An input or a review receipt is not admissible."""


def encode_sheet(doc):
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def read_sheet(path):
    return read_json(path.read_bytes())


def require_roles(paths, *roles):
    for role in roles:
        if role not in paths:
            raise StageSheetError(f"В настройках листа не задан вход: {role}")
