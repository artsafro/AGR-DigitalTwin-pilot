# AGR-DigitalTwin

Architectural digital twin production: NPM/VPM delivery models per the Moscow regulation
(later IFC) for buildings, Ground, MAF, Flora and UCX collisions, plus an Unreal experience.
Worked on by Claude Code (3D/DCC production), Codex (code and organization) and
Antigravity (research, docs, review) — see `AGENTS.md` and `docs/agents/ROLES.md`.

## Setup (Windows)

```powershell
git lfs install
uv sync
uv run pytest -q
uv run dt profiles check
uv run dt schemas --check
```

Install the pre-commit hook (pipeline gate, `tools/git-hooks/pipeline_gate.py`; historical note in `archive/2026-11:docs/HARNESS_PLAN.md` §16; files over 50 MB committed as links):

```powershell
Copy-Item tools/git-hooks/pre-commit .git/hooks/pre-commit
```

DCC tests use an installed Blender (auto-detected) or `DT_BLENDER`.

## Profiling and incremental builds

Use `agr --profile-run COMMAND ...` for a JSON timing record on stderr. The command
keeps its stdout and exit status. For stage detail, put `--profile-run` **after**
`facade`, `facade-capture`, `facade-texture` or `dt build`. Each successful build
then writes `build-profile.json` beside the results. Wall time includes waits.
CPU time and peak resident memory refer to the calling process only, excluding
Blender and other child processes. Each stage records the cumulative peak and its increase during that stage.
Nested stages overlap.

Pass `--cache-dir PATH` instead of the stage flag to also reuse intermediates.
Use the same private, trusted local cache for successive runs and a fresh output
directory for each facade command. Keep the cache separate from outputs and
project evidence. Example with the development fixture in PowerShell

```powershell
$cache = Join-Path $env:TEMP agr-synth-cache
uv run dt build --job jobs/SYNTH-001/project.json --output outputs/build-v001 --cache-dir $cache
uv run dt build --job jobs/SYNTH-001/project.json --output outputs/build-v002 --cache-dir $cache
```

Facade generation caches individual panels and capture caches their projections.
Texture preparation still evaluates the recipe, UVs, masks and padding. It reuses
baked panels from verified views and finishes, and PNG encoding for identical
channel pixels. Baking, atlas assignment, mixed recipes
and ready-made maps retain their existing behavior. Synthetic builds reuse VPM
maps by channel and the NPM atlas by ordered diffuse recipes.

Keys include computation inputs, implementation hashes and runtime versions.
A checksum failure causes recomputation (`invalid`). Checksums detect damage but
do not authenticate a cache. Discard `agr-cache-v1` between runs to reclaim space.
Without flags no cache or profile is written. Admission, source checks, requested
Blender exports and FBX readback still run. Profiles confer no delivery approval.

### Review assembly across buildings and site elements

With `AGR_JOB` bound to an admitted job, run
`dt build --model site.json --output outputs/scene-v001 --cache-dir PATH`.
Give each run a fresh output directory
and keep the cache outside it. A minimal site manifest might look like this.

```json
{
  "schema": "agr-model/1",
  "root": "site",
  "nodes": {
    "site": {"kind": "site", "children": ["block", "yard", "bench"]},
    "block": {"kind": "building", "children": ["base", "upper"]},
    "base": {"kind": "floor", "children": ["front"]},
    "upper": {"kind": "floor", "children": ["front"], "offset_m": [0, 0, 4]},
    "front": {"kind": "facade", "source": "front/building.json"},
    "yard": {"kind": "ground", "source": "yard/mesh.json"},
    "bench": {"kind": "maf", "source": "bench/mesh.json", "ground": "yard", "offset_m": [4, 7, -0.1]}
  }
}
```

Use identifiers starting with a letter and containing ASCII letters, digits or
underscores. Each node has one local source or an ordered list of children.
All nodes must occur under the root. Shared children instantiate once per path.
Offsets are local XYZ translations in metres. A change propagates through
`children` and `depends_on`. The latter adds a dependency without placing a
second copy. For MAF or flora, an optional `ground` reference binds the asset
pivot to the highest ground surface at its assembled XY. The mesh origin is
the anchor. Its own Z offset is relative to that hit, replacing inherited Z.
Supply an explicit offset for the desired depth. A missing hit or more than
one instance of the referenced ground stops the run. This is a point check.
Full contact, orientation and library placement remain separate steps.

Source files must stay under the manifest directory. Supply an AGR mesh dump
with `units` set to `m`, named meshes, vertices, indexed triangles and positive
material IDs per triangle. A facade can also use the measured `building.json`
from `agr facade`. Its existing generator handles the individual panels.
The output contains a combined review `mesh.json` and `model-graph.json`
with direct dependencies and transitive fingerprints. The review limit is
100,000 leaf instances. This path does not export FBX or grant delivery approval.

### Performance checks

The separate OBSERVE workflow runs for same-repository pull requests, pushes
to main and manual dispatch. It compares the checked out commit to its first
parent. To compare local edits to HEAD, run
`uv run --frozen python tools/check_build_perf.py --base HEAD`.

