"""new-case: admit bounded FBX source measurements into the shared Step 0 census."""
from __future__ import annotations

import json
import math
from collections import Counter
from functools import cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints
from shapely.geometry import MultiPoint, Polygon

ROOT = Path(__file__).resolve().parents[3]
MAX_BATCHES = 16
MEASUREMENT_CAP = 64 * 1024**2
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=260)]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]

# Reviewed diagnostic approvals belong to the producer, not the executor's job file.
# #2339 operator-confirmed diagnostic scope: #1619 accepted SM_Body_Main XY, D474 Z.
# https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2339#issuecomment-7532441231
_APPROVED_SCOPES = (
    ("G22-body2-D474-2339", dict(
        source_sha256="d8ff8746394747c5a23030273a5308e63075a6d5f7dbfea1fd2b273f8957d037",
        boundary_sha256="ca907b63c92bf569f4c2c2241bf63c820e7e23c06a0b17113c880234e4a2b49f",
        reference="https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2339",
        section_ru="корпус 2",
        xy_m=[475.4787, 994.3082, 551.7827, 1059.698], xy_margin_m=0.1, floor_z_m=[5.3, 8.3],
        transform="Blender 4.4 FBX import of accepted SM_Body_Main world metres; XY identity to Revit file "
                  "XYZ metres (Z-up, 0.3048 m/file unit), no alignment fit; Z per D474",
    )),
)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    index: Text
    measurements: Annotated[list[Text], Field(min_length=1, max_length=MAX_BATCHES)]
    boundary_source: Text
    boundary_sha256: Digest
    source_sha256: Digest
    reference: Annotated[str, StringConstraints(pattern=r"^https://[^/\s]+/\S+$", max_length=260)]
    section_ru: Annotated[str, StringConstraints(pattern=r"^[А-Яа-яЁё0-9 ,().–—-]{1,80}$")]
    xy_m: Annotated[list[FiniteFloat], Field(min_length=4, max_length=4)]
    xy_margin_m: Annotated[FiniteFloat, Field(ge=0)]
    transform: Text

    def inputs(self):
        return {"source_index": self.index, "coverage_boundary": self.boundary_source,
                **{f"measurement_{i + 1}": path for i, path in enumerate(self.measurements)}}

    def expanded_xy(self):
        x, y, X, Y = self.xy_m
        m = self.xy_margin_m
        limits = [x-m, y-m, X+m, Y+m]
        if not (x < X and y < Y and all(map(math.isfinite, limits))):
            raise ValueError("Неверная рамка XY для среза.")
        return limits


@cache
def _reader():
    spec = spec_from_file_location("_agr_index_reader", ROOT / "tools/blender/fbx_structure.py")
    if spec is None or spec.loader is None:
        raise ValueError("Чтение исходного индекса ФБХ недоступно.")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, module._load("fbx_selected_geometry", "tools/blender/fbx_selected_geometry.py")


def _read_snapshot(path, expected_sha, cap, reader, meter):
    raw, _, digest = meter.open_snapshot(path, cap, reader.source_stamp)
    if digest != expected_sha:
        raise ValueError(f"Вход изменился во время подготовки: {path}")
    return raw


def _parse(raw, meter):
    obj = json.loads(raw, object_pairs_hook=meter.strict_dict, parse_constant=meter.invalid_constant)
    if not isinstance(obj, dict):
        raise ValueError("Нужен объект JSON с квитанцией ФБХ.")
    return obj


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _same(a, b):
    return _canonical(a) == _canonical(b)


def _classify(bounds, xy, z):
    # Match the full dump's 0.1 mm world-coordinate grid, including nominal floor seams.
    lo, hi = ([round(v, 4) for v in point] for point in bounds)
    x0, y0, x1, y1 = xy
    z0, z1 = z
    if hi[0] < x0 or hi[1] < y0 or hi[2] < z0 or lo[0] > x1 or lo[1] > y1 or lo[2] > z1:
        return "outside"
    if x0 < lo[0] <= hi[0] < x1 and y0 < lo[1] <= hi[1] < y1 and lo[2] < z1 and hi[2] > z0:
        return "inside"
    return "borderline"


def _project(vertices, name):
    geometry = MultiPoint([(round(x, 4), round(y, 4)) for x, y, _ in vertices]).convex_hull
    ring = list(geometry.exterior.coords)[:-1] if isinstance(geometry, Polygon) else list(geometry.coords)
    zs = [v[2] for v in vertices]
    return dict(name=name, hull=[list(point) for point in ring], z=[round(min(zs), 4), round(max(zs), 4)])


def approved_scope(selection, floor, hashes):
    """Bind the job's scope assertions to an independent, reviewed approval."""
    if selection.source_sha256 != hashes["source"] or selection.boundary_sha256 != hashes["coverage_boundary"]:
        raise ValueError("SHA-256 исходника или подтверждения рамки не совпадает.")
    scope = dict(source_sha256=hashes["source"], boundary_sha256=hashes["coverage_boundary"],
                 section_ru=selection.section_ru, reference=selection.reference, transform=selection.transform,
                 floor_z_m=floor, xy_m=selection.xy_m, xy_margin_m=selection.xy_margin_m)
    for approval, reviewed in _APPROVED_SCOPES:
        if scope == reviewed:
            return dict(scope, scope_approval=approval, expanded_xy_m=selection.expanded_xy())
    raise ValueError("Неподтверждённый охват: секция, рамка XY/Z, преобразование и SHA-256 "
                     "должны совпадать с зарегистрированным подтверждением.")


