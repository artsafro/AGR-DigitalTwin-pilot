# Revit as a source — intake, inventory, export, VPM/NPM modelling (#1362)

**Route for agents; reuse existing tools.** Not approval of any model, export or delivery:
steps without a shared tool are listed under "Candidate commands", not implemented.

## Кратко (для Артёма)

Revit — это **источник**: модель заказчика читаем и по ней моделируем ВПМ/НПМ ОКС, но саму модель
не меняем. Порядок: (1) хешированная **копия** RVT 2022 → 2025, исходник не сохраняется;
(2) инвентаризация только чтением: уровни и ±0.000, единицы, базовая точка/точка съёмки,
категории, семейства/типы, материалы, связи, рабочие наборы → `sources.json` и PartsList;
(3) экспорт в **новые версионные** папки: FBX по группам, TwinPack-срезы этажей, IFC офлайн как запасной путь;
(4) моделирование: геометрию Revit (треугольники FBX) используем как измеряемую подложку и
источник размеров/ID/типов, а quad-мастер строим заново (окна — генератор окон, BODY — решётка `agr body` [D373]);
(5) готово, когда все факты из модели или от Артёма, а не придуманы, и экспорт прочитан обратно.
Пробный прогон на KPP1 (Revit был запущен, но оба add-in не отвечали) — по сохранённым дампам:
[DRY-RUN](../jobs/KPP1/revit-intake-1362/DRY-RUN.md). Он нашёл 9 пробелов, которые этот маршрут теперь закрывает (таблица «Hot spots» и чек-лист).

## Entry: narrow context, explicit contract

