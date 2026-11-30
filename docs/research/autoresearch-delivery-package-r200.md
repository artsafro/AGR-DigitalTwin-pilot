# Round 200 — VPM GeoJSON member recovery (OBSERVE)

## Frozen contract

Readiness 2026-11-30_0046, blocker 3. Extend the archive-composition recovery
protocol from round 196 (`3d4d9d732f9dc068b6250daecce593b8c95bb792`), not the
native V004 splits from 197/199. H200: one missing exact-name GeoJSON on the
real Staropetrovskiy VPM site ZIP increments the count of failing official
V001–V007 stages by one; restoring the exact customer bytes to that ZIP's
verified inventory removes only that increment. Count `fail` only, take
median of three independent clean/omitted/restored official archive CLI
triplets. Require V001 non-fail → fail with named `GeoJSON` → same non-fail,
all other V001 findings unchanged except compressed archive byte count, and
all V002–V007 states and findings identical. `not_run` is not passing.

The November 20 final VPM snapshot is byte-identical to local site5 v007 by
SHA-256; issue #1734 and [D367] establish retained customer GeoJSON scope, not
a ZIP-wide clean verdict or independently signed upload hash. The known-bad
control is seeded (exactly one deleted member), not an operator-rejected ZIP.
Require all remaining member hashes and names identical before restore.
Negative controls: changed survivor and unpinned replacement bytes must
refuse; use tiny ZIP fixtures for those guard controls. Real restore must
insert one member, and no unrelated members may change. November 20 NPM and
Moskovsky NPM are untouched diagnostics / `not_exercised`; both lack OKS,
expected V001 fail. Use three fresh CLI reads for each. November 24 v008 has
no frozen independent acceptance record here; do not mix it with v007.

| Fixture (relative to supplied roots) | SHA-256 |
|---|---|
| Local Star / `final_2026-11-20/VPM/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip` | `32e415f872c58caaa8ab1b941ef96103027222664e27291ac6ab9225ff338bf0` |
| Local Star / `vpm_in/zu7a_2026-11-20/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.geojson` (also exact ZIP member) | `6c7b819d11aa2718b9f88369e09467835113d0241aadea3572ab06b69cdba500` |
| Local Star / `final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip` | `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f` |
| Drive / `1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip` | `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d` |
| Drive / delivery receipt adjacent to the above ZIP (`.zip.delivery.json`) | `70afa8dce133310e9dccc1683f8b0350e8e3b5927d4e7ce430369bb5dfc819d9` |

Attempt 1 exposed the automatically discovered Moskovsky delivery receipt in
the raw V001 finding. It was not pinned at first, so the first series is
preliminary. Before the authoritative replay pin its bytes and require absent
`.build.json`, `package_report.json` and all other `.zip.delivery.json` inputs.
No criterion, archive, stimulus, or runtime budget changed.

Base CLI/standards/lock `b3e5d21840673b0f5926774756e7cd17a3be05c3`. Replay:
`uv run --offline --locked python docs/research/autoresearch-delivery-package-r200/run.py <fresh-output> --star <local-Star-root> --evidence <Drive-AGR-evidence-root>`.
Use actual `agr validate ... --profile ... --json` processes without `--scene`.
Archive body/texture bytes, not deflate bytes, are the parity domain. Output
ZIP copies use ZIP_STORED and evidence keeps reports and complete per-member
hashes; replay limited to readers with access to the pinned ZIPs.

Budget: 1 series × 3 fresh triplets, zero new repair candidates; max 150 s
per pair, 480 s series, 600 s including prerequisites. Measure pair 1 first;
if 3 × first pair cannot fit remaining budget (including completed pair),
stop inconclusive and preserve partial evidence. Stop on pin/stat drift,
missing stage, unexpected collateral, native tool failure, or timeout; a
valid parity/bound counterexample refutes H200. No validator or tolerance
changes, no writes to originals, no generated placement, no Max/SINTEZ/xView,
no Sokolniki (#2001 open), no sidecars fabricated. Zero FBX/material byte
changes imply 0 m vertex displacement; actual acceptance-sheet pixel diff
≤ 0.5%, independent accepted/rejected calibration, V013/V017 placement and
full native V002–V006 are not established by this experiment. Shared fixer
adoption is therefore inconclusive even if H200 confirms. Recommend only
an exact-member preflight/recovery proposal when these bounds hold; never
infer a placement or GeoJSON from the name alone.