def load(selection, floor, paths, hashes):
    """Verify source and exact receipts; project only confirmed interior Model IDs."""
    scope = approved_scope(selection, floor, hashes)
    xy = scope["expanded_xy_m"]
    reader, meter = _reader()

    def read(role, cap):
        return _read_snapshot(paths[role], hashes[role], cap, reader, meter)

    data = read("source", meter.SOURCE_BYTE_CAP)
    index = _parse(read("source_index", meter.INDEX_BYTE_CAP), meter)
    # select_receipt verifies all index rows/links against the FBX without reading mesh payloads.
    actual, context, _ = meter.select_receipt(data, index, hashes["source"], [], reader.index_facts)
    total = actual["coverage"]["total"]
    if not total or actual["coverage"]["complete"] is not True:
        raise ValueError("Для среза нужен полный непустой индекс ФБХ.")
    frame = meter.frame(context)
    if frame["axes"]["UpAxis"] != 2 or frame["axes"]["UpAxisSign"] != 1:
        raise ValueError("Лист среза требует исходную систему ФБХ с осью +Z вверх.")
    defaults = meter.template(context)
    by_id = {row["model_id"]: row for row in actual["objects"]}
    checked, projected = {}, []
    for i in range(len(selection.measurements)):
        doc = _parse(read(f"measurement_{i + 1}", MEASUREMENT_CAP), meter)
        rows = doc.get("objects")
        if (doc.get("format") != "fbx_selected_geometry/1" or doc.get("status") != "measured"
                or doc.get("fbx_version") != actual["fbx_version"] or not _same(doc.get("frame"), frame)
                or not isinstance(rows, list) or not 1 <= len(rows) < meter.ID_CAP):
            raise ValueError(f"Неполный или неподдерживаемый обмер {i + 1}.")
        source, binding = doc.get("source"), doc.get("index")
        expected = dict(total=total, selected=len(rows), measured=len(rows), omitted=total-len(rows),
                        omitted_by_reason={"not_selected": total-len(rows)})
        if (not isinstance(source, dict) or source.get("sha256") != hashes["source"]
                or source.get("bytes") != len(data) or not isinstance(binding, dict)
                or binding.get("sha256") != hashes["source_index"] or binding.get("returned") != total
                or not _same(doc.get("coverage"), expected)):
            raise ValueError(f"Привязка индекса, исходника или объёма обмера {i + 1} не совпадает.")
        targets = []
        batch_ids = set()
        for row in rows:
            key = row.get("model_id") if isinstance(row, dict) else None
            if not isinstance(key, str) or key not in by_id or key in batch_ids or key in checked:
                raise ValueError(f"Неизвестный или повторный Model ID в обмере {i + 1}: {key!r}.")
            targets.append(by_id[key])
            batch_ids.add(key)
        if (sum(r["declared_vertex_count"] for r in targets) >= meter.VERTEX_CAP or
                sum(r["declared_polygon_index_count"] for r in targets) >= meter.CORNER_CAP):
            raise ValueError(f"Превышен предел обмера {i + 1}.")
        for row, target in zip(rows, targets, strict=True):
            key = target["model_id"]
            try:
                verified = meter.measure_row(data, context, target, defaults, frame["metres_per_file_unit"])
            except meter.Omitted as exc:
                raise ValueError(f"Неподдерживаемый обмер Model ID {key}: {exc}") from exc
            if not _same(row, verified):
                raise ValueError(f"Обмер Model ID {key} не совпадает с исходником и индексом.")
            vertices = verified["vertices_m"]
            if not vertices or not verified["polygons"]:
                raise ValueError(f"Нет измеряемой геометрии Model ID {key}.")
            bounds = [list(map(f, zip(*vertices))) for f in (min, max)]
            membership = _classify(bounds, xy, floor)
            checked[key] = dict(name=target["name"], membership=membership, bbox_m=bounds[0]+bounds[1])
            if membership == "inside":
                projected.append((key, target["name"], vertices))
    if not projected:
        raise ValueError("В подтверждённой рамке нет измеренных объектов; пограничные записи не включаются.")
    name_counts = Counter(name for _, name, _ in projected)
    objects, names = [], set()
    for key, name, vertices in sorted(projected, key=lambda row: (row[1], row[0])):
        label = name if name_counts[name] == 1 else f"{name} [FBX Model {key}]"
        if label in names:
            raise ValueError(f"Неоднозначное имя Model ID {key}: {label}.")
        names.add(label)
        checked[key]["sheet_name"] = label
        objects.append(_project(vertices, label))
    counts = Counter(row["membership"] for row in checked.values())
    receipt = dict(scope, kind="selected_geometry", full_dump=False, index_sha256=hashes["source_index"],
                   frame=frame, counts=dict(total=total, measured=len(checked), unmeasured=total-len(checked),
                       **{key: counts[key] for key in ("inside", "outside", "borderline")}),
                   models=checked, unmeasured_reason="not_selected: index.objects minus coverage.models")
    return objects, receipt


def captions(coverage):
    z0, z1 = [f"{z:+.3f}".replace(".", ",") for z in coverage["floor_z_m"]]
    x0, y0, x1, y1 = [f"{v:.4f}".replace(".", ",") for v in coverage["expanded_xy_m"]]
    numbers = coverage["counts"]
    return [f"Диагностический срез, охват: {coverage['section_ru']}, {z0}…{z1} м",
            f"Границы, м: Х {x0}…{x1}; У {y0}…{y1} (с полем)",
            f"Индекс: {numbers['total']}; измерено: {numbers['measured']}; не измерено: {numbers['unmeasured']}",
            f"Среди измеренных: в срезе {numbers['inside']}; вне {numbers['outside']}; "
            f"на границе {numbers['borderline']}",
            "Показаны только измеренные записи внутри рамки. Это не полный дамп и не согласование состава."]
