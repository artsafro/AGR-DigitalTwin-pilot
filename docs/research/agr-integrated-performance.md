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

Each CAD panel uses distinct layers with one straight-edged polygonal wall and optional window and door rectangles (LINE or closed straight LWPOLYLINE). Assign every populated layer or supply top-level `"drop_layers": {"NOTES": "annotations only"}` with reviewed reasons. The origin is the lower left corner on the outside face, looking at the wall. Panel axes are right, inward and up. DXF is read directly. DWG needs Node and DT_CADCRAFT pointing at a prepared CadCraft 0.14.2 checkout with its headless test module and app, plus directory symlink support.

For IFC and RVT replace the panels object with a mapping such as `{"3ZYW59sxj8lei475l7EhLU": {"outward": [0,-1]}}` using wall GlobalIds from inventory. Use IfcOpenShell (tested with 0.9.0.post1). RVT also needs AGR_RVT_IFC pointing at the rvt-ifc executable from rvt-rs 0.29.0. Review converter warnings, proxies and omissions even when generation succeeds. Revit 2025 support is partial. World coordinates use the IFC project frame in metres without a map conversion. Through openings must be rectangular and explicitly hosted. Supported wall profiles are described below. Window and door identity comes from IFC filling relations. Doors and unfilled voids only cut the wall. Check the selection against the original design for missing elements.

For large world coordinates, set an explicit top-level `"mesh_origin_m": [456789.012,6789123.012,0]` near the building. Mesh vertices are relative to this origin. Add it back to recover project coordinates. The schedule stays in project coordinates and the report records the request. Generation stops when Blender single-precision positions would collapse a triangle or move any component by over 1 mm. Filled openings require matching physical bounds in the panel plane within 1 mm and overlap with the wall in depth.

Measurement writes report.json, panels.json and building.json without mesh output. It requires only the source digest and panel selection plus any layer exclusions. Building mesh.json requires the normal AGR Gate 1 job binding, working material IDs and window parameters. The default window library variant produces draft VPM frames and panes. Inspect the wall checks and source references before using the existing Blender mesh exporter. Review output has delivery_passed=false. Neither external converter changes the approved production intake list.

