# Round 202 — V003 Ground skirt refusal localization (OBSERVE)

## Frozen contract

Readiness `2026-11-30_0046`, blocker 3; continue round 201 next (1) using the
same native Blender runner and existing production V003 finding. No Sokolniki
contents, no Max/SINTEZ, no accepted output writes, no threshold or policy changes.
No production repair candidate. One round, three fresh native processes per input
(100% confirmation, 0 new repair candidates); stop at 8 minutes for the series or
any operand/identity failure. Never reduce the repeat count to get a verdict.

Primary number remains the count of `fail` stages V001–V007 per package, median
of 3; use the **historical** three-run baseline from #197/#201 and mark the fresh
full-package count not measured (a targeted diagnosis, not a package rerun).
Decision witness: all 3 selected failing Ground members reproduce their exact
V003 finding and identify its abort predicate in all 3 fresh runs, with active
controls below. H202: the failures are not missing/malformed face arrays; they
reach boundary construction or later geometry predicates. Confirm only with
3/3 per member and calibrated witnesses, refute if a member consistently aborts
in array validation, otherwise inconclusive. Attribution to raw mesh vs Blender
requires exact raw/native ordered polygon parity and independent tangential edge
incidence accounting; otherwise do not attribute that member. A ring refusal is
not a depth measurement, does not prove a missing skirt, and does not by itself
authorize repairing the mesh. No KEEP without improvement in the fresh package
metric, green active real controls, <= 0.5% same-camera acceptance sheet pixel
diff and reported max movement. No measured pixel delta for a read-only probe.

Frozen input scope (independent of observed outcomes):

- #197 KPP1 NPM `1609-kpp1-package-v004/draft-b25-r1/npm/0000_Kpp_1.zip`, digest
  `0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe`; member
  `0000_Kpp_1_Ground.fbx`. Accepted exception D313, not a passing control.
- #201 Star NPM `final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip`,
  digest `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f`;
  member `0205_ProezdStaropetrovskyi_ZU_7_A_Ground.fbx`.
- #201 Star VPM `final_2026-11-20/VPM/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip`,
  digest `32e415f872c58caaa8ab1b941ef96103027222664e27291ac6ab9225ff338bf0`;
  member `SM_ProezdStaropetrovskyi_ZU_7_A_Ground.fbx`.
- Vatutino v015 Ground-only #1261 native etalon, digest
  `39a45ab7004be8a1cf47a0c85b2d22f83d0e7b9a639c1c324344f5b914d3b188`;
  expected historical V003 alarm, not a claimed clean control. KPP1 VPM from
  #197 is the native passing finding control if the historical report actually
  contains a pass; otherwise report the missing native control separately.
- In each fresh control process: build a 4x4 m two-triangle top with four
  1.25 m vertical skirt sides; must pass at 1.25 m. Remove one complete side
  (2 triangles): must fail at 0 m, no vertex move. Duplicate first top triangle
  (1 triangle added): must fail through the ring-building predicate, not through
  data validation. These are constructed Blender meshes, not operator rejects.

Trace official `_ground_skirt_finding` without modifying it; use the production
import flags and the same vertex, polygon and slot data fields. Capture the
return-site line of `_skirt_perimeter_drop` and `_boundary_rings`, plus a
second count of incoming/outgoing degree mismatches on the exact directed edge
list. On raw/native polygon parity compare edge incidence at those same indices;
raw face indices alone do not certify projected normals or the world transform.
Preserve all three outputs and paired wall-time spread. Verify source SHA-256
before and after. Replay from the frozen driver revision:

```bash
uv run --offline --locked python docs/research/autoresearch-delivery-package-r202/run.py tmp/ar202-new
```

Default operands: the documented Drive KPP1 paths and Vatutino etalon, plus
`C:/x/staropetrovskiy-maf-claude` for Star. Replay limited to those with access to
those snapshots. No ZIP-adjacent inputs are consumed by this finding-only route.

### Instrumentation repair before the replacement series

The original `54e890ef` tracer used `frame.f_code` as a hash-set key on every
Python call. Its first Star VPM native extraction completed (791,863 faces),
but instrumentation still had not emitted its finding after >4 min, so that
run cannot meet the frozen repeat budget. A one-off profile on those same facts
reached the return site in 13.754 s including JSON read. Preserve the original
partial results and rerun the identical case matrix with an identity-based,
return-only profile hook; no change to the validator, fixture, oracle or
threshold. Replacement budget is at most 8 min, same three fresh repeats, and
at most the remaining card time. No reduced series counts towards H202.

Correction to the historical baseline scope: #197 has **one** official KPP1
NPM run; its three repeats were topology splits, not full package checks. KPP1
VPM #197 contains no Ground skirt finding and is not a passing control. No real
passing accepted package has yet been bound. #201 has three full runs per Star
profile.

## Round log and recommendation

