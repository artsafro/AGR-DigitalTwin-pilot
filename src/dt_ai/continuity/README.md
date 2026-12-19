# Optional preview handoff

Run from an AGR checkout with the AGR dependencies and the checkout and src on PYTHONPATH.
This experiment produces JSON previews only. It never calls a scene writer, grants a gate,
updates accepted geometry, or configures a chat client. The manual placement workflow still works.

## Job contract

Use a trusted local job directory named exactly like its K1 passport project_id. In
passport.json set source.path to the job-relative input JSON. Use a Z-up, metre-scale
passport. For the preview, the JSON contains the existing dt_ai.placement.engine input
(points, ground with vertices and triangles, library, integer seed, optional label_map)
plus the same project_id. Coordinates must already use the project's metre frame.
No absolute paths or links are needed. tests/test_continuity.py builds two example jobs.

Run one operation per invocation. Without facts this yields the placement report and stops.
If the input also has facts keyed by library ID, with measured bbox_min, bbox_max and
indexed bottom_faces for MAF, the second operation calls scene.make_plan with the passport
origin. A review finding stays visible. A failed calculation cannot advance the journal.
No part of this workflow validates the authenticity of operator decisions.

```bash
python -m dt_ai.continuity jobs/North --inspect
python -m dt_ai.continuity jobs/North --actor planner --expect placement
python -m dt_ai.continuity jobs/North --actor reviewer --inspect
python -m dt_ai.continuity jobs/North --actor reviewer --revision "$RUN_ID" --expect scene-plan --result
```

A client should read handoff.revision as RUN_ID and handoff.expected as the only allowed
next operation. Bind both to retries. A stale request is refused. When expected is done,
read with --inspect --result. Completion refers only to the preview. The local SQLite
journal .agr-preview.sqlite stores artifacts and checksums, one transaction per step.
Keep it on a trusted local disk. Do not use a network share or synchronize a live database.
A change of job location, input bytes, passport or version starts a different run.
Hashes detect stale or damaged data and provide no authentication against malicious edits.

## Tool selection

```bash
python -m dt_ai.continuity jobs/North --suggest oks-vpm inspect --bindings bindings.json
```

The optional bindings file belongs to the job. For example, for a job with a BuildJob
manifest in the job folder, supply {"inspect":{"manifest":"{workspace}/BuildJob.json"}}.
Templates can use {source}, {source_sha256}, {project}, and {workspace}/relative-path.
Use only files appropriate for the selected stage. The placement fixture is not a BuildJob.
The resolver uses the existing scenario contracts and core MCP inventory, filters for
agent access, reports missing arguments and emits validated argv arrays for complete
bindings. It never invokes those commands. The staged bootstrap has its own operator
intake root. Do not infer it from the job folder. Explicit stage approvals remain external.

## Optional Mnemos

Install mnemos-continuity==0.8.0 in a separate environment. For chosen calls add
`--mnemos /absolute/path/to/mnemos --store /private/agr-store`. Use one private directory
outside the repository per trust boundary. Keep both paths fixed when switching clients.
The local server receives a private scoped handoff containing job and artifact digests,
actor label and operation names. Use non-identifying model labels. The caller supplies
the label, which is not proof of model identity. Only a match with the local receipt
is returned. No chat transcripts or model files are sent. A missing server leaves local
recovery available. There is no restoration from a lost journal via Mnemos.

Sharing is disabled by default. --share-methods adds a common database for the selected
store, with a fixed procedure description and version marker. It can be read by other
agents using that store. Never store private project facts in the shared database.
Memory is advisory. An unavailable or outdated sidecar cannot select an operation.
The current implementation starts a new process per call, so use it at handoffs and
measure the overhead before enabling it for short steps.

## Coordinated development export

The separate opt-in command below operates on a synthetic BuildJob. The K1 passport
must match the job directory and point to the build JSON. Supply a new sibling output.
A synthetic job can add a pinned facade.json to project.inputs. Its panels and config
feed geometry.facade.build. The material_map explicitly maps each numeric AGR ID to
a synthetic registry entry. The resulting rectangular faces replace the fixture
master surfaces. All registry entries must be used. See tests/test_studio.py.

```bash
python -m dt_ai.continuity.studio jobs/North results/preview --actor coordinator --workers 2 --pause
python -m dt_ai.continuity.studio jobs/North results/preview --actor reviewer --revision "$REV" --blender "$DT_BLENDER"
```

