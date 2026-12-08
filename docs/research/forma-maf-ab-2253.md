# Forma as the first MAF modelling step: paired Staropetrovskiy experiment (#2253)

**Recommendation: keep Blender as the default first step.** Keep Forma available for an optional disposable blockout, not as a mandatory stage. In this set it reduced summed observed time by **28.9%** and Codex tokens by **22.7%**. But every Forma export needed mesh repair on import before the common finish, the first rack was visibly misbuilt with a 2,045 mm length error despite a clean strict-engine status, and neither arm verified the canopy's labelled radii. Smaller meshes did not establish equal visual fidelity or substitute for FBX/material review.

## Inputs and protocol

Frozen before modelling at `eb52a39927a372444ed0d2886b461813b9bc0657`. Source: `261009_БЦ Старопетровский_ДКБ.pdf`, SHA-256 `f2d78635c04739032e81539e92e9a4ea13c9a2b63bb40cd662c04167abb8ac59`, read back unchanged after the experiment. The #1500 work under `C:/x/staropetrovskiy-maf-claude/` corroborated the source identity and provided the drawing crops, not model geometry. PDF pages below are one-based; the long, wide and up axes are X/Y/Z (metres in the tools). The bin photo governs the side aperture under the lid.

| ID | Frozen specimen | PDF | X × Y × Z (mm) |
|---|---|---|---:|
| T02 | Tiide TID180B bench, slats, back and U frames | 73, row 2 | 1804 × 454 × 791 |
| T08 | Berlin PG80516930 cylindrical bin with side aperture | 73, row 8 | 516 × 516 × 930 |
| T23 | Mielon SM100 rounded bollard | 75, row 23 | 70 × 60 × 1050 |
| I08 | Type 2 smoking canopy, curved plan, scalloped elevation | 54, facade/plan/end | 12100 × 3265 × 3765 |
| T22 | Monokhrom ВП 029 rack with alternating height arches | 75, row 22 | 2500 × 850 × 1100 |

Ten initial `codex exec` calls (CLI 0.160.1; same default model selection) used distinct empty working directories, ephemeral read-only sessions with shell and unified execution disabled, the same source per pair, and zero tool calls in the JSONL. All ten recipes were captured before executing **any** build. Three further threads received only their arm's previous recipe and measured defects; all 13 native thread IDs are distinct. Two concurrent authoring calls at most; one task-owned headless Blender at a time. Existing Blender sessions and live Max were untouched. No GPU render, atlas, library writes or route change.

- **A:** Codex authored Blender 5.1.2 `bpy` geometry. **B:** Codex authored Forma-Pipe; pinned `forma-3d@0.4.4` WASM with `eval --strict --scene` exported GLB under `C:/x/forma-test/issue-2253-run7554/`.
- Common Blender finish: evaluate parts in world metres, record raw split topology, restore B vertices within each part with a 1 µm merge distance where needed, clear imported custom normals, 40° angle smoothing, smart UV, triangulate and export FBX. Each FBX was imported in a separate factory-startup, autoexec-disabled process; no final bbox rescale. RGB appearance on the sheet follows the read-back materials, not the model author's requested colours.
- Absolute X/Y/Z errors use fresh FBX world bounds. Mean is across axes, and the aggregate mean across all 15 equally weighted axes per arm. `Closed` refers to mesh parts: zero boundary edges, non-manifold edges/vertices, winding conflicts and degenerate faces. It does not prove a single union, no collisions between parts, or outward winding for every solid. The rework screen flags ≥100 mm axis error, invalid part topology or incomplete/degenerate UV; it is deliberately strict at the boundary and **not** the [delivery rule](../domain/areas/groundel-maf.md).
- Observed time sums CLI authoring and all build/finish/fresh-readback run wall times for each case. It includes subprocess launch and failed-quality attempts; excludes scheduling/inspection, common setup and sheet generation. Summing possibly overlapping authoring calls is **not** the batch duration. Tokens are provider-input plus output as reported, including cached input; output already includes reasoning. Small paired sample, one initial generation per cell, no fixed seed or repeated timing trials.

## Final FBX readback

| Case | X × Y × Z (mm) | Max / mean absolute error (mm) | Closed / non-manifold edges, vertices | Triangles | Attempts / rework | Observed s | Input + output tokens |
|---|---:|---:|---|---:|---:|---:|---:|
| T02 A | 1804.00 × 454.00 × 787.27 | 3.73 / 1.24 | yes / 0, 0 | 3028 | 2 / 1 | 59.62 | 44334 + 2241 |
| T02 B | 1804.00 × 440.00 × 790.77 | 14.00 / 4.74 | yes / 0, 0 | 744 | 1 / 0 | 23.68 | 17510 + 582 |
| T08 A | 516.00 × 516.00 × 930.00 | 0.00 / 0.00 | yes / 0, 0 | 1916 | 1 / 0 | 27.83 | 16703 + 1129 |
| T08 B | 516.00 × 516.00 × 930.00 | 0.00 / 0.00 | yes / 0, 0 | 1148 | 1 / 0 | 18.28 | 22252 + 343 |
| T23 A | 70.00 × 60.00 × 1050.00 | 0.00 / 0.00 | yes / 0, 0 | 428 | 1 / 0 | 16.09 | 21435 + 376 |
| T23 B | 70.00 × 60.00 × 1050.00 | 0.00 / 0.00 | yes / 0, 0 | 44 | 1 / 0 | 15.77 | 17536 + 231 |
| I08 A | 12087.90 × 3265.00 × 3765.00 | 12.10 / 4.03 | yes / 0, 0 | 3900 | 2 / 1 | 80.86 | 43639 + 3334 |
| I08 B | 12078.73 × 3265.00 × 3765.00 | 21.27 / 7.09 | yes / 0, 0 | 2844 | 1 / 0 | 43.01 | 19193 + 1685 |
| T22 A | 2464.00 × 849.32 × 1100.00 | 36.00 / 12.23 | yes / 0, 0 | 4008 | 1 / 0 | 23.89 | 16718 + 804 |
| T22 B | 2500.00 × 850.00 × 1100.00 | 0.00 / 0.00 | yes / 0, 0 | 2544 | 2 / 1 | 47.36 | 36014 + 1190 |
| **A total** | | **36.00 / 3.50** | **5/5** | **13280** | **7 / 2** | **208.29** | **142829 + 7884** |
| **B total** | | **21.27 / 2.37** | **5/5** | **7324** | **6 / 1** | **148.09** | **112505 + 4031** |