Run `python -m pytest tests/test_facade_intake.py -m 'blender or not blender'` with DT_BLENDER and the tools above. Optional reference inputs are AGR_BSI_WALL pointing at the [buildingSMART IFC wall](https://github.com/buildingSMART/Certification-datasets/blob/main/IFC%204.0.2.1%20(IFC%204%20ADD2%20TC1)/ISO%20Spec%20-%20ReferenceView_V1.2/wall-with-opening-and-window.ifc) and AGR_RVT_SAMPLE_DIR containing the [public Revit 2025 pair](https://github.com/DrunkOnJava/rvt-rs/issues/356) named 12_Rooms_Door_Windows.rvt and .ifc.

### Recognition and the measured building model

```sh
agr facade source.ifc proposal --recognize
agr facade source.ifc measured --request proposal/selection.json --measure
agr facade source.ifc draft --request measured/building.json
```

Review the proposal before measurement. Add the working material and window parameters shown above to the selection or to the parameters object in building.json before generation. Each command uses a fresh directory. Only the last step emits meshes and requires the usual Gate 1 binding.

For IFC and RVT the proposal groups projected wall footprints at common base elevations (rounded to 0.1 mm). It considers the exterior of components enclosing a void. A single long exposed edge supplies a candidate outward normal. The planar overlay uses a 0.01 mm precision grid, the wall frame uses original directions. Check courtyard walls, recesses, staggered bases, incomplete plans and every unselected ID against the source. An empty proposal means manual selection is needed. Space and storey names and relations come from IFC data. Storey elevations are declared attributes, without coordinate map conversion. This command does not infer room labels from geometry.

For millimetre CAD elevations use separate layers with role tokens such as south_wall, south_win, east_wall and east_door. Russian aliases include стена, фасад, окно and дверь. Openings must lie in one wall. Review unassigned layers in report.json, complete origin_m, depth_m and outward, then measure. This is a drawing convention, not automated interpretation of arbitrary floor plans.

The agr-building/1 document stores source-bound parameters, measurements, storeys and spaces. Keep the original DWG, DXF, RVT or IFC. The command remeasures it before every build and rejects stale measurements. Change the selection through a fresh measurement. Edit only generation settings in parameters to try a different design. For example, merge these fields alongside the global windows and materials entries for a panel named south:

```json
{
  "variant": "vpm",
  "panel_windows": {"south": {"columns": 3, "rows": 2, "inset_m": 0.05}},
  "projections": {
    "south": [
      {"kind": "cornice", "rect_m": [0, 1.8, 3, 2], "depth_m": 0.22, "material": 16},
      {"kind": "balcony_slab", "rect_m": [0.5, 0.2, 2.5, 0.38], "depth_m": 1.2, "material": 1}
    ]
  }
}
```

The local rectangle is [left, bottom, right, top] in metres. Projection depth is positive outward. Rectangular projections require continuous support within their panel and cannot overlap its openings or another projection. Check adjacent panels separately. The slab excludes railings and structure. The npm variant uses the existing flat window representation. The wall and projections stay unchanged. Neither variant handles final UV, textures, naming or package approval.

Matching polygonal skins support gables, steps and rectangular openings. For unequal skins the builder handles convex transitions and a two-slope re-entrant roof corner with no openings, with volume and closed-edge checks. Arbitrary curved profiles and roof solids are out of scope. Tests use Shapely 2.1 with GEOS 3.13. Set AGR_RVT_PLANS to the directory containing public Revit pairs 01_Walls, 08_LShapedHipRoof, 13_Rooms_Stairs and 18_WallJoins to exercise paired volumes and additional FBX exports.

## Elevation transfer checks and shared UV edges

These diagnostics use the existing AGR panel frame and the VPM/NPM variants above.
They are development checks. A matching result grants no approval. All dimensions in
building.json are metres. Keep an independent reference and candidate from the same revision.

```bash
agr facade-capture vpm/building.json vpm/mesh.json reference --px-per-m 100
agr facade-check vpm/building.json reference/views.json candidate/views.json
agr uv-phase readback.json SM_Sample_Ground 4096 --period 1 1 --tolerance-px 0.5
```

**Reference.** The first command requires a valid Gate 1 writer binding and a fresh directory.
It repeats the deterministic build using the current window library and rejects a mesh
that differs from the supplied VPM measurements or parameters. It samples the isolated front skin and the windows
of each named panel at pixel centres using orthographic projection and nearest depth.
The image uses diagnostic colours, with glass identified by windowgen material 10.
The projection omits doors, projecting slabs, cornices, neighbouring walls, other occluders,
lighting and final textures. Use a higher sampling rate for small panes.
The output manifest binds each panel's image and glass mask by SHA-256.

**Candidate.** Supply an independently produced unlit view of each transferred side,
in the same palette as the reference, and a binary glass classification from material IDs
or the actual transferred mask. Use the reference building even when the target mesh was
rebased. Correct for the mesh origin before declaring camera coordinates.
The checker also accepts pairs of externally rendered unlit images with consistent colours.
There is no requirement for VPM and NPM vertex numbering to match.
Both manifests have this shape, with real hashes in place of placeholders.

```json
{
  "schema": "agr-elevations/1",
  "building_sha256": "<sha256 of building.json>",
  "reference_sha256": "<sha256 of the original views.json, candidate only>",
  "views": [
    {
      "panel": "south_wall",
      "camera": {"projection": "orthographic", "origin_m": [0,0,0], "outward": [0,-1], "px_per_m": 100},
      "source_render_sha256": "<sha256 of this side's original PNG, candidate only>",
      "render": {"file": "south.png", "sha256": "<sha256 of RGBA PNG>"},
      "glass": {"file": "south-glass.png", "sha256": "<sha256 of L PNG>"}
    }
  ]
}
```

Both PNG files live beside their own manifest. Alpha 255 means covered, 0 means absent.
Glass has value 255, all other samples 0. No anti-aliasing, colour management changes or
lossy compression. Origin is the lower-left panel corner in project XYZ. For outward
(nx, ny), image right is (-ny, nx), up is +Z. Start sampling half a pixel from the origin,
with PNG rows stored top first. Canvas width and height are the ceilings of the respective
panel dimensions times the shared pixels per metre. Limit 32,768 per axis, 16,777,216 pixels
per side. A single source scale and the complete measured panel set are required.
Render identity, orientation, side coverage, lost or added glass, opaque pixels classified
as glass outside measured windows and per-window overlap and centre shift are checked.
Positive shift means right or up. Values are local to each opening. A mask that leaves its
opening entirely has no measured centre there. Every changed visible RGB pixel counts.
This is a strict pixel comparison. It cannot certify subpixel placement, the truth of
user-supplied metadata, or glass identity from RGB alone. Inspect the actual material pass.

**Shared edges.** Use a structural readback from tools/blender/fbx_readback.py.
Select one mesh with a single UV set and a square texture resolution. The command compares
pairs of polygons of the same material at shared vertex indices. Repeat --seam A B for
intentional cuts. Only specify --period U V for repeated imagery (positive UV units).
Default compares literal UV offsets. A changing integer offset along an edge can introduce
a phase mismatch between its endpoints. Gaps are maximum absolute axis errors in pixels.
The exploratory 0.5 px tolerance is configurable. Split vertices, boundary edges and
different materials are counted separately where possible and never welded. No comparable
edges returns not_run. This check cannot detect a discontinuity in the texture image itself.

The read-only commands emit JSON on stdout with exit 0 for a match or measured pass,
1 for discrepancies or no comparable edges, 2 for invalid input. The density helper
in ground_cake scales continuous charts together. It refuses a partial repair across a
continuous edge or an infeasible common scale. Density repair treats seams within
its tolerance_px (0.5 by default) as continuous. Larger offsets remain separate. This helper is not enabled automatically
in any production route.

Regression cases in tests/test_transfer_review.py cover a shifted final window with the
same window count, a missing side, wrong camera or scale, swapped masks, false glass on
a white panel, blank coverage, stale bindings and an orthographic sample on a pixel boundary.
Tests for shared UV traces and glass are in tests/test_ground_density_phase.py and
tests/qa/test_glass_uv.py. The implementation uses the existing NumPy, Pillow and Shapely
dependencies. No external vision model or network service is required.

## NPM facade texture methods and FBX review

For a measured `agr facade` draft with `"variant":"npm"`, choose **atlas** or **bake**
in a recipe. No method is implicit. The atlas workflow accepts an NPM-only building.
Use this optional diagnostic at OKS step 5. Keep the existing master, delivery gates,
packaging and approval process. All paths in recipes are relative to the recipe.
Use a fresh output directory. Preparation requires Gate 1, including when Blender is omitted.

```bash
agr facade-texture npm/building.json npm/mesh.json recipe.json review --blender /path/to/blender
agr facade-readback review review/npm.fbx --blender /path/to/blender
agr facade-readback review another.fbx --blender /path/to/blender --html > another-review.html
```

**Optional compact geometry.** Set `"compact":true` alongside `"variant":"npm"`
in the `agr facade` request before texture preparation. The existing profile builder
triangulates perforated rectangular walls around the measured openings. Windows,
projections and profiled walls keep their original builders. This option requires
the source measurements and regenerates geometry before UV assignment. Triangle
counts and build time depend on the openings. Keep the original request for comparison.

**Atlas with existing artwork.** Use top-left PNG pixel-edge rectangles [x,y,width,height].
Assign panel IDs and opening IDs explicitly. A reused window region has the same upright
orientation, appearance and physical size at each use. Different cuts require separate names.
The original diffuse PNG is retained byte for byte. The glass mask is an 8-bit grayscale
PNG with only 0 and 255. Mark only actual glass. A white wall alone never signifies glass.

```json
{
  "method":"atlas", "size":256, "diffuse":"d.png", "glass":"g.png", "trim":"edge",
  "regions":{"face":[104,12,120,80], "pane":[30,20,40,40], "edge":[16,110,8,8]},
  "panels":{"south":{"wall":"face", "windows":{"32":"pane"}}}
}
```

**Atlas from components.** For the same assignments, omit the two top-level image
paths and replace the regions with named images. All regions keep their original
resolution. A deterministic placement searches available corners without rotation,
adds 4 pixels of edge extension on each side and enforces 8 pixels between distinct
regions. Failure to find a fit stops the build. This heuristic gives no guarantee of
optimal packing. A supplied atlas must already have sufficient spacing and padding artwork.

```json
{
  "method":"atlas", "size":256, "trim":"edge",
  "regions":{"face":{"image":"wall.png"}, "pane":{"image":"window.png","glass":"pane-mask.png"},
             "edge":{"image":"trim.png"}},
  "panels":{"south":{"wall":"face","windows":{"32":"pane"}}}
}
```

**Reuse and selective baking.** Component recipes also accept a shared file,
e.g. `"regions":"shared/regions.json"`. Its contents are the region dictionary
itself. Only assigned entries are loaded. Image and mask paths in that file are
relative to its directory. Use optional `size_m` to bind artwork to measured
width and height. Repeating tiles require both `size_m` and `px_per_m`. Their
phase starts at the lower left. A library swatch uses the current AGR material
table and records its version, digest, RGB and roughness in the layout. Use
approved opaque nonmetallic solids without emission. A single solid swatch
can cover walls of different sizes. Material IDs on the geometry remain unchanged.

For a mixed atlas, add a top-level `bake` reference and mark individual regions
with `{"bake":true}`. This example takes a repeating wall tile, a VPM window and
a library trim. Use the measured opening IDs for the actual building.

```json
{
  "method":"atlas","size":512,"trim":"edge",
  "bake":{"building":"vpm/building.json","views":"reference/views.json"},
  "regions":{"face":{"image":"brick.png","repeat_m":[0.3,0.24],"size_m":[3,2],"px_per_m":100},
             "pane":{"bake":true},"edge":{"library_id":54}},
  "panels":{"south":{"wall":"face","windows":{"32":"pane"}}}
}
```

Each baked window takes its own upright crop from the matching VPM projection.
Baked walls omit openings and extend the wall colour four pixels into cutouts
for linear filtering. Keep baked boundaries on whole pixels. Repeated
baked regions require matching dimensions, diffuse pixels and glass masks. Give
different frames different names. Omit the bake reference for an atlas made
entirely from artwork and library swatches.

**Bake.** Project the measured VPM front views onto the matching NPM. Use
`facade-capture` or a registered unlit render and material mask in the format above.
The diagnostic palette in a default capture must be replaced by approved colours
for a finished appearance. Optional `finishes` repeat a physical RGB finish on opaque
wall pixels only, with the pattern anchored at the bottom left in metres. Frames
and glass come from the visible VPM surfaces. This is a planar diffuse bake without
lighting. It does not sample arbitrary shader graphs, normal maps or off-axis faces.

```json
{
  "method":"bake","size":2048,"trim":[80,74,69],
  "building":"vpm/building.json","views":"reference/views.json",
  "finishes":{"south":{"image":"brick.png","repeat_m":[0.3,0.24]}}
}
```

The two methods preserve measured geometry and working material IDs. Review the
physical repeat and aspect ratio of supplied artwork. One atlas per build, 256,
512, 1024 or 2048 square, RGB PNGs without alpha, 3 MiB per output map. Opaque
glass only. White diffuse and metallic, black roughness on glass. Other samples use
metallic 0 and a diagnostic roughness of 160 unless a library swatch specifies
roughness. Without glass, each uniform scalar map uses a 128 by 128 placeholder. The flat trim swatch covers backs,
reveals and additional projections. See [NPM textures](../domain/uv-textures.md#npm-textures-app1).
Single UV channel. The program records source hashes, atlas rectangles, image hashes
and mesh binding in layout.json. Keep the reference directory immutable.

Without Blender, preparation stops after mesh.json, layout.json and RGB maps.
With Blender, the existing mesh exporter embeds the three PNGs. A fresh process
imports an isolated FBX with image search disabled. The checker compares the object
set, polygon indices and winding, per-face material names, world geometry (0.1 mm
per axis), per-corner UVs (0.01 texel per axis) and packed bytes connected to the
corresponding shader sockets. An additional texture coordinate transform requires
inspection. A visible difference triggers review even below the numeric tolerances.
An incompatible material binding can make the preview unavailable. The tolerances
are experiment settings. Reordering
vertices or polygons can cause a discrepancy even on equivalent geometry.
The HTML shows the reference, FBX and changed samples in the isolated elevations.
The colour view excludes lighting, trim and the roughness channel. A structural check
still compares all mesh faces and embedded map bytes. Review the reference artwork
separately. The commands compare against an explicit reference and never approve
delivery. Standalone readback returns 0 on a match, 1 for discrepancies and 2 for
invalid inputs or an unavailable importer. Preparation refuses to publish a failed
round trip. CI probes live in tests/test_facade_texture.py.