The first call returns revision (REV) and stores independent geometry and texture
checkpoints. Omit --pause for a single call. Use --workers 1 for sequential processing.
The coordinator owns the atlas and UDIM binding, export, verification and publication.
Only the checked ZIP and its evidence leave staging. Without --blender this produces a
development archive with C004 not_run, no FBX and no shared method publication.
When both FBX files are requested, their independent Blender reimports must also pass.
The synthetic mappings test UV and PNG mechanics. They are not architectural material
approval or a production UV layout. The process never signs off on delivery.

For separate agent clients, request two revision-bound assignments.

```bash
python -m dt_ai.continuity.studio jobs/North results/preview --actor lead --dispatch worker1 worker2
```

A trusted local harness can pass each returned argv array directly to the designated
worker, without a shell. Run collect only after both return success. Append --blender
and the executable path to collect for real FBX checks. Workers have no publish step.
The labels identify callers for tracing and are not authentication. Use the same
trusted local job directory and interpreter on one machine. A worker computes only
its own task. Concurrent duplicates can compute twice but cannot replace a committed
result. Collection refuses missing, changed, foreign or corrupt inputs. A repeat for
the same output and revision verifies receipt hashes instead of re-exporting. Use
a new output directory for a fresh Blender run or a change of export mode.

To use Mnemos, append the same memory options as above to the coordinator, never
the worker commands. An MCP session is scoped to one invocation, job and actor.
It reads on entry and writes at handoff. No server stays running between commands.
Remembered methods are fixed, versioned descriptions. A failed step records its
category locally. Only a subsequent verified FBX roundtrip for that revision can
resolve the observation and share a matching precaution. No raw exceptions, paths,
asset names or geometry enter the shared lesson. Memory never executes commands.

## Reuse pilot

Inventory the checkout without importing the indexed scripts. Use a fresh report path.
The audit covers Git-tracked scripts outside the top-level tests directory, using bytes
for whole files and Python ASTs for top-level functions of at least 24 nodes.
Function names, docstrings and parameter/return annotations are ignored. The second
pass also masks string and numeric literals. Review matches before consolidation.
Different scales, thresholds, independent validators and standalone deployment
requirements can make two matching implementations unsuitable for sharing.

```bash
python tools/architecture/reuse_audit.py /tmp/agr-reuse.json
python -m dt_ai.continuity.studio jobs/North results/north --toolbox ./local-tools --blender "$DT_BLENDER"
python -m dt_ai.continuity.studio jobs/West results/west --toolbox ./local-tools --blender "$DT_BLENDER"
python -m dt_ai.continuity.toolbox "./local-tools/$RECIPE" AnotherAddress results/maps
```

Use the synthetic Studio input contract above. Keep the toolbox in a separate trusted
local directory outside job and result trees. Set RECIPE from toolbox.recipe in the
coordinator response. The last command only writes preview PNGs to a new directory.
A tool contains the generated PNGs, output templates, hashes of their pixel inputs and a
version binding. Keep it private. Checksums detect accidental damage, not authorship.
There are no stored commands, project paths, geometry, or approval records.
The library is intended for small trials and reads the matching recipes into memory.

Studio validates the new project, profile and material approvals before consulting the
map index. It rebuilds the allocation and UV layout for that project. Changing one
diffuse value invalidates that channel and the NPM atlas. A changed version forces a
cold run. Damaged entries are skipped. If a damaged file blocks a new save, inspect
toolbox.save_error and move the damaged entry aside before running a fresh export.
Only a fresh C001 through C004 pass can publish a recipe and new measurements.
Resuming the same job can use its separate journal before any map or geometry work.
A worker records pending measurements locally. Only the coordinator publishes them.

For a new surface-count bucket (powers of two), Studio compares three paired runs of
scalar and vectorized rectangle checks. All face decisions must agree. Batch needs
a median time below 90% of scalar time. Compatible trials are pooled by generator
version, Python, NumPy, architecture and bucket. A disagreement selects scalar.
Start a fresh toolbox to recalibrate on different hardware. No toolbox flag keeps
the original scalar and per-project preparation path.

The synthetic Blender check C004 compares each triangle's paired XYZ and UV corners
using Euclidean distances up to 0.00001 m and 0.000001 UV units. The fallback for
reordered triangles consumes each source triangle once. It conservatively rejects
unresolved matches. These bounds concern numeric export precision only.
No production gate, measurement tolerance or delivery approval changes.

### Panel, placement and FBX reuse

The same optional `--toolbox` directory can now hold additional intermediates in
`agr-cache-v1`. Keep this directory private. These entries may contain site coordinates,
asset IDs, FBX binaries and embedded images. Share a directory only between jobs
permitted to share the underlying data. Use a new, separate directory for an empty
cache. Keep the per-job SQLite journal local. It has priority over shared reuse.

