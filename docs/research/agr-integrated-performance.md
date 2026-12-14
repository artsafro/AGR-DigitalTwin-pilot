# Digital twin repository integration and development performance

Level full. Scope covers the repository and synthetic controls. Base 1a959e9e, previous experiments through aa0cf4a2. This supersedes the in-memory experiment instructions in [the previous study](twin-development-performance.md). No project acceptance, customer geometry, regulatory thresholds or cloud orchestration changes.

## Reproduction

- Use the existing project environment. Run `dt spec extract --help` and add `--section-search adaptive` to an extraction to opt into a bounded search. The default is reference. [openings.py](../../src/dt_ai/spec/openings.py) selects a spatial index on large sections with few neighbours and few ties. Equal-distance suffixes retain the full NumPy ordering. The method is active in panel detection and storey extraction.
- Run `python tests/evals/opening_search_benchmark.py` and repeat with `--force-index`. Both arms now call the installed extractor directly. The benchmark no longer rewrites function source. Compare the ordered polygon, mouth and unresolved-pair hashes across arms. 50 seeded fixtures matched the earlier reference in both modes. In the concurrent Linux trial the complete 1,024-opening section was 1.90× faster in adaptive mode. Small cases showed variable timing, with no demonstrated gain. Scope is section processing.
- The [synthetic IFC4 pilot](../../experiments/revit-ifc-offline-intake/pilot.py) scans void relations once and retains every host per STEP entity id. Verify with `python -m pytest -q experiments/revit-ifc-offline-intake` in a separate environment with IfcOpenShell. Orphans and multiple hosts must stop extraction.
- For development only, append `--dev-topology-cache DIR` after the structural arguments to [fbx_readback.py](../../tools/blender/fbx_readback.py). Use a trusted private scratch directory on the same machine. A cache record contains successful counts, a versioned key and a checksum against accidental corruption. There is no authentication or eviction policy. The directory may be discarded after use. The standard delivery validator has no cache argument. Recompute from source for every release.
- Cache identity includes exact ordered world coordinates, face lengths and indices, loose edges, tolerance, algorithm, readback and cache implementation digests, runtime, Blender build and indexed mode. A change to UV alone reuses counts while reading fresh UVs. The log reports a hit or miss. On synthetic terrace, ring and dome scenes the fresh and cached JSON reports matched. Median time saved across three warm vs three uncached trials per scene was 18%, 20% and 32% respectively under concurrent load. The 30% target was missed on two scenes. Avoid a default change. A cold run also pays hashing and disk costs.
- Use `agr validate <archive.zip> --profile vpm --decode-diffuse --json` for full-size Diffuse pixel decoding. This identifies a truncated image with an intact header. It does not guarantee PNG conformance or material quality. Without the flag V007 keeps its existing header-only Diffuse behavior outside placeholders.
- In indexed geometry validation a damaged optional local coordinate now produces a diagnostic instead of changing world-space V008 and V009 outcomes. The two-decimal pivot comparison was checked against the installed SINTEZ 1.6.1 helper pivot_offset_from_center and retained.
- Run `python -m pytest -q -n 2 --dist worksteal` for the default local development lane. Concurrent invocations reserve independent short scratch paths per checkout. Explicit external basetemp paths remain caller-owned and must be unique. Continue to use the eight exclusions in [Windows CI](../../.github/workflows/python-app.yml) for the non-DCC lane. The self-hosted workflow is unchanged.
- Swarm collection now rejects duplicate registry or receipt keys. Trainer comparison orders UCX before visual and package checks. The authority for acceptance stays with the existing gates and validated evidence.

## GitHub research queue

These are upstream reference implementations, not installed dependencies. Check license and compatibility again before redistribution. Use synthetic fixtures first. Each experiment must preserve units, classification and stop decisions.

