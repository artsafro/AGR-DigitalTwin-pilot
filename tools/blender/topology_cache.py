"""Opt-in local development cache for successful Blender topology counts only."""

import hashlib
import json
import os
import sys
import tempfile
from array import array
from itertools import chain
from pathlib import Path

_FIELDS = frozenset(
    [
        "duplicate_vertices",
        "duplicate_edges",
        "duplicate_polygons",
        "self_intersections",
        "isolated_vertices",
        "isolated_edges",
        "isolated_polygons",
        "zero_length_edges",
        "duplicates_and_self_intersections",
        "pieces",
        "intra_piece_self_intersections",
        "inter_piece_self_intersections",
        "inter_piece_piece_pairs",
        "duplicates_and_intra_piece_self_intersections",
    ]
)


def namespace(paths, blender, numpy, tolerance, indexed):
    """Bind the key to all code, runtime and mode inputs to the narrow phase."""
    versions = (
        blender,
        numpy,
        sys.version,
        sys.platform,
        sys.byteorder,
        tolerance,
        indexed,
    )
    h = hashlib.sha256(json.dumps(versions, allow_nan=False).encode())
    for path in paths:
        h.update(hashlib.sha256(Path(path).read_bytes()).digest())
    return h.digest()


def mesh_key(seed, vertices, polygons, edges):
    """Ordered binary coordinates and connectivity, including loose edges and face boundaries."""
    h = hashlib.sha256(seed)
    for kind, rows in (("d", vertices), ("q", polygons), ("q", edges)):
        h.update(len(rows).to_bytes(8, "little"))
        h.update(array("q", map(len, rows)))
        h.update(array(kind, chain.from_iterable(rows)))
    return h.hexdigest()


def _valid(counts, tolerance):
    return (
        isinstance(counts, dict)
        and counts.keys() == _FIELDS | {"tol_m"}
        and counts["tol_m"] == tolerance
        and all(type(counts[k]) is int and counts[k] >= 0 for k in _FIELDS)
    )


def _payload(key, counts):
    return json.dumps([key, counts], sort_keys=True, allow_nan=False).encode()


def cached_counts(folder, key, tolerance, compute):
    """Return counts and hit flag. A missing or damaged entry always takes the fresh path."""
    path = folder / (key + ".json")
    try:
        with path.open("rb") as stream:
            raw = stream.read(8193)
        if len(raw) <= 8192:
            digest, data = raw.split(b"\n", 1)
            if hashlib.sha256(data).hexdigest().encode() == digest:
                stored, counts = json.loads(data)
                if stored == key and _valid(counts, tolerance):
                    return counts, True
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    counts = compute()
    if _valid(counts, tolerance):
        data = _payload(key, counts)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
                temp = Path(stream.name)
                try:
                    stream.write(
                        hashlib.sha256(data).hexdigest().encode() + b"\n" + data
                    )
                    stream.close()
                    os.replace(temp, path)
                finally:
                    temp.unlink(missing_ok=True)
        except OSError:
            pass
    return counts, False