| Stage | Dependencies | What still runs |
| --- | --- | --- |
| Facade | Individual panel including ID, pose and openings, effective window layout, projections, wall materials, mesh offset, variant and standard | Part numbering, current material mapping, rectangle validation and UV |
| Placement | Ordered points, ground mesh, seed, library and label map | Passport checks, measured facts, stop conditions, plan with current origin and polygon indices |
| FBX | Profile, address token, ordered surface vertices, that profile's UV, Blender path and executable checksum | Fresh archive, independent import of both files and C001 through C004 on each new output |
| NPM FBX only | Embedded atlas bytes | Embedded image comparison |

The bridge currently binds VPM textures externally. A diffuse edit rebuilds the
affected map, atlas and NPM export. It leaves the VPM export reusable if its geometry,
UV and name are unchanged. Renaming the address token invalidates both FBX files.
A code or environment change can invalidate additional entries. Do not rely on a
specific minimum hit rate. The cache stores no scene approval or delivery verdict.

Panel results awaiting verification stay in the job journal across pauses and worker
handoffs. Studio shares newly computed panels and exports only after a successful
Blender roundtrip. For a placement preview, the engine result can be shared after
the committed placement step has status `pass`. A review result stays local. The next
step always constructs the scene plan for this job. Run the following from the checkout
with two compatible placement jobs, each with measured facts.

```bash
python -m dt_ai.continuity jobs/SiteA --expect placement --toolbox ./local-tools
python -m dt_ai.continuity jobs/SiteA --expect scene-plan --toolbox ./local-tools
python -m dt_ai.continuity jobs/SiteB --expect placement --toolbox ./local-tools
python -m dt_ai.continuity jobs/SiteB --expect scene-plan --result --toolbox ./local-tools
```

Check `toolbox.panels`, `toolbox.fbx` and `toolbox.placement` in the corresponding
responses. A miss or invalid checksum triggers calculation. Unsafe links are refused.
An empty stage summary means no shared lookup ran, for example on a journal hit.
The placement preview only emits data. Test with `tests/test_pipeline_reuse.py`.

### Automatic cache selection and linked facade geometry

These pilot modes are optional. The existing commands and explicit toolbox mode
remain available. Continue to use a separate trusted directory per data-sharing scope.

```bash
python -m dt_ai.continuity.studio jobs/North results/north --auto --toolbox ./local-tools --blender "$DT_BLENDER"
python -m dt_ai.continuity jobs/SiteA --expect placement --auto --toolbox ./local-tools
python -m dt_ai.continuity.instances jobs/North results/linked --blender "$DT_BLENDER"
```

With `--auto`, Studio builds multi-panel facades from local templates. It places
each part using its own orientation, offset and panel index. The template key
includes exact dimensions, opening geometry, the effective window layout and
attachments. Only the invocation's common standard, variant and materials are
shared implicitly. Mesh reuse includes the per-triangle material IDs. Each instance
is checked in world space for float32 precision, collapsed triangles and wall
volume. The original per-panel disk cache is still used for single panels.
Studio expands instances before layout, UV and the existing single-mesh FBX export.
Large linked previews should use the separate instances command.

Studio reports the admission decision in `toolbox.policy.export`. The first verified
geometry in an empty library seeds FBX caching. For a new shape in a populated
library, Studio bypasses FBX lookup and storage and overlaps executable hashing
with the export. After a successful roundtrip it records a shape fingerprint.
A subsequent encounter uses the normal cache path, which populates missing entries.
A material colour edit can still reuse the external-texture VPM export. The
fingerprint only selects a strategy. Full dependency keys, Blender identity and
independent C001 through C004 checks still apply. Dispatch and collection share a
revision specific to auto mode. Without Blender, Studio cannot publish new entries.

For placement, `--auto` uses the shared cache starting at 16 points. This is a local
pilot threshold based on measured lookup and engine costs. A 2- or 4-point lookup
was slower than calculation, 8 points were close and 16 or more benefited in the
test fixture. Scene plans are always rebound to the current passport.

The instances command reads a synthetic Studio job with a facade schedule and
writes a compact scene.json, panels.json and preview.json to a new directory.
With Blender it also saves instances.blend, reopens the file and verifies the
shared mesh references, poses, topology, vertices and material bindings. The
geometry-only preview has no UV, textures, FBX or delivery approval. Its templates
and positions may contain sensitive data. The linked scene is a diagnostic artifact.

## Blender batches and facade assemblies