| Area | Primary source and upstream license | Proposed control |
| --- | --- | --- |
| DWG intake | [ACadSharp](https://github.com/DomCR/ACadSharp/blob/master/src/ACadSharp/IO/DwgReader.cs) MIT | Cross-check the CAD adapter's layer, block, coordinate and unit inventory. Require explicit diagnostics for unsupported entities. |
| IFC requirements | [IfcTester](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.9.0/src/ifctester/ifctester/__main__.py) LGPL-3.0+ and [IDS Audit](https://github.com/buildingSMART/IDS-Audit-tool) MIT | Check rules and model separately. Inspect JSON outcomes, including empty selections, before extracting openings. |
| IFC geometry | [web-ifc](https://github.com/ThatOpen/engine_web-ifc/blob/main/src/ts/web-ifc-api.ts) MPL-2.0 | Compare rotated and offset metre and millimetre fixtures with local extraction. Check the entire coordinate transform. |
| IFC semantics | [xBIM Essentials](https://github.com/xBimTeam/XbimEssentials) CDDL | Independently verify storey, host and opening relationships including missing or duplicated hosts. |
| Parametric windows | [Building Tools](https://github.com/ranjian0/building_tools/blob/master/btools/building/window/window_types.py) MIT | Compare twelve frame and reveal combinations after FBX round trip. Verify Blender 5 support. Reject silent count changes. |
| Facade provenance | [Massing Facade Rebuild](https://github.com/hclai-studio/massing-facade-rebuild) MIT | Remove evidence for selected windows. Require questions and provenance before module repetition. No inference from an unapproved render. |
| View validation | [BlenderProc](https://github.com/DLR-RM/BlenderProc/blob/main/examples/basics/semantic_segmentation/main.py) GPL-3.0 | Separate process for depth and instance masks at six fixed views. Detect missing windows and moved balconies, allow color-only edits. |
| Roofs | [py_straight_skeleton](https://github.com/iconbuild/py_straight_skeleton/blob/main/src/py_straight_skeleton/algorithm.py) BSD-3-Clause | Test ridge geometry on equal-pitch L and courtyard roofs. Unknown slope remains an open question. |
| LOD | [meshoptimizer](https://github.com/zeux/meshoptimizer/blob/master/src/meshoptimizer.h) MIT | Compare attribute-preserving simplification with Decimate at equal triangle count. Check silhouettes, seams, bounds and atlas cells. |
| Collision volumes | [CoACD](https://github.com/SarahWeiii/CoACD) MIT | Check arch and stair passage clearance, coverage, overlap and triangle budget with a fixed seed. |
| Triangulation | [CDT](https://github.com/artem-ogre/CDT/blob/master/CDT/include/Triangulation.h) MPL-2.0 | Profile the fallback before changing it. Preserve holes and boundary edges, compare symmetric difference and T junctions. |
| UV packing | [xatlas](https://github.com/jpcy/xatlas/blob/master/source/xatlas/xatlas.h) MIT | Restrict to unconstrained charts. Reject changed phase, material mapping or permitted overlaps. |
| Resumption | [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/src/inspect_ai/_eval/evalset.py) MIT | Interrupt a twelve-case trainer run. Invalidate evidence when model, input, code, grader or configuration changes. Never inherit Gate 1. |
| Agent evaluation | [Promptfoo](https://github.com/promptfoo/promptfoo/blob/main/site/docs/configuration/expected-outputs/python.md) MIT | Compare scenario by instruction version with deterministic existing trainer checks. Count false passes and unmeasured results. |
| State | [CrewAI Flows](https://github.com/crewAIInc/crewAI/blob/main/lib/crewai/src/crewai/flow/persistence/sqlite.py) MIT | Interrupt between output and receipt writes. Consider durable state only after measuring repeated work. |
| Agent examples | [Awesome LLM Apps](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/always_on_agents/release_radar_agent) Apache-2.0 | Adapt the release inventory idea to uv.lock. Use mock releases, no automatic upgrade or external notifications. |
| Orchestration | [AutoGen](https://github.com/microsoft/autogen) code MIT, documentation CC BY 4.0 and [Agent Framework](https://github.com/microsoft/agent-framework) MIT | AutoGen is archived. Evaluate handoff patterns in the existing swarm before considering migration. |

## Training materials from the screenshots

Start with [Anthropic exercises](https://github.com/anthropics/prompt-eng-interactive-tutorial), [evaluation and tool-use courses](https://github.com/anthropics/courses), [Claude Cookbooks](https://github.com/anthropics/claude-cookbooks), [structured outputs](https://github.com/openai/openai-cookbook/blob/main/examples/Structured_Outputs_Intro.ipynb) and [OpenAI evaluations](https://github.com/openai/openai-cookbook/blob/main/examples/evaluation/Getting_Started_with_OpenAI_Evals.ipynb). Apply schemas to receipts and test conflicting fields, missing facts, task ownership and deterministic grading. Preserve separate not_run, not_measured and error states.

[Hugging Face Agents](https://huggingface.co/learn/agents-course/en/unit0/introduction), [MCP SDK](https://github.com/modelcontextprotocol/python-sdk) and [Claude Code](https://github.com/anthropics/claude-code) inform tracing, tool contracts and scope boundaries. Use [Microsoft's 21 lessons](https://github.com/microsoft/generative-ai-for-beginners) and [Google Cloud notebooks](https://github.com/GoogleCloudPlatform/generative-ai) for onboarding. [Karpathy's neural networks](https://github.com/karpathy/nn-zero-to-hero) is optional background. [DAIR.AI](https://github.com/dair-ai/Prompt-Engineering-Guide) and the Andrew Ng / Isa Fulford short course are plausible matches only. The screenshots do not identify the exact guide, short course or course editions. Hosted API and compute costs may apply.

## Source extraction and envelope generation

Baseline 2779c60a. [Reproduction and limitations](../../experiments/revit-ifc-offline-intake/README.md).
All trials used generated fixtures. The three benchmark envelopes in metres and
millimetres survived AGR reconstruction, Blender 5.1.2 FBX export and readback.
The pilot reads strict synthetic IFC4 only. The two stepped fixtures have the
same envelope once the unsupported roof details are removed. This is a small
development set. No real project or native importer was certified.

| Candidate | Control and result | Decision |
|---|---|---|
| IfcTester 0.9.0 | 18 offline controls, including empty coverage, version mismatch and blank values. An explicit whitespace check was necessary. | Optional IDS assertions before generation. Use the same parsed IFC for geometry. |
| Building Tools 1.0.13, 02165346 | Six Blender 5.1.2 runs. On a 6 × 3 m single face the default operator tagged 8.14 m² as window. Creating the walls group first gave 0.64 m² with identical geometry. | Keep out of automatic window generation. Test closed walls and verify face groups before reuse. |
| BlenderProc 2.8.0 | Blender 4.4.3 CPU. All 18 master vs LOD views had identical material masks. Maximum depth change 0.0191 mm. Removing one B01 opening changed 328 pixels over two views. | Optional differential check in a separate process. |
| meshoptimizer 1.3.0 | The indexed test wall went from 3,584 to 360 triangles with all 288 border edges. Unlocked simplification left nine unmatched seam nodes. The three envelopes went from 114 to 90 and from 258 to 184 twice, in both unit systems. | Triangle derivatives only, locked patch borders with material separation and independent area checks. |
| CoACD 1.0.14 | At 1.95 m height the reference passage was 1,000 mm wide. Threshold 0.05 left 974.49 mm, a two-piece limit blocked the centre. Threshold 0.01 left 999.53 mm using four pieces. | Prefer the three exact boxes for this geometry. Engine physics remains untested. |
| Inspect AI 0.3.297 | Local mock classified eight cases correctly and detected seven false positives in the unconditional control. | Keep the existing trainer. These cases do not measure resumption or LLM quality. |
| Promptfoo 0.128.0 | All 16 outcomes agreed with Inspect AI, using the same local providers. | No demonstrated coverage gain over local assertions. |

The shared opening matcher now uses an interval search on the widest axis
and an explicit augmenting path stack. The original selection order agreed
on 250 seeded synthetic contrasts. The old recursion failed on a chain of
1,200 ambiguous openings. On 512 separated, shuffled boxes the median time
for matching alone fell from 2.397 s to 4.95 ms across five alternating
pairs under concurrent load. At four boxes the difference was noise.
Dense candidates can still require quadratic space. These numbers exclude
IFC parsing, geometry, Blender and I/O. The pilot separately measures the
minimum worst-pair displacement and does not apply its 1 mm reconstruction
limit to historical benchmark verdicts.

The optional building-body distance test exposed excessive grid allocation for
a few broad triangles. For at most 16,384 point-triangle pairs, direct batched
measurement avoids grid construction. Larger inputs estimate bucket entries
before allocation and enlarge cells while keeping the same search radius.
On 200 points and 20 triangles the median CPU time of three alternating
runs fell from 138.4 to 4.12 ms. The 1,200 × 45 and 1,024 × 64 controls were
within 2% of baseline. All three agreed with exhaustive evaluation to 1e-12 m.
An independent unit-box test covers grid coarsening. Invalid search radii
are rejected before the retry loop.

## Selected facade panels from CAD and BIM

From a source checkout with the AGR environment active, use a new output directory for every step.

```sh
agr facade elevation.dwg inventory
agr facade elevation.dwg dimensions --request selection.json --measure
agr facade elevation.dwg review --request selection.json
```

Copy the source SHA-256 from inventory/report.json. Check layer roles, placement and outward normals against the source. Example selection.json for a millimetre elevation in model space:

```json
{
  "sha256": "<64 hex digits from inventory>",
  "panels": {
    "south": {
      "layers": {"wall": "WALL", "window": "WIN"},
      "origin_m": [0, 0, 0], "outward": [0, -1], "depth_m": 0.3
    }
  },
  "windows": {"columns": 2, "rows": 1, "inset_m": 0.05},
  "materials": {"wall": 1, "reveal": 6}
}
```

Each CAD panel uses distinct layers with one rectangular wall and optional window and door rectangles (LINE or closed straight LWPOLYLINE). Assign every populated layer or supply top-level `"drop_layers": {"NOTES": "annotations only"}` with reviewed reasons. The origin is the lower left corner on the outside face, looking at the wall. Panel axes are right, inward and up. DXF is read directly. DWG needs Node and DT_CADCRAFT pointing at a prepared CadCraft 0.14.2 checkout with its headless test module and app, plus directory symlink support.

For IFC and RVT replace the panels object with a mapping such as `{"3ZYW59sxj8lei475l7EhLU": {"outward": [0,-1]}}` using wall GlobalIds from inventory. Use IfcOpenShell (tested with 0.9.0.post1). RVT also needs AGR_RVT_IFC pointing at the rvt-ifc executable from rvt-rs 0.29.0. Review converter warnings, proxies and omissions even when generation succeeds. Revit 2025 support is partial. World coordinates use the IFC project frame in metres without a map conversion. Only rectangular vertical solids with explicit through openings are supported. Window and door identity comes from IFC filling relations. Doors and unfilled voids only cut the wall. Check the selection against the original design for missing elements.

For large world coordinates, set an explicit top-level `"mesh_origin_m": [456789.012,6789123.012,0]` near the building. Mesh vertices are relative to this origin. Add it back to recover project coordinates. The schedule stays in project coordinates and the report records the request. Generation stops when Blender single-precision positions would collapse a triangle or move any component by over 1 mm. Filled openings require matching physical bounds in the panel plane within 1 mm and overlap with the wall in depth.

Measurement writes report.json and panels.json without geometry. It requires only the source digest and panel selection plus any layer exclusions. Building mesh.json requires the normal AGR Gate 1 job binding, working material IDs and window parameters. The window library produces draft VPM frames and panes. Inspect the wall checks and source references before using the existing Blender mesh exporter. Review output has delivery_passed=false. Neither external converter changes the approved production intake list.

Run `python -m pytest tests/test_facade_intake.py -m 'blender or not blender'` with DT_BLENDER and the tools above. Optional reference inputs are AGR_BSI_WALL pointing at the [buildingSMART IFC wall](https://github.com/buildingSMART/Certification-datasets/blob/main/IFC%204.0.2.1%20(IFC%204%20ADD2%20TC1)/ISO%20Spec%20-%20ReferenceView_V1.2/wall-with-opening-and-window.ifc) and AGR_RVT_SAMPLE_DIR containing the [public Revit 2025 pair](https://github.com/DrunkOnJava/rvt-rs/issues/356) named 12_Rooms_Door_Windows.rvt and .ifc.