The top-boundary walk hits the same `scene.py:1210` refusal (an outgoing XY ray
runs back along the incoming ray) before `scene.py:1418` can classify closed
interior wall chains or the validator can measure depth. The three exported
FBX polygon arrays exactly match native ordered polygons, and edge incidence
agrees on the selected native top faces. No malformed lists or index errors
were needed to explain these findings. This does not independently prove the
whole partition into surface and wall faces, or establish construction intent.

| Export | Boundary edges | Imbalanced vertices | First trigger's XY overlap | Z separation at overlap end | Common incident face |
|---|---:|---:|---:|---:|---:|
| KPP1 NPM | 4,537 | 0 | 0.251206 m | 4.000000 m | 13123 |
| Star NPM | 2,281 | 0 | 2.004808 m | 0.028152 m | 511 |
| Star VPM | 327,518 | 0 | 0.153805 m | 0.022511 m | 21533 |

At each first witness the XY angle is exactly zero in the measured native
coordinates; the two edges share a third triangle, whose other side joins
vertices at different elevations with the same XY. This shows a vertical
connection *at the witness*, not a complete closed chain, a compliant skirt,
or a basis for automatically flattening/merging those edges. Vatutino is a
contrast: traversal succeeds and the checker returns numeric minimum `0 m`.
The constructed clean / missing-side / duplicated-top controls exercise the
three distinct outcomes: `pass 1.25 m` / `fail 0 m` / ring refusal (`fail`, no
depth, 2 imbalanced vertices). Injection changes −2 / +1 triangles and 0
vertices; delivery packages and the validator are unchanged.

Recommendation: add a report-only `agr` package diagnostic that exposes the
reason and face/edge IDs before any package fixer is considered. On a follow-up
with independent SPOZU boundaries and matched native sections, prove whether
these are closed interior step chains or actual outer rims. Only then evaluate
a profile-preserving treatment on copies with all official stages, a real
passing control and operator-rejected control, and the same-camera sheet gate.
Keep `fail` for all currently failing packages, including D313's accepted
exception; no relief from the 1 m check or wider tolerances.

Historical full-package counts (not fresh here): KPP1 NPM `2` (one read,
#197 `d38072b81dfe15856b571ea3866ea8a5947f4a95`, `receipt_r197.json`);
Star NPM `[3,3,3]` median `3`; Star VPM `[2,2,2]` median `2` (#201
`df747b46d06f5d3a8985b6b40b248adc932a040a`, `receipt.json`). The historical
`ground skirt depth` text matches the three targeted member findings.
All other stages, whole-package after-count, acceptance pixels, and active
real passing/rejected calibration are not measured here. No candidate was
applied; accepted files retained identical SHA-256, hence no displacement on
those files. This is not a visual parity measurement.

Supplemental witness replay and receipt generation (once the fresh series
has emitted `finished.json`):

```bash
uv run --offline --locked python docs/research/autoresearch-delivery-package-r202/witness.py tmp/ar202-new
uv run --offline --locked python docs/research/autoresearch-delivery-package-r202/receipt.py tmp/ar202-new-receipt.json tmp/ar202-new
```

The initial full series and a limited NPM completion probe were stopped when
the faster instrumentation had demonstrated the same return site from the
first Star VPM facts. Their completed rows remain separately identified in
the receipt; they are not pooled into confirmation. A supplemental witness
probe initially hit `TypeError: '<=' not supported between instances of
'set' and 'list'` on the Python 3.14 locals proxy; fixed with `issubset` and
verified on fresh facts plus a two-elevation regression.

**H202 confirmed; package-fix adoption inconclusive (no KEEP).** All three
selected members returned the same finding, branch, native geometry digest
and raw polygon parity in 3/3 fresh processes; both injections and the clean
control agreed in 3/3. The revised series completed in 131.428 s (Blender 5.1.2,
measurement revision `64270249a49c30a18b5692724d946857bf33cc41`). Per-input
wall medians / max-minus-min spreads (seconds): controls 1.031 / 0.064,
KPP1 NPM 2.151 / 0.149, Star NPM 2.198 / 0.217, Star VPM 30.583 / 3.225,
Vatutino 5.620 / 0.423. First-ray measurements reproduced in all three
native readbacks of every failing export. Full compact receipt:
[`receipt.json`](autoresearch-delivery-package-r202/receipt.json), SHA-256
`ec7135b1952c97e169472513f458507edfd47c405e4556040ebe6e7c290f9e11`.

Affected tests: `uv run --offline --locked python -m pytest -q -o addopts= --basetemp C:/x/ar202-profile-affected docs/research/autoresearch-delivery-package-r202/test_r202.py tests/qa/test_decision_checks.py tests/qa/test_archive_diff.py` — 325 passed.
Pilot guards: `bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` — duplicate guard green; 582 passed (one warning).
Full suite: deferred to merge batch (rule 68).
