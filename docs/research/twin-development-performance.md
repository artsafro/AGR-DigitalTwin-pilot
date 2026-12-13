# Faster iterations from source to digital twin

Research snapshot, 2026-12-13. Check level standard. Scope is developer feedback time and repeatable extraction. No project files, validation thresholds, CI configuration or production defaults changed by this experiment.

## Section openings

[close_section](../../src/dt_ai/spec/openings.py) computes and sorts all distances for each dangling endpoint even though the search radius is 8 m. [Shapely STRtree.query](https://github.com/shapely/shapely/blob/2.1.2/shapely/strtree.py#L108-L138) returns bounding-box candidates. Shapely 2.1.2 is already pinned ([BSD-3-Clause](https://github.com/shapely/shapely/blob/2.1.2/LICENSE.txt)). The [experiment](../../tests/evals/opening_search_benchmark.py) keeps the exact metric, pier rejection, mouth pairing, winding and unresolved-break behavior. An equal distance triggers the original full ordering for that suffix. Selecting only the nearest neighbour would lose the next valid candidate after a pier.

Run in the locked project environment from the checkout root.

```bash
uv run --frozen python tests/evals/opening_search_benchmark.py > adaptive.jsonl
uv run --frozen python tests/evals/opening_search_benchmark.py --force-index > indexed.jsonl
```

The original runner built a pinned candidate in memory. The [integrated runner](agr-integrated-performance.md) now calls both implementations directly. Each row contains raw durations, the index invocation count, tie fallback count and SHA-256 over the polygon WKB, ordered opening mouths including depths and unresolved pairs. Any mismatch stops the run. A changed reference requires manual review.

Python 3.13.5, Linux. There are 18 repeated cases with five alternating pairs and 32 seeded rotations with one correctness pair each. The adaptive run on 8a228eac used the index on 10 of 50 cases. Forced indexing on main 1a959e9e exercised all 50 cases in 122 pairs. All 50 output hashes agreed across both runs and their references. The same fixtures were reused, so these are development results only.

| Synthetic input | Adaptive baseline median ms | Adaptive candidate median ms | Forced index speed ratio vs its own reference |
| --- | ---: | ---: | ---: |
| 12 openings | 1.51 | 2.14 | 0.73 |
| 256 openings | 30.66 | 32.54 | 0.86 |
| 1024 openings | 254.89 | 126.29 | 2.00 |
| 384 equal-gap openings | 62.06 | 63.58 | 0.59 |
| 512 widely separated breaks | 285.30 | 39.82 | 8.65 |
| 512 openings plus unresolved breaks | 88.96 | 64.43 | 1.22 |

Speed ratio is reference time divided by candidate time. The sparse input has no bridgeable gaps. It is a stress case. Timings cover one complete section operation including polygonization. Other processes ran concurrently. Adaptive thresholds of 900 endpoints, 32 neighbours and four tied samples out of 16 are hypotheses. Small cases use the reference loop and show timing noise. Keep this outside production pending independent multi-storey tests with courtyards, nested contours, disconnected outlines, unit conversion and realistic endpoint distributions. Compare the entire extracted specification and every stop, then measure wall time and peak memory on the supported platforms.

## Regression scheduling

The [workflow](../../.github/workflows/python-app.yml) uses a single Windows runner. [pytest-xdist work stealing](https://github.com/pytest-dev/pytest-xdist/blob/v3.8.0/src/xdist/scheduler/worksteal.py) ([MIT](https://github.com/pytest-dev/pytest-xdist/blob/v3.8.0/LICENSE)) already ships in the development environment. In the first local serial run, 69.71 seconds of test durations belonged to one file, test_spec_contour_shapes.py. Scheduling entire files leaves one worker with most of the cost.

Local wall times including startup on 8a228eac were 94.45 and 84.60 s (serial), 81.39 and 99.65 s (loadfile), 61.11 and 65.59 s (worksteal). All six runs produced 685 passes and one skip with matching JUnit class, name and outcome multisets. Parallel jobs used two workers. Some measurements overlapped on the same Linux host. The sample covers 13 specification test files only.

For reproduction use the following command in Bash and repeat with either `-n 2 --dist loadfile` or `-n 2 --dist worksteal`. Use a distinct JUnit path per invocation. Compare the multiset of test classes, names and outcomes including skips. Keep the same eight exclusions and verify side effects on Windows before any CI change.

```bash
uv run --frozen python -m pytest -q tests/test_spec*.py --junitxml=spec.xml -m "not blender and not dcc and not acad and not perf and not job and not max and not panel_texture and not native_max"
```

## Follow-up candidates in order

1. **Repeat Blender analysis.** Borrow the separation of keys and stored outputs from [Bazel DiskCacheClient](https://github.com/bazelbuild/bazel/blob/master/src/main/java/com/google/devtools/build/lib/remote/disk/DiskCacheClient.java#L313-L333) ([Apache-2.0](https://github.com/bazelbuild/bazel/blob/master/LICENSE)). Prototype a local development-only cache before BVH construction in [fbx_readback](../../tools/blender/fbx_readback.py). Hash exact ordered world vertices, polygon and edge indices with lengths, tolerances, strategy, implementation and runtime versions. Cache only successful topology counts with verified integrity. Recompute UVs, materials and verdicts. Test cold, warm, UV-only, topology, transform, version and corrupt-entry cases on three unrelated synthetic scenes. Require zero stale hits, identical reports and at least 30% shorter median warm wall time. Run release checks fresh.
2. **Identify affected floors after IFC edits.** [IfcDiff](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.9.0/src/ifcdiff/ifcdiff.py) ([LGPL-3.0-or-later](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.9.0/src/ifcdiff/pyproject.toml)) is a diagnostic candidate for the [offline IFC pilot](../../experiments/revit-ifc-offline-intake/README.md). Track host relations and opening cuts explicitly because the primary list excludes feature elements. Mutate walls, openings, units, shared types, placement and identifiers. Compare projected affected floors with full extraction via [spec comparison](../../src/dt_ai/spec/compare.py). Any ambiguous mapping requires full recomputation. Keep native Revit intake unchanged.
3. **Compare contour operations.** Test [Clipper2](https://github.com/PolyClipping/Clipper2/blob/main/CPP/Clipper2Lib/include/clipper2/clipper.h) ([BSL-1.0](https://github.com/PolyClipping/Clipper2/blob/main/LICENSE)) against [outer_contour](../../tools/methods/body/outer_contour.py) in an isolated process. Include IPC in timings. Check winding, courtyard treatment, gap thresholds, mitre limits and adjacent buildings under integer rounding. Reject any changed acceptance decision or geometry outside existing tolerances. Target at least 1.5× median improvement.
4. **History-based CI partitioning.** Consider [pytest-split](https://github.com/jerry-git/pytest-split#readme) ([MIT](https://github.com/jerry-git/pytest-split/blob/master/LICENSE)) only if independent parallel runners become available and work stealing is inadequate. Validate every test identity, fixtures, repeated failures and newly added tests against serial CI.

These four items are proposals. No third-party code was vendored or dependency added.
