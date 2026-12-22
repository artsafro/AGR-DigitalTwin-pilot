# Moskovsky school 1200: NPM site revision from a new DWG, v007

## Acceptance

- 2026-12-22 16:44 (UTC+3), «Принимаю», in chat, on version 2 (`itog_rev_2026-12-22_v2`, internal v007).
- Accepted: the NPM landscaping (Ground, MAF, lamps, Flora) shown in Blender 5.1.2 with the ZIP loaded in SINTEZ AGR Checker.
- Seen before that and found acceptable in v006: playgrounds, dashed markings, rubber.
- Not covered: the building (unchanged FBX), the 28 manual SINTEZ items, the UKEP signature, customer approval, `dt qa xview` (fails, 478 faces on v006; 440 in the previously delivered file).

## Inputs

| Input | SHA-256 |
|---|---|
| Delivered scene `scene.max` | `7fe1f957…fec4` |
| New SPOZU DWG | `1df6f439…b2ed` |
| Lighting ZIP | `f3d3b615…3761` |
| Visualization `PERSP_3_NEW.max` | read live, unsaved changes, no hash |

Result ZIP `02c14693…af8519`: 131 203 site triangles; SINTEZ 1.6.1: 43 pass, 0 fail, 1 review (signature), 28 manual.

## What worked

- The delivered scene equals the old DWG, so old DWG vs new DWG is the exact change list.
- Merged meshes split back into instances: a constant face count per type proves the split.
- Residuals to drawing anchors showed one rigid drift of all MAF and lamps (0.263°); one inverse transform fixed them all.
- SINTEZ run on the delivered ZIP first gave a baseline for the new one.
- Plant planes trimmed at the obstacle by moving two vertices and interpolating UV: 2 186 crossing faces to 0.
- Covers mapped continuously over whole 16 m cells at 31 px/m: no jump between charts, repeat 16 to 32 m.

## What failed and the fix

- v006 went to review with plants cutting canopies and the fence: SINTEZ and the job check did not measure it. Now counted by triangle overlap.
- A 2 m texture repeat was inherited from the delivered atlas and rejected as unreadable.
- `agr ground site` silently lost one 29.4 m² zone: restored in the hook, issue 2439.
- Moving near vertices apart turned micro faces over on a fire pad: near points are now snapped first, and the build stops on any turned face.

## Reuse

- Object-specific: drawing block names, atlas regions, hooks in `jobs/moskovsky-sosh1200/revision-2026-12-22/hooks/`. They read working data from `C:/x/moskovsky-rev` (this workstation only).
- Candidates for shared tools: issues 2437, 2438, 2440, 2442. A second site is needed before generalising.
