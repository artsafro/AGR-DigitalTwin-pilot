"""new-case: exercise the source-only FBX mesh index without Blender (#2314)."""
import json
import os
import runpy
import struct
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

EXTRACTOR = Path(__file__).resolve().parents[2] / "tools/blender/fbx_structure.py"
MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
FOOTER = bytes.fromhex("f85a8c6adef5d97eece90ce3758f290b")


def string(value):
    raw = value.encode("utf-8")
    return b"S" + struct.pack("<I", len(raw)) + raw


def ident(value):
    return b"L" + struct.pack("<q", value)


def node(name, *props, children=()):
    return name.encode(), props, children


def record(kind, key, label, subtype):
    return node(kind, ident(key), string(label + "\x00\x01" + kind), string(subtype))


def connection(src, dst):
    return node("C", string("OO"), ident(src), ident(dst))


def binary(*nodes, version):
    header = struct.Struct("<QQQB" if version >= 7500 else "<IIIB")

    def write(spec, offset):
        name, props, children = spec
        payload = b"".join(props)
        at = offset + header.size + len(name) + len(payload)
        payload_length = len(payload)
        if children:
            for child in children:
                encoded = write(child, at)
                payload += encoded
                at += len(encoded)
            payload += bytes(header.size)
            at += header.size
        return header.pack(at, len(props), payload_length, len(name)) + name + payload

    data = MAGIC + struct.pack("<I", version)
    for spec in nodes:
        data += write(spec, len(data))
    data += bytes(header.size + 16)
    data += bytes((-len(data)) % 16 + 4)  # footer alignment and reserved field
    return data + struct.pack("<I", version) + bytes(120) + FOOTER


def fixture(version=7700, *, issue=None, reverse=False, units=1.0):
    geom = (b"d" + struct.pack("<III9d", 9, 0, 72, 0, 0, 0, 1, 0, 0, 0, 1, 0),
            b"i" + struct.pack("<III3i", 3, 0, 12, 0, 1, -3))
    geom_spec = node("Geometry", ident(10), string("Shared\x00\x01Geometry"), string("Mesh"), children=(
        node("Vertices", geom[0]), node("PolygonVertexIndex", geom[1])))
    objects = [record("Model", 25, "Level_B", "Null"), record("Model", 35, "Level_A", "Null"),
               # Display labels can repeat, model identity cannot. Both instances use the same actual geometry.
               record("Model", 20, "Стена", "Mesh"), record("Model", 30, "Стена", "Mesh"),
               geom_spec]
    links = [connection(10, 20), connection(10, 30), connection(20, 25), connection(30, 35),
             connection(25, 0), connection(35, 0)]
    if issue == "duplicate-id":
        objects[3] = record("Model", 20, "Other", "Mesh")
    elif issue == "unsupported-record":
        objects[3] = node("Model", ident(30), string("Other"))
    elif issue == "stale-link":
        links[1] = connection(999, 30)
    elif issue == "duplicate-link":
        links.append(connection(10, 30))
    elif issue == "cycle":
        links[-1] = connection(35, 30)
    elif issue == "empty":
        objects, links = objects[:2], links[-2:]
    if reverse:
        objects.reverse()
        links.reverse()
    settings = node("GlobalSettings", children=(node("Properties70", children=(
        node("P", string("UnitScaleFactor"), string("double"), string("Number"), string(""),
             b"D" + struct.pack("<d", units)),)),))
    data = binary(settings, node("Objects", children=objects), node("Connections", children=links), version=version)
    return data[:-1] if issue == "truncated" else data