Run on trusted local synthetic Studio jobs with distinct folder names. Use a fresh
output folder outside the jobs and toolbox. The existing Studio CLI remains isolated.

```bash
python -m dt_ai.continuity.batch results/shared jobs/North jobs/East --blender "$DT_BLENDER" --auto --toolbox ./tools-shared
python -m dt_ai.continuity.batch results/control jobs/NorthCopy jobs/EastCopy --blender "$DT_BLENDER" --auto --toolbox ./tools-control --isolated
```

For comparisons prepare equivalent fresh job sets with matching passports and
project IDs in separate parent folders. Omit old SQLite journals. Start with equally
populated toolboxes and include startup and shutdown in elapsed time.

The batch runs sequentially. A private stdin pipe feeds each Blender process.
One writes FBX files and another reads the actual bytes extracted from the bundle.
Both start on demand and reset to an empty scene before each operation. Each
reply must match the request token, operation and FBX checksum. A bridge error
discards the pair. The batch stops on failure and retains earlier verified jobs.
Inspect logs/ and retry explicitly with a new destination. Workers close when
the batch ends. No listening socket or connection to interactive Blender is used.

Each records/<job>.json reports elapsed preparation, UV, export, audit and remaining
time for a fresh preview. Preparation includes concurrent geometry and texture
work once. Individual operations in blender_calls are already included in the stage
times. The bottleneck is the largest measured stage. Its advice is diagnostic.
batch.json ranks the median durations across new previews and divides the largest
by their sum. Its wall time includes worker shutdown. The median job time is
computed independently. Replayed receipts contribute no timings.

In facade.json use an explicit opening recipe, for example

```json
{
  "id": "B1", "kind": "assembly", "rect_m": [0.75, 0.25, 2.25, 1.75],
  "assembly": {
    "kind": "balcony", "columns": 2, "rows": 2, "frame": 10, "glass": 4,
    "depth_m": 0.8, "section_m": 0.05, "guard_m": 0.9
  }
}
```

Balconies project outward and loggias recess into the building. Both require
guard_m above the slab. For curtain_wall and decor omit guard_m and use a suitable
depth such as 0.15 m. Curtain walls must fit the wall thickness. Columns and rows
are integers from 1 to 32. Bind distinct frame and glass IDs from 1 to 35 in the
job's material_map. The measured aperture sets the width and height. These
simplified box members illustrate geometry sharing. They provide no structural,
glazing or clearance certification. Use the instances command to inspect linked
meshes. Use batch with --auto and a toolbox for linked preparation and verified
single-mesh exports.

## Adaptive facade geometry

Use the same strategy option in Studio or batch. This opt-in mode requires a
synthetic facade schedule and a trusted local toolbox. It implies --auto for
the existing map and FBX policies. Plain --auto keeps its previous behavior.

```bash
python -m dt_ai.continuity.batch results/series jobs/North jobs/East --strategy adaptive --toolbox ./local-tools --blender "$DT_BLENDER"
```

The controls --strategy direct and --strategy linked force in-memory world-space
construction or local templates followed by expansion. All three strategies
bypass the panel disk cache to compare the same work. They preserve the existing
surface, UV, export and independent validation contracts. The requested mode is
part of the job revision and follows geometry workers through collection.

On first use, count exact local panel types with the same key as the instanced
builder. Estimate work as one unit per wall, projection and opening plus one per
window or assembly grid cell. The repeated share counts each type's units after
its first occurrence. Above half, use linked geometry. At exactly half, prefer
direct for assemblies and linked for plain windows. These are pilot heuristics.

In the 40–60% interval, subsequent fresh jobs try the less measured mode until
both have at least two verified samples. Each job builds geometry once. A trial
can be slower. Elsewhere, fixed controls can supply the missing observations.
When both medians are available, override the initial rule only for a reduction
greater than 10%. Measurements cover construction, expansion and conversion to
Studio surfaces. They exclude validation, UV, Blender and strategy lookup.

History is grouped by generator version, machine architecture, Python version,
common settings and the multiset of local templates. Only the fingerprint, mode
and timing metadata enter the history files. Use a separate toolbox per machine.
A sequential run retains up to nine observations per mode and workload.
A fresh toolbox starts over. Verification through C004 is required before
saving a timing. A replayed receipt adds no sample. A checkpoint restores its
original choice. Damaged samples are ignored and counted.

Inspect toolbox.policy.strategy in each job record or strategies in batch.json
in job order. The source field distinguishes cold, fixed, insufficient, trial
and history. The sample counts and medians precede the current measurement.
