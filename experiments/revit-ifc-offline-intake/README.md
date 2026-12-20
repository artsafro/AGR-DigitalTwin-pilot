# Synthetic IFC Offline Intake Pilot

This directory contains experimental offline intake utilities for synthetic IFC4 models.

> [!WARNING]
> This is a synthetic IFC pilot, **not** a native Revit importer and **not** a generic IFC importer.
> `delivery_passed=false`: no customer delivery or production acceptance claims are made.

## Classification & Provenance

- **Classification**: Experimental `new-case` scoped strictly to synthetic IFC fixtures.
- **Provenance**: Hypothesis [#107](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/107); report: [../../docs/experiments/hyp-107.md](../../docs/experiments/hyp-107.md).
- **Pattern Status**: This is not a proven generic IFC pattern and no registry pattern is claimed.
- **Contracts**: Synthetic one-wall-per-edge constraint; strict mode is default with report-only explicit geometric opt-in; `delivery_passed=false`.

## Wall Binding Modes

The pilot provides two wall binding strategies for associating IFC wall elements with floor contour edges:

1. **Strict mode (`binding="strict"`) [Default]**:
   - Requires walls to be named following the bounded synthetic contract `W0000..Wnnnn`.
   - Each wall index maps directly to the corresponding contour edge index.
   - Refuses un-named, renamed, or arbitrary family/type wall names.

2. **Geometric mode (`binding="geometric"`) [Explicit opt-in]**:
   - Name-independent, report-only alternative binder.
   - Ignores `wall.Name` and `wall.Tag` completely.
   - Walls are sorted deterministically by `GlobalId` and entity id for diagnostics; `Name` and `Tag` are ignored.
   - Resolves wall-to-edge binding purely from building-local coordinate placements and contour edge frames.

### Explicit Opt-in Example

```python
from pathlib import Path
import pilot

# Default: strict contract (fails if walls are renamed)
spec, report = pilot.extract(Path("model.ifc"))

# Explicit opt-in: geometric binding (accepts renamed synthetic walls)
spec, report = pilot.extract(Path("model.ifc"), binding="geometric")
```

Unknown binding modes raise `pilot.IntakeError`:
```python
pilot.extract(Path("model.ifc"), binding="unknown")  # raises IntakeError
```

## Geometric Binder Contract & Numerical Limits

- **Origin Tolerance**: `1e-4` metres (`ORIGIN_TOLERANCE_M`).
  Max component residual of building-local wall origin to edge start `[x, y, storey_z]` must be `<= 1e-4` m.
- **Normalized X-Axis Tolerance**: `1e-4` (`AXIS_TOLERANCE`).
  Max component residual of normalized local X-axis to edge unit direction `[dx, dy, 0.0]` must be `<= 1e-4`.
- **Unique 1-to-1 Placement**:
  - Cardinality must match exactly: `len(walls) == len(edges)`.
  - Exactly one eligible edge per wall.
  - Exactly one eligible wall per edge.
  - Fail-closed: returns complete `{edge_idx: wall}` mapping or raises `UnresolvedBinding`. Never returns partial mappings or name fallbacks.

## Diagnostic Evidence Fields

When geometric binding fails, `pilot.UnresolvedBinding` (subclass of `pilot.IntakeError`) is raised with a structured, JSON-compatible `evidence` dictionary:

- `reason`: String code (`"cardinality_mismatch"`, `"unresolved_mapping"`, `"invalid_or_duplicate_wall_global_id"`).
- `n_walls`: Total wall count in the storey.
- `n_edges`: Total edge count in the contour.
- `walls_without_edge`: Sorted list of wall `GlobalId` strings that matched no edge.
- `walls_with_multiple_edges`: Dictionary `{wall_gid: [sorted edge indices]}` for ambiguous walls.
- `edges_without_wall`: Sorted list of integer edge indices that matched no wall.
- `edges_with_multiple_walls`: Dictionary `{"<edge_idx>": [sorted wall_gids]}` for edges matched by multiple walls.
- `eligible_pairs`: Sorted list of `[wall_gid, edge_idx, origin_error, axis_error]`.
- `invalid_ids`: Sorted list of invalid or duplicate `GlobalId` strings (if any).

Successful calls record evidence on `pilot.bind_walls_geometric.last_evidence`, reset on each invocation.

## Synthetic-Only Limitations

Geometric binding in this pilot is strictly scoped to synthetic fixtures:
- No reversed axes or mirrored wall coordinate systems.
- No split or segmented walls along a contour edge.
- No shifted location lines (origin must be at the edge vertex).
- No Revit Axis semantics or native family parsing.
- No production adapter integration.
- No CRS (Coordinate Reference System) or MSK-77 georeferencing transforms.
- Delivery status: `delivery_passed=false`.

## Reconstruct a synthetic envelope and measure it again

This opt-in path connects the strict IFC4 reader to AGR's existing
[Spec builder](../../src/dt_ai/geometry/from_spec.py) and mesh extractor.
It produces an in-memory envelope with reveals and opening planes. No native
RVT or DWG processing, family generation, glazing detail, roof reconstruction,
project write admission or delivery verdict is implied. Geometric binding
remains report-only.

Use a disposable AGR Python environment. The trial used Python 3.13,
ifcopenshell==0.9.0.post1 and, only for IDS checks, ifctester==0.9.0
and xmlschema==4.3.2. Keep these out of core dependencies. From the repository
root, choose fresh output directories for each run.

```sh
P=experiments/revit-ifc-offline-intake
python "$P/pilot.py" --inputs benchmark --out /tmp/agr-input-01
python "$P/pilot.py" --ifc /tmp/agr-input-01/ifc/bench-b01-box-millimetre.ifc \
  --object benchmark/bench-b01-box/object.json --ids tests/evals/identity.ids \
  --out /tmp/agr-build-01
python -m pytest -q "$P" tests/test_spec_compare.py
python -m pytest -q tests/qa/test_from_spec.py -m blender -k synthetic_ifc_envelope
```

The object ID must match the building and the build block must supply its material
IDs and parapet input. If requested, the IDS subset requires a single entity
applicability per rule, mandatory attribute requirements and nonempty coverage.
The [sample IDS](../../tests/evals/identity.ids) requires walls **and** openings.
A windowless building therefore needs different rules or an explicit run without
`--ids`. The local XSD is loaded offline. Invalid rules, mismatched schemas,
missing data and whitespace-only strings stop the run. IDS checks do not
validate geometry or certify GUID syntax.

Reconstruction requires one slab at each occupied level, upright rectangular
walls spanning contour edges between levels, and rectangular openings seated in
their hosts. The source transform is applied once. Readback uses the identity
frame in metres. Counts, level elevations, contour vertices and opening boxes
must agree within the pilot's 1 mm check, with no unresolved extractor questions.
A new folder contains `spec.json`, `mesh.json` and finally `report.json` with
input hashes, readback errors and `delivery_passed=false`. Treat missing reports
as incomplete. The Blender test uses the normal Gate 1 fixture and exporter.
The three benchmark cases exercise envelopes only, including the stepped
outline of B02t. Roof and parapet semantics are excluded.

### Optional triangle LOD trial

Use Node 24 and a scratch copy of [the trial](../../tests/evals/meshoptimizer).
Only synthetic `from_spec` meshes in metres with XYZ and face material IDs
are supported. No UVs, normals, atlas data or arbitrary attributes. Each
axis-aligned plane and material is simplified independently with locked
borders. Oblique triangles are carried through. The adapter rejects changed
oriented boundaries, area, inconsistent winding and non-manifold patch edges.
Polygon grouping is discarded. The requested ratio is a soft target. Keep the
quad master separate and measure the derivative before any further use.

```sh
D=$(mktemp -d)
cp tests/evals/meshoptimizer/* "$D/"
npm ci --prefix "$D" --ignore-scripts --no-audit --no-fund
node "$D/trial.mjs"
node "$D/lod.mjs" /tmp/agr-build-01/mesh.json /tmp/agr-build-01/lod.json 0.1
PYTHONPATH="$P" python - <<'PY'
import json
from pathlib import Path
import pilot
out = Path("/tmp/agr-build-01")
spec = pilot.Spec.model_validate_json((out / "spec.json").read_bytes())
print(pilot.verify_mesh(spec, json.loads((out / "lod.json").read_bytes())))
PY
```

With the scratch install above, run all three IFC envelope LOD regressions
using `AGR_MESHOPT_MODULES="$D/node_modules" python -m pytest -q "$P" -k meshoptimizer`.

### Six-view differential check

[agr_views.py](../../tests/evals/agr_views.py) uses BlenderProc in a separate
process. Keep the reference fixed when rendering both dumps. It sets the
camera locations from the master bounds and compares face material masks
and foreground depth in metres for four side views and two obliques.
A change of any material pixel or a depth difference over 1 mm flags the
trial. The 256 × 192 views sample visible surfaces only. They cannot certify
hidden geometry or replace the Spec measurement.

The tested host for this optional check is Blender 4.4.3 Linux x86-64.
Install the isolated [dependencies](../../tests/evals/agr_views_requirements.txt)
for its bundled Python. Use fresh output directories and a local copy
of the previous example.

```sh
B=/path/to/blender-4.4.3-linux-x64
A=/tmp/agr-build-01
uv pip install --python "$B/4.4/python/bin/python3.11" --target "$D/deps" \
  --no-deps -r tests/evals/agr_views_requirements.txt
for variant in mesh lod; do
  "$B/blender" --background --factory-startup --disable-autoexec -t 2 \
    --python-exit-code 1 --python tests/evals/agr_views.py -- \
    "$D/deps" "$A/mesh.json" "$A/$variant.json" "$D/$variant"
done
python tests/evals/agr_views.py "$D/mesh/views.npz" "$D/lod/views.npz"
```
