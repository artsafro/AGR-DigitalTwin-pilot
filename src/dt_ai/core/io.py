import hashlib
import json
import os
import stat
from pathlib import Path

import yaml


def file_sha256(path: Path) -> str:
    """Hash large inputs in a stream without retaining a second copy."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def snapshot_inputs(paths, *, load=False, stream_only=()):
    """Hash distinct nonempty regular files and retain identities for a later comparison.

    With load=True return the hashed bytes too, except for roles in stream_only.
    """
    identities, seen, payloads, digests = {}, {}, {}, {}
    for role, path in paths.items():
        try:
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError("expected a regular file")
            with path.open("rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or not info.st_size:
                    raise ValueError("expected a nonempty regular file")
                key = (info.st_dev, info.st_ino)
                if key in seen:
                    raise ValueError(f"file aliases {seen[key]}")
                seen[key] = role
                identities[role] = key
                if load and role not in stream_only:
                    payloads[role] = stream.read()
                    digests[role] = hashlib.sha256(payloads[role]).hexdigest()
                else:
                    digests[role] = hashlib.file_digest(stream, "sha256").hexdigest()
        except (OSError, ValueError) as exc:
            raise ValueError(f"{role}: {exc}") from exc
    return digests, payloads, identities


def one_line_error(prefix, exc) -> str:
    return f"{prefix}: {exc}".replace("\n", "; ")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate key: {key}")
        result[key] = value
    return result


def read_diagnostic_json(data: bytes, name: str):
    """Reject duplicate keys. Diagnostic readers validate finiteness on the fields they use."""
    def unique(pairs):
        try:
            return unique_pairs(pairs)
        except ValueError:
            raise ValueError(f"duplicate JSON key in {name}") from None

    return json.loads(data, object_pairs_hook=unique)


def read_json(data: bytes | str):
    return json.loads(data, object_pairs_hook=unique_pairs,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"Nonfinite value: {x}")))


class UniqueLoader(yaml.SafeLoader):
    pass


def _mapping(loader, node):
    loader.flatten_mapping(node)
    return unique_pairs((loader.construct_object(k), loader.construct_object(v)) for k, v in node.value)


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def read_yaml(path: Path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueLoader)


def inside(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes root: {relative}")
    return candidate


def repo_root() -> Path:
    for root in [Path.cwd(), *Path.cwd().parents, *Path(__file__).resolve().parents]:
        if (root / "standards/DELIVERY_VALIDATOR.yaml").is_file():
            return root
    raise ValueError("Run from the repository checkout (standards/ is required).")
