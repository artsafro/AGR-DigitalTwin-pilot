Current run: Ground NPM v003 and diagnostic site NPM v001 (not passed).
Source: [sources.json](sources.json) and the sealed evidence snapshot below.
Next gate: resolve the diagnostic package failures; Ground texture review is closed.

# moskovsky-sosh1200 — state

Cell `ground-npm`, trail `routes/site.md`. Stage: **Ground v003 built (IDs + textures on frozen geometry)**.
**v002 geometry accepted by the user 2026-11-26** (frozen). `passed=false`, no deliverable package.

## Evidence location

Read-only snapshot: `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/`.
`SHA256SUMS.txt` covers 507 files; its SHA-256 is `596ec6e997a5a2bd259f2872a752092963a35b874b5cf1b4ed17cbd5ef04a687`.
The snapshot preserves old reports, logs and configs verbatim, including their original workstation paths.
Do not execute them in place or write into the snapshot. Use the relocated specs for input lookup and a new
working directory for any future runs. Individual reusable MAFs are [library drafts](../../library/published/catalogue.json)
from #1985; the assembled MAF review and assembly inputs are historical job artifacts, not library entries.

Historical scripts: `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200-scripts/`.
The separate `SHA256SUMS.txt` covers 12 original scripts (`original/`, Git `5f5cf971`) and two
relocated variants (`relocated/`, Git `1ae7efb4`). Its SHA-256 is
`9706076f1c10d50b5485adb0f32a750f461582975a5ba09143f4d12865e9bbfc`.
These are read-only provenance, not a supported route or in-place replay. The original 507-file seal is unchanged.

## User decisions (2026-11-26)

- **No building-footprint hole**: footprint area capped, part of ID02 Paving (user deviation from D251 / hole
  practice for this job): `base_id 2`, `footprint_min_area 1e9`, unhatched -> ID02.
- One lawn cover ID05 (lawn, rolled lawn, hedge, shrub and flower beds; plants go on top later).
- Markings = separate closed mesh, top +8 mm, bottom −10 mm, own white material.
- **Curbs: not modelled** (user decision 2026-11-26; GND-07 practice waived for this job).
- Ultra-thin slivers: the user fixes them by hand (v002: 187 tris < 1 cm in GPZU).
- Agent recommendations accepted: rubber zones = library 27 recoloured to the RAL layer colours; shade-canopy
  spots = compacted soil.

## Ground NPM v003 (2026-11-26)

- Sources: main DWG `ed87f7f9…` -> `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/intake/school.dxf`; rubber DWG `_ резинаV1_1.dwg`
  `bbf22dce…` -> `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/inspect/rubber-v1/rubber.dxf`. Same MSK-77 frame, metres.
- Specs: `specs/ground_site_v003.json`, `specs/ground_site_uncut_v003.json` (v002 adapters
  `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/inspect/v002/`, re-ID only: ID03 -> ID18 CompactedSoil); markings
  used the archived `markings_uv.py` on the v002 marking mesh.
- Outputs `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/ground-npm-v003/`: `gpzu/` (2 940 tris, UDIM 1001–1009 + markings 1010),
  `uncut/` (4 580 tris, 1001–1010 + markings 1011), `markings/`, `review/{gpzu,uncut}/*_review_{quad,idcolor}_v003.max`,
  `geometry-compare-v002.json` (vertices and faces identical to v002 after the re-ID).
- Textures: `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/materials/npm-tiled-v002/` (2K, 37.9 px/m).

### Texture acceptance (2026-11-28)

- **Ground NPM v003 textures accepted as is** by Artem on 2026-11-28 11:06 («Принимаю»; [#2099 decision](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2099#issuecomment-7237675635)). The 2 m repeat on most maps and 3.6 m repeat on paving are acceptable for this job. This is not package acceptance.
- Review sheet: `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/question-ground-v003-textures/moskovsky-ground-v003-textures.png`.
  SHA-256: `45052e5e29bc08e7ac2d8094e0ce84a45163f36901a810c5ec9242d706ecc49c` (verified against the adjacent `SHA256SUMS.txt`).
- Build notes before review: proposed library bindings 19/22/42/23; assumed periods for 22/27/42/23 = 2 m.

## Open gaps

1. No dedicated soil map in the library; the accepted ID18 uses recoloured gravel.
2. MTEXT game glyphs (74) not built; marking widths without DWG width = 0.05 m assumed.
3. Absolute Baltic mark of ±0.000 not in the DWG; paving A00F6C read even-odd (D343 scope).
4. MAF v002 and Flora v002 are represented in the diagnostic package below; this does not accept the library drafts or pass the package.

## Site NPM package v001 (stage 10, 2026-11-26): diagnostic, not passed

- Assembly used archived `assemble_site_npm.py` (historical config snapshot, not a replay command: `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/assemble-config.json`):
  Ground v003 GPZU + markings, MAF v002, Flora v002 -> `package/0000_MoskovskySosh1200_Ground.fbx` (r3; r1/r2 superseded,
  `superseded_r*/WHY.txt`). MSK-77 XY, shared pivot (-9681, -7016, 0), Z 0 = ±0.000 (absolute mark open).
- ZIP `0000_MoskovskySosh1200.zip` (`agr package-npm --allow-incomplete`: no OKS -> status incomplete).
  103 707 tris (Ground 11 736 / GroundEl 47 344 + Glass 12 / Flora 44 615).
- Fails: V001 (no OKS), V003 skirt 0.018 m (markings in SM_Ground), V004 topology / MAF smoothing / 220 flipped,
  xview (GroundEl merged instances), 7 Ground PNG > 3 MiB. Open: address token, code 0000, ±0.000 mark. Passport + sources.json written.

## Revision 2026-12-22 (new SPOZU DWG, lighting DWG)

NPM site v007 built (plants clipped, covers re-textured after the first review), building FBX unchanged, SINTEZ 1.6.1: 0 failed automatic rules. Report: [revision-2026-12-22](revision-2026-12-22/report.md).
**v007 accepted by Artem 2026-12-22 («Принимаю»)**: landscaping only, ZIP `02c14693…af8519`. Case: [v007](../../docs/cases/moskovsky-site-revision-v007.md).
Next gate: the 28 manual SINTEZ items, the UKEP signature and customer approval. Not a delivery (`passed=false`).