First-pass totals were already shorter for B (124.94 s versus 141.74 s), but B's T22 took longer than A after rework. The final 44.85% triangle reduction is not controlled for level of detail: A used much denser profiles on the bench and bollard, and the B bench's slat gaps read less distinctly. The final renders show the silhouette and actual openings, not finish approval; A's diffuse-only colours read largely grey after FBX, while B's wood and metal are visibly distinct on T02. Both bin apertures are more angular than the passport. The CPU sheet renders identical orthographic camera, projection, target and pixel scale for each A/B pair; the uncalibrated passport view is shown for reference, not claimed camera parity.

### What needed rework and what Forma did or did not express

| Initial result | Independent rework result |
|---|---|
| T02 A: coincident loop-end rings/caps, 24 degenerate triangles and 32 zero-area UV triangles | Periodic ring connectivity without duplicated cap; final 0 and 0. |
| I08 A: rail swept below grade and overrun at lamella endpoints; 120.00 mm max and 8 winding conflicts | Bounded rail and oriented caps; 12.10 mm max, 0 winding conflicts. |
| T22 B: radians passed to degree-taking `rot` and one arch double-translated; 4545.18 mm length and wrong arch plane despite strict Forma exit 0 | 90° rotation and one translation per arch; six separated arches, 2500.00 mm length. Synthetic radian/degree controls reproduce the changed axis. |

- **Arches/profiles:** B expressed the rack arches and bench U-frame profiles with Forma primitives/sweeps. The I08 recipe uses sampled plan/elevation strips and boolean-trimmed lamellae, not the drawing's exact plan R18655/R14200 or elevation R4330/R3235. A also approximated those radii. This is an unachieved source feature in the experiment, not proof that Forma cannot express an exact circular profile.
- **Openings/perforation:** B cut the bin's upper side aperture through the curved shell. On the two real T08 FBXs three +X centre rays at Z=0.78/0.81/0.84 m hit the opposite interior wall first; a solid-wall control at Z=0.60 m hit the front exterior first (both arms). A synthetic Forma plate with a through-hole was closed, genus 1 and 0.084 m³ versus 0.100 m³ for its unperforated control. No dense perforated production MAF was in this sample; there is no fidelity or throughput result for one.
- **GLB → FBX cost:** All five B imports showed raw boundary edges (96–5654 per case) and needed an intra-part 1 µm weld (9858 vertices removed in aggregate). Final B Blender reset/import/evaluated copy + weld/smooth/UV/FBX took 0.275–0.628 s inside Blender per case, excluding process launch and fresh readback. Median finish-only time (cleanup/smoothing, UV, FBX, without A modelling or B import) was 0.071 s A and 0.044 s B; less work on lower-triangle outputs is not a format advantage on matched meshes. The warm Forma CLI process added 2.853–4.143 s per final B build; its internal evaluation reported 23.47–326.58 ms. B's total build and readback time was higher (39.84 s versus 24.77 s), offset by shorter Codex authoring in this sample. Weld, smoothing and FBX are not optional; no cross-part welding, smoothing-group or per-face material-ID parity was demonstrated. All ten outputs have one UV channel on every part and no zero-area UV triangles, not an audited atlas or UV seam/texel result.

If a follow-up considers promotion, require exact section/radius witnesses on source-defined profiles, an audited material-ID and smoothing handoff, a tested small real perforated MAF, and repeated paired trials at comparable detail. Do not use these experimental FBXs in production.

## Evidence and replay

`G:/Мой диск/AGR-evidence/forma-maf-test/run-7554/`, manifest `SHA256SUMS.txt` (published digest in the PR). `verdict-ru.txt` is the five-line verdict and `comparison-ru.md` the readable comparison. `summary-02/forma-vs-blender.png` is the 1545 × 2032 final sheet (SHA-256 `55af38516aca8ec598a5c810b0a96a2d77d5eb4e7f893bf7ffe2b4c4c7be13df`). `summary-02/results.csv` and `results.json` hold full data; `summary-01/` holds the initial screen. The input freeze and its checksum are copied under `frozen-inputs/`. The ten recipe directories retain author JSONL, original/revised source, build logs, intermediate GLB where applicable, FBX and readbacks. `replay/` has the task-local runner sources; only `consumer.py <evidence-root>` reads the archived dataset in place, while modelling commands target the original versioned scratch tree and require fresh destinations. `probe-02/` contains the four synthetic Forma controls, not Staropetrovskiy models. Nothing from the archive is a release deliverable.