Read AGENTS.md, the card, `jobs/<ID>/{TASK.md,STATE.md,LESSONS.md,sources.json,object.json}`, then
[revit-mcp skill](../.agents/skills/revit-mcp/SKILL.md) (risk gate + session rules [D237]) and the
Revit rows of [CAPABILITIES](../docs/agents/CAPABILITIES.md#dcc-tool-risk-classes). For the modelling
steps continue with [routes/npm-oks.md](npm-oks.md) (`oks-npm`), [BODY](../docs/domain/areas/body.md),
[windows](../docs/domain/areas/windows.md), [derivation](../docs/domain/areas/derivation.md) and
[TASK_TO_MODEL](../docs/procedure/TASK_TO_MODEL.md). Check [conflicts](../docs/domain/conflicts.md) before
picking a value where Revit and a drawing disagree; never pick a side silently.

Session rules [D237] apply from the first call: read-only by default, study first, one Revit request at
a time, never invent a dimension/level/type/parameter, finish with ids + checked/open lists.

## Route by step

| Step | Tool today (reuse) | Boundary / risk class | Evidence required |
|---|---|---|---|
| 1. Intake: copy | Native Revit UI: open the RVT 2022 source, upgrade, *Save As* a new 2025 copy (no MCP save tool exists, revit-mcp skill) | Source is never saved; a workshared source is opened **detached**; the detached copy is never synced or saved by an MCP check | `sha256` of the source before and after, `sha256` + size + mtime of the copy, both in `jobs/<ID>/sources.json` (`kind: customer-source` / `working-copy`) |
| 1. Intake: route | `python C:/Users/artsafro/hermes_kanban/scripts/revit_exec.py --ping` (exit 0 ok, 2 unreachable, 3 busy), then `--cmd get_document_info` | `revit-http-2025` (port 7891) = read-only inspection, under the lock `agr-revit-live.lock`; `revit-bridge` (named pipe) = FBX export only; not interchangeable | Document title/path equals the hashed copy, `modified=false`; unreachable → offline (step 3c), say so |
| 2. Inventory | `revit-http-2025` read-only tools: `revit_get_document_info`, `revit_list_levels`, `revit_list_categories`, `revit_list_elements` (paged, per category), `revit_list_families`, `revit_list_materials`, `revit_get_linked_files`, `revit_get_worksets`, `revit_get_model_health`, `revit_get_element_info`/`revit_get_parameter` for named elements | Read-only class only. `revit-bridge` `agr_census` is **not** read-only in the risk table (only `revit_status` is): do not use it for inventory until it is inspected | One inventory JSON in a new versioned folder + the checklist below filled; `modified=false` before and after |
| 3a. Export: FBX groups | `node jobs/KPP1/scripts/export_revit_groups.mjs <elements.json> <new_out_dir> [groups]` (RevitBridge `agr_export_fbx`, groups by element id) — job-local precedent; copy and adapt the group filter per job | `versioned-write`: needs task authorization and a new folder. An unknown category name exports the **whole model**, so group by element ids | Per group: element count, bytes, `savedDocument=false`; every category of the census is in a group or in a drop list with its reason |
| 3b. Export: storey bands | `node tools/source/measure_spec_revit_twin.mjs <new-folder>` (TwinPack `twin_floor_manifest` / `twin_export_floor`; refuses an existing folder), then `uv run dt spec extract --dump <folder>/twin-data.json --object jobs/<ID>/object.json --output <new>` (`src/dt_ai/spec/revit_twin.py`) | Export only; `modified_before`/`modified_after` recorded by the script | `twin-data.json` (coordinates, levels, roofs), per band `floor.json` + `reference.obj`, spec report + questions merged into `jobs/<ID>/questions.md` |
| 3c. Export: offline | Revit unavailable: IFC exported by Artem/customer + [revit-ifc-offline-intake](../experiments/revit-ifc-offline-intake/README.md) | Synthetic-IFC pilot, **not** a native Revit or generic IFC importer, `delivery_passed=false` | Use only for what its strict/geometric contract covers; everything else is a question |
| 4. Modelling | Blender: import FBX groups (`jobs/KPP1/scripts/inspect_source.py`, `dump_source.py`, `match_ids.py`), stage-1 body: `agr body PLAN NEW_OUT` — lattice only [D373], [D392] (`tools/methods/body/body_lattice.py`, plan from the Revit dump; the OBR22 [accepted workflow](../docs/agr/case_studies/OBR22_ACCEPTED_WORKFLOW.md) contour → shell chain is history for the body; its windows → instances → UV order still applies); windows: [window_types.json](../library/windows/window_types.json) + windowgen (`adapters/max/agr_tools/windowgen_core.py`, [#1338 test](../jobs/KPP1/windowgen-1338/README.md)); openings: `jobs/KPP1/scripts/extract_openings.py`; roof/parapet: [R6](../docs/procedure/node-r6-oks-body-facade.md) | Revit FBX is triangulated: a measured underlay (ids, types, materials, dimensions, transform), **not** the quad master. Rebuild the master; reuse real Revit geometry only as reference (curved walls, roofs in `reference.obj`) | Source overlay / Hausdorff vs the Revit reference, ids matched, every Revit part either built or listed with a reason |
| 5. NPM/VPM, export, review | [routes/npm-oks.md](npm-oks.md) steps 5–8 | Same gates as any OKS job | Exported-file readback, xView, checker, Artem's visual verdict |

**Program per step** (choose and say why in one line, [D270]): Revit — only for reading and exporting the
RVT (nothing else opens it); Blender — FBX import, census, stage-1 lattice body [D373] and UV work (the KPP1 and OBR22
chains are Blender scripts run headless); 3ds Max — AGR Tools windowgen/checker steps and the Max 2026
quad acceptance view. Confirm application, document, units and version before each DCC call.

For a large copied binary Revit FBX, get source mesh identities before starting Blender (#2314):
`uv run python tools/blender/fbx_structure.py COPY.fbx NEW.json --inventory-limit 12`.
`fbx_source_mesh_index/1` records the copy's hash, its raw names/types, parent links and declared
mesh array counts. The limit caps returned rows, not source validation of the index records;
check `coverage` before using the list. Parent names are not authoritative Revit levels.

### Selected source geometry (#2317)

```bash
uv run python tools/blender/fbx_structure.py COPY.fbx NEW.json \
  --measure-index INDEX.json --model-id ID_A --model-id ID_B
```

- Use a copied binary FBX 7.4–7.7 and its `fbx_source_mesh_index/1` receipt. Pass 1–31 distinct
  canonical decimal Model IDs from the index's returned rows (not Geometry IDs, names or row numbers).
  A capped index is fine, but requesting an ID outside it is an error. The command verifies the file's
  SHA-256 and byte count and rechecks the index rows, coverage and unit metadata against the FBX.
  The FBX and index must be smaller than 512 MiB and 64 MiB respectively. The selected declarations,
  counting instances separately, must total less than 250,000 vertices and 750,000 polygon corners.
- A fresh UTF-8 `fbx_selected_geometry/1` JSON binds both input hashes. `objects` follows request
  order and preserves Model, Geometry and immediate parent IDs. A measured row contains FBX control
  points as `vertices_m` and zero-based `polygons` in original corner order. The points include the
  supported Model and ancestor transforms. `frame` records the file's declared axes, signs and unit
  factor: coordinates are in **FBX world XYZ, metres**, without reorienting or assigning a project datum.
- Scope is static `T * Rz * Ry * Rx * S`, positive mesh-local scales and unit-scale Null ancestors
  (fewer than 64 nodes in the chain). The route refuses unsupported pivots, pre/post rotations,
  geometric offsets, deformation/animation connections and other unsupported transform records.
  An incoming `OO` link to a Model from a Revit `Object` named `ProxyObject_*` with empty subtype
  and only a `Properties70/ADSKAssetReferenceID` GUID string is treated as a material asset reference
  only if every incident connection on that proxy is `OO` from the proxy to a Model (#2338).
  It contributes neither geometry nor a transform. An unsupported incident link, even to another
  auxiliary object, prevents measurement of Models reached through that proxy and names the link.
- The reader validates selected array lengths, finite points and polygon encodings; it neither triangulates
  nor verifies materials, normals, UVs, manifoldness, or the contents of unselected geometry arrays.
- Exit `0` / `measured` means **all requested IDs only** were measured. Exit `2` with a receipt
  means `partial` or `unmeasured`: each omitted requested ID has a reason and no geometry arrays.
  `coverage` counts total Mesh Models, selected, measured and omitted. `not_selected` is the source
  inventory complement of the explicit IDs, not a list of failed measurements. Invalid requests,
  corrupt shared index metadata or existing output paths cannot publish a new receipt; argument
  syntax errors also exit nonzero. Use a new path, enforce the caller deadline, and require both
  exit `0` and the matching format, input hashes and requested IDs before consuming a success.
- This is not a full Blender structure receipt, a PartsList input, a checker, a level schedule or
  an accepted Step 0. Measure any further geometry explicitly; don't turn bounds, source labels or
  an unmeasured area into sections, contours or floor levels. Use read-only Revit inventory for
  authoritative levels/families and full native readback when materials/topology/contacts are needed.

## Deferred drawing lookup (#2298)

For a request such as “find the dimensioned lower window section”, resolve the exact job, opening ID,
required detail and reference dimension first. From the project checkout run:

```bash
uv run python -m dt_ai.drawing.job_search JOB --subject OPENING_ID --detail "AR lower window junction" --dimension-mm 960
```

The passport and `sources.json` must identify the same job. Only `customer-source` and `working-copy`
drawing rows and files below the registry's optional `drawing_roots` array are eligible. A root must be an
explicit job-specific authorization (such as that job's inbox or its `ТЗ_Архитекторы`), not an asset store,
user home, search location taken from chat, or a folder inferred from a `folder`/`asset_store` note.
Relative registry paths are relative to the job directory. No linked paths are followed. If source access
isn't authorized in this session, use `--inventory-only`; it does not access external source paths.

1. **RVT:** apply the existing copy and identity checks above. Locate sheets and views with
   `revit_list_sheets` / `revit_get_views` (or the native Project Browser on the hashed copy). Inspect the
   matching detail/section and its actual dimension annotation in Revit; record sheet number, view name and
   ID, drawing region, and what the annotation spans. The index of sheets/views alone is not a content read.
   Use the hash of the document actually inspected; an upgraded copy must have its own registered identity.
   Record the observed subset, leave unread views open, and close without saving or syncing. If neither the
   copy nor a matching prior content readback is available, report the RVT as **not checked** with the reason.
2. **PDF / CAD / images:** the search uses the same PDF text-layer reader as `dt index-pdf`, without making
   exports. A numeric token only prioritizes a page; a blank text layer does not rule out an image drawing.
   Inspect the actual page/crop, use the [existing DWG/DXF intake](../.agents/skills/analyze-architectural-source/SKILL.md#2d-drawings--dwg--dxf-branch-f14)
   on a hash-bound copy, or visually inspect the registered image. Never confirm a filename, OCR token,
   title hit or measurement from a different opening as a dimensioned detail.
3. Feed only **trusted, actual content observations** through `--readback READBACK.json` (separate from the
   source; it can be prepared from this session or replayed). Example shape with illustrative values:

   ```json
   {"schema":"drawing-readback/1", "job":"JOB", "subject":"OPENING_ID", "detail":"AR lower window junction", "files":[
     {"path":"C:/job-copy/model.rvt", "sha256":"<64 lowercase hex>", "method":"revit-intake",
      "regions":[{"locator":"AR-12 / Section 2 (view 90)", "region":"Lower left, sill detail",
                  "observation":"Dimension line spans the lower opening between the two jambs",
                  "dimension_mm":960}]}
   ]}
   ```

   Other methods: `pdf-visual`, `cad-readback` and `image-visual`. Include `dimension_mm` only for the actual
   requested span on that opening/type; omit it for an inspected negative region. Keep the original intake
   evidence separately. The command verifies scope and current bytes, not the correctness of the observer's
   interpretation. Do not submit unresolved competing source interpretations as a confirmed reading.
4. Return `confirmed` links and locators, `reviewed` regions, `text_checked`, `unavailable` and
   `not_checked_rvt` separately. `drawing_found` refers to a recorded drawing observation only, not
   design approval. On `drawing_required`, request the exact missing AR detail, leave the sample and geometry
   untouched, and continue an independent stage if already authorized. Exit 0 means the report was built,
   not that the drawing was found. This is not a revision command, and it does not change D322.

## Inventory checklist (step 2, read-only)

Record each line with its value **and** the call that produced it; a missing value is a question, not a default.

1. **Document**: title, path, Revit version, workshared / detached, `modified` flag; equals the hashed copy.
2. **Units**: display units (e.g. «Миллиметры») *and* the unit of each dump field. Revit internal length is
   **feet**: `revit_list_levels`/census elevations may be in feet (KPP1: −13.7795 = −4.200 m); convert and say so.
3. **Levels and ±0.000**: every level with name and elevation in m; which are storeys, which are structural or
   parapet levels (KPP1: +7.700 structural, +8.650 parapet are not floors, [D045]); levels below 0.000 named
   with their use. Record in `object.json` `levels` / `revit_levels`.
4. **Coordinates**: Project Base Point, Survey Point, shared elevation and angle to true north
   (`twin-data.json` `coordinates`); 0.000 as an absolute mark goes to the placement-height fields of
   [#1330](../docs/research/placement-heights-1330.md) ([D279]): project zero vs ground mark, `height_system`
   stays `unknown` unless a source names it. The frame into object coordinates goes to `object.json` `frames`.
5. **Categories present** with instance counts: walls (by function and type: exterior / inner / facade
   layers), curtain walls + panels + mullions, windows, doors, roofs, floors, stairs (runs, landings,
   stringers), railings, generic models, equipment; non-facade categories (ceilings, furniture, plumbing,
   mass) go to the drop list with a reason.
6. **Families / types** used by the facade with their dimensions (width, height, sill, thickness) from
   parameters, not from the mesh.
7. **Materials / finishes** with `instanceCount > 0` and their colour codes (RAL); names may be bare codes («1021»).
8. **Linked models** (`revit_get_linked_files`) and **worksets** (`revit_get_worksets`): list, or an explicit empty
   list; a linked model is a separate source with its own hash and transform.
9. **Model health** warnings that touch facade elements.

Into `jobs/<ID>/sources.json`: RVT source and copy (path, sha256, size, version, role), each export folder
(tool, args, hashes via `SHA256SUMS.txt`). Into the PartsList (`dt_ai.core.models.PartsList`): one part per
facade group with its Revit ids/types and source kind `model`; user Gate 1 before any build.

## Export rules (step 3)

- Outputs go to `jobs/<ID>/outputs/<stage>-v00N/` (gitignored) or `C:/x/<job>/...`; never into an existing folder,
  never over an accepted version. Large binaries (FBX, OBJ) are not committed: copy them to
  `G:/Мой диск/AGR-evidence/<issue>-<topic>/` + `SHA256SUMS.txt` (fallback `C:/x/<topic>/evidence/`), commit the hashes and the path.
- Names: group FBX `<group>.fbx` + `<group>.export.json` sidecar (document, types, element ids); band
  exports `band-<n>/floor.json` + `reference.obj` + `twin-data.json`. Write absolute paths into sidecars only
  together with the folder hash; a moved folder makes them stale.
- Which to export: FBX groups when the job builds from meshes (KPP1); storey bands when the spec extractor
  (contour, levels, openings) is the next step; both may be needed. Interior is not exported for a facade
  model (OBR22: a full Revit interior was the wrong composition).

## FBX material-count readback (step 3a)

The [Revit 2026 → Datasmith report](https://forums.unrealengine.com/t/revit-2026-and-tm-2025-material-glitch-in-import-an-datasmith-export/2688236)
motivates this check, but no configured Datasmith intake was found. Apply it to the grouped **FBX**
route: the IFC code is a synthetic geometry pilot, and TwinPack `reference.obj` is consumed as
geometry; the accompanying `floor.json` material metadata is not independent face-material readback.

1. Capture distinct applied material IDs per exported Revit element, from the hashed RVT copy and
   the same view/visibility scope as the export. Include painted faces if exported. Do not use the
   document-wide material table, unused type parameters, or the FBX itself to populate this list.
   Record every intended exported element, including an empty `meshes` list for missing/unresolved
   elements. Use an empty `material_ids` list only when zero materials are known, not for unknown data.
2. Record the opened RVT copy and each FBX in the intake folder's `sources.json` (including their
   SHA-256). Use the existing [FBX structure reader](../tools/blender/fbx_structure.py) on a copied
   export to produce one `structure-<group>.json` per group in that folder, using a new output file:

   ```bash
   blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python tools/blender/fbx_structure.py -- GROUP.fbx INTAKE/structure-group.json
   ```

3. In `INTAKE/revit-materials.json`, list one entry per export. Map each Revit ElementId to exact
   readback mesh names using confirmed exporter IDs/lineage, not material names or a fuzzy name
   match. Split meshes are allowed; one mesh cannot be attributed to multiple elements.

   ```json
   [{"source": "copy.rvt", "source_sha256": "<RVT sha256 from sources.json>",
     "export": "group.fbx", "readback": "structure-group.json",
     "elements": [{"id": "314", "family": "Glazed door", "material_ids": ["42", "77"],
                   "meshes": ["Door", "Handle"]}]}]
   ```

4. Run `uv run dt intake check --dir INTAKE` and include `revit_material_counts` in the intake
   report. It reports `mismatch` with family, element ID and both counts; `not_run` means missing,
   invalid or incomplete evidence, not parity. Without a sidecar, FBXs in an intake with an RVT
   are flagged as unmeasured candidates, not inferred to be derived exports. The check counts
   distinct material names **used by faces** across the mapped meshes, not unused slots. It compares
   recorded hashes against the inventory, does not open the RVT or rehash source files, and relies
   on the supplied element census and mapping. Equal counts do not prove equal finishes or assignments.
   These diagnostics are separate from the spec draft's `ok` / `buildable`: do not call the FBX
   material readback complete until mismatches and coverage gaps are addressed.

## Done criteria

- Intake: copy hashed, source hash unchanged, route and document confirmed, `modified=false` before and after
  every session; no save, sync or reload issued by an agent.
- Inventory: all nine checklist lines filled with value + call, or listed as an open question.
- Export: every census category is in an exported group or in the drop list with a reason; per-group counts
  match the census; hashes recorded; no output path equals an input or an accepted version.
- FBX material readback: per-element count diagnostics recorded in the intake report before using
  exported materials as evidence; list unresolved elements and mismatches explicitly.
- Modelling: every dimension, level, type and finish traces to a Revit call, a drawing or Artem; overlay vs
  the Revit reference measured; then the npm-oks definition of done. `passed=true` only per npm-oks.

## Facts that come from Artem, never invented ([D237] rule 4)

Which source wins when Revit and the drawings/PDF disagree (OBR22: facade PDFs over Revit; KPP1 [D238]);
whether a part is facade or attachment (entrance frames, vestibules [D027]); roof/parapet heights when
Revit has only structural levels ([D254]); what to do with levels below 0.000; the height system and the
placement fit ([D262], [D279]); finishes missing from Revit materials; the profile/window variant choice
(#1338); whether a detached copy may ever be saved.

## Hot spots from real jobs — what the route now prevents

| Job | What went wrong | Route rule |
|---|---|---|
| KPP1 | `agr_export_fbx` with an unknown category name exports the whole model | Step 3a: groups by element id; counts per group checked |
| KPP1 | Revit door families carry 3D swing volumes; raw Revit stair triangles; concave joined roof triangles | Step 4: FBX is an underlay; stair rebuilt from parameters, roof quads split |
| KPP1 | Facade layers modelled as inner walls (plinth cladding); entrance frames 0.70 m outside L1 | Checklist 5 by function *and* type; attachments are questions [D027] |
| KPP1 | Roof level is not a Revit level (7.700 structural + 0.209 covering = 7.909) | Checklist 3; [D045] / [D254], from Artem when unclear |
| KPP1 #1330 | RVT hash unavailable, 0.000 taken from a cached observation | Step 1: hash source and copy into `sources.json`; re-inventory instead of trusting old dumps |
| KPP1 #1336 | Latin «C» in «Cтеклопакет» silently dropped glass | Match family/type names after casefold + homoglyph normalisation (`extract_openings.py` `norm`); unmatched names are a reported list |
| OBR22 | Full interior from Revit, all panel coordinates propagated over the facade, 19 UDIM | Export rules: no interior; OBR22 workflow order; shared UV groups |
| OBR22 | Revit MCP became unavailable mid-job | Work from the saved extraction and say so; no claim of a new live test |
| TEC26 | Intake used copied Max scenes, not RVT; its KPP is KPP1 (`object.json` id `tec26-kpp1`) | No Revit-specific lesson beyond KPP1; scene intake rules stay in TEC26 STATE |

## Candidate commands (not implemented)

1. `agr revit-inventory --out NEW.json [--sources jobs/<ID>/sources.json]` — the step-2 checklist in one
   read-only pass over `revit_exec.py` (feet→m, `modified` before/after, refuses an existing output).
   Today: one `revit_exec.py --cmd` per item; the KPP1 `inspect_revit.json` has no committed producer.
2. `agr revit-export-groups --elements E.json --groups GROUPS.json --out NEW` — generalised
   `export_revit_groups.mjs`: group config instead of KPP1 name filters, drop list with reasons, sidecar
   with `savedDocument`, `elementCount`, `bytes`. Today: job-local script, those fields only on stdout.
3. `agr source-hash --source RVT --copy RVT25 --job ID` — hash before/after into `sources.json`. Today: `sha256sum`
   by hand; the upgrade itself stays native Revit UI (no tool can do it).
4. `agr revit-twin --out NEW` — alias of `node tools/source/measure_spec_revit_twin.mjs` followed by
   `dt spec extract --dump`. Today: the two commands above.

These are proposals for a later card; `agr --help` shows only what exists.