Both revisions use the same host and the current locked dependencies.
Five alternating pairs measure the synthetic ZIP build, warm reuse and Python
peak RSS where supported. The graph tests time ten schedules of 5,002 nodes
and repeat and edited assemblies of a shared 64-storey synthetic mesh.
New metrics are reported until both revisions support them. A median increase
must exceed both 30% and 15 ms (64 MiB for memory) to raise a warning.
Missing baseline metrics, unexpected cache activity or a warm result differing
from a clean rebuild invalidate the measurement. Findings do not block merges.

## Layout

| Path | Content |
|---|---|
| `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | agent instructions |
| `docs/` | state, roles, workflow, domain rules, pipeline, backlog, cases; `docs/agr/` = AGR knowledge base (Russian originals) |
| `standards/` | locked machine-readable NPM/VPM rules + regulation PDF (LFS) |
| `src/dt_ai/`, `src/twinqa/` | pipeline core and delivery validator |
| `technical_library/`, `tools/`, `adapters/` | operation packages, scripts, MCP servers, DCC bridges |
| `jobs/` | per-object specs, STATE and evidence (outputs local only) |
| `data/` | local only: sources, archives of the former projects |

## Origin

Created on 2026-10-06 from two projects, without their Git history:
DigitalTwinProject (Claude; harness, domain rules, validator, MCP routes) and AGR_Project
(Codex; pipeline code, operation library, accepted cases). Full histories:
`data/archive/*.bundle` (local).

## Audit from a checkout

Use a full Git clone with `uv sync --locked --extra pdf-review`. The supported runtime is the checkout.
Standalone wheels omit the repository-relative tools, adapters, schemas, standards and job scripts.
The Max and AutoCAD lanes require Windows and installed applications.

Run `uv run --no-sync python scripts/audit.py ../audit-results --workers 3` from the repository root.
The output directory must be new. Use `--lane core|ci|extra|blender|sintez` for one lane at a time.
The runner records command lines, durations, exit codes and JUnit counts. Review skipped cases,
mutation misses and missing external inputs before accepting a result. The regression run reads actual branch evidence. Exit 2 for missing
transcripts is unmeasured. The separate references run checks the graders on known examples.
Each pytest lane has its own temporary directory.
Run performance budgets separately from other CPU-intensive work. An unavailable SINTEZ
extension fails the preflight before comparing results. Set `POLY63C_V002` to the published
v002 FBX for both seam tests. Without it those tests are reported as skipped.

### Optional quality reports

Install [Lychee 0.24.2](https://github.com/lycheeverse/lychee/releases/tag/lychee-v0.24.2)
on PATH. Run the following from a full checkout with a local comparison ref.
Use the commit before your change in place of `origin/main` for a narrower comparison.

```powershell
uv run --locked --group quality python scripts/audit.py ../quality-results --lane quality --base origin/main
```

This separate lane checks local Markdown links and anchors offline, enforces the TwinQA
import boundary and compares component eligibility and signed volumes against Trimesh
without repairing input. Diff Cover reports changed Python lines exercised by the selected
geometry tests. An empty denominator is unmeasured. Inspect `diff.log`, `orientation.txt`
(PyInstrument call tree), and `summary.json` in the fresh output directory. A missing tool or
failed check makes this command fail. No coverage threshold applies. The default audit and
delivery gates run independently. Use a separate environment for concurrent runs.

### DCC setup

Use Blender 5.1.2. The common runner resolves an explicit executable, then `TWINQA_BLENDER`,
`DT_BLENDER`, then the pinned Windows path. Set both variables to the same binary for older scripts.
For opt-in tests set `AGR_TEST_BLENDER` to that binary and `RUN_BLENDER_SMOKE=1`.
Revit intake uses `AGR_SCENE_BLENDER` pointing to Blender 4.4. SINTEZ requires the 1.6.1 extension.
For the optional Blender vs bpy matrix set `DT_BPY_PYTHON` to an isolated Python 3.13
interpreter with `bpy==5.1.2`. Leave the legacy Flora override `BLENDER_EXE` unset.
Never use live job approvals for the synthetic tests.

## Optional orientation experiment

Python and NumPy remain the default. The Rust extension accelerates only row
clipping and barycentric hits in `twinqa.geometry.checks`. Install it outside
the checkout with Rust and the Python interpreter used by the audit.

```sh
uvx maturin build --release --locked -i .venv/bin/python -m experiments/orientation-rust/Cargo.toml --out ../orientation-wheels
uv pip install --python .venv/bin/python --target ../orientation-native ../orientation-wheels/agr_orientation-*.whl
export PYTHONPATH="$(cd ../orientation-native && pwd)"
export AGR_RUST_ORIENTATION=1
uv run --no-sync python scripts/audit.py ../orientation-results --workers 3
```

On Windows use the environment's Scripts/python.exe and the wheel built for that host.
The Linux wheel requires CPython 3.13 x86-64. Build for each target interpreter.
Set the environment before starting Python. Unset `AGR_RUST_ORIENTATION` or set
`FAST_ANYTHING_DISABLE=1` and restart to revert. A missing wheel falls back to
NumPy in the application and fails the explicit native audit preflight. Noncontiguous,
unaligned or unsupported dtypes use NumPy. The two Rust functions consume bounded
batches with the original operation order. Do not enable fast-math optimizations.