def run(src, dst, limit):
    # Match the child pipes to the decoder even under a legacy Windows code page.
    return subprocess.run([sys.executable, str(EXTRACTOR), str(src), str(dst), "--inventory-limit", str(limit)],
                          capture_output=True, text=True, encoding="utf-8", timeout=20,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


@pytest.mark.parametrize("version", [7400, 7700])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("limit", [1, 2, 3])
def test_generated_mesh_ids_and_coverage(tmp_path, version, reverse, limit):
    data = fixture(version, reverse=reverse)
    src, out = tmp_path / "copy.fbx", tmp_path / "index.json"
    src.write_bytes(data)
    result = run(src, out, limit)
    assert result.returncode == 0, result.stderr
    receipt = json.loads(out.read_text(encoding="utf-8"))
    assert receipt["source"]["sha256"] == sha256(data).hexdigest()
    assert receipt["fbx_version"] == version and receipt["timings_s"]["import"] is None
    assert receipt["coverage"]["complete"] == (limit >= 2)
    assert receipt["coverage"]["omitted_by_limit"] == int(limit == 1)
    assert [(r["model_id"], r["geometry_id"], r["name"], r["parent"]["name"], r["declared_vertex_count"])
            for r in receipt["objects"]] == [("20", "10", "Стена", "Level_B", 3),
                                             ("30", "10", "Стена", "Level_A", 3)][:limit]
    assert src.read_bytes() == data


@pytest.mark.parametrize(("issue", "expected"), [
    ("duplicate-id", "duplicate FBX object ID 20"), ("unsupported-record", "unsupported FBX Model record"),
    ("duplicate-link", "ambiguous geometry link for FBX Model 30"),
    ("stale-link", "missing geometry link for FBX Mesh Model 30"),
    ("cycle", "cyclic or missing parent link"), ("truncated", "binary FBX footer"),
    ("empty", "no Mesh Model records"), ("ascii", "requires binary FBX"),
    ("empty-file", "requires binary FBX"), ("unsupported-version", "requires binary FBX"),
])
def test_malformed_source_fails_even_outside_the_row_limit(tmp_path, issue, expected):
    data = {"ascii": b"; FBX 7.4 ASCII", "empty-file": b""}.get(issue)
    if data is None:
        data = fixture(7800 if issue == "unsupported-version" else 7700, issue=issue)
    src, out = tmp_path / "copy.fbx", tmp_path / "index.json"
    src.write_bytes(data)
    result = run(src, out, 1)
    assert result.returncode != 0 and expected in result.stderr
    assert src.read_bytes() == data and list(tmp_path.iterdir()) == [src]


@pytest.mark.parametrize("units", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_unit_metadata_is_not_a_receipt(tmp_path, units):
    src, out = tmp_path / "copy.fbx", tmp_path / "index.json"
    src.write_bytes(fixture(units=units))
    result = run(src, out, 1)
    assert result.returncode != 0 and "non-finite FBX unit metadata" in result.stderr and not out.exists()


@pytest.mark.parametrize("limit", ["0", "-1", "NaN", "inf", "1.0"])
def test_invalid_limit_fails_at_cli_boundary(tmp_path, limit):
    src, out = tmp_path / "copy.fbx", tmp_path / "index.json"
    src.write_bytes(fixture())
    assert run(src, out, limit).returncode != 0 and not out.exists()


def test_aliases_and_stale_output_are_not_overwritten(tmp_path):
    # The input itself deliberately occupies the predictable temp-like name.
    data = fixture()
    src, out = tmp_path / "index.json.partial", tmp_path / "index.json"
    src.write_bytes(data)
    assert run(src, src, 1).returncode != 0
    alias = tmp_path / "hardlink"
    os.link(src, alias)
    rejected = run(src, alias, 1)
    assert rejected.returncode != 0 and "resolves to the input" in rejected.stderr
    assert run(src, out, 1).returncode == 0
    receipt = out.read_bytes()
    repeated = run(src, out, 2)
    assert repeated.returncode != 0 and "FBX_MESH_INDEX_OK" not in repeated.stdout
    assert out.read_bytes() == receipt and src.read_bytes() == alias.read_bytes() == data
    assert sorted(p.name for p in tmp_path.iterdir()) == ["hardlink", "index.json", "index.json.partial"]


def test_source_change_before_publication_refuses_receipt(tmp_path, monkeypatch):
    # Inject a write after analysis, before the final identity check, with the real CLI main and filesystem.
    src, out = tmp_path / "copy.fbx", tmp_path / "index.json"
    source_data = fixture()
    src.write_bytes(source_data)
    module = runpy.run_path(str(EXTRACTOR))
    command = module["main"]
    original = command.__globals__["index_facts"]

    def mutate_after_analysis(data, limit):
        facts = original(data, limit)
        src.write_bytes(source_data + b"changed")
        return facts

    monkeypatch.setitem(command.__globals__, "index_facts", mutate_after_analysis)
    monkeypatch.setattr(sys, "argv", [str(EXTRACTOR), str(src), str(out), "--inventory-limit", "1"])
    with pytest.raises(SystemExit) as error:
        command()
    assert error.value.code == 1 and not out.exists() and src.read_bytes() == source_data + b"changed"


def test_competing_destination_before_atomic_publish_is_not_clobbered(tmp_path, monkeypatch):
    src, out = tmp_path / "copy.fbx", tmp_path / "index.json"
    data = fixture()
    src.write_bytes(data)
    command = runpy.run_path(str(EXTRACTOR))["main"]
    publisher = command.__globals__["_publish"]
    original = publisher.publish

    def plant_hardlink(*args, **kwargs):
        os.link(src, out)
        return original(*args, **kwargs)

    monkeypatch.setattr(publisher, "publish", plant_hardlink)
    monkeypatch.setattr(sys, "argv", [str(EXTRACTOR), str(src), str(out), "--inventory-limit", "1"])
    with pytest.raises(FileExistsError):
        command()
    assert src.samefile(out) and src.read_bytes() == data and set(tmp_path.iterdir()) == {src, out}
