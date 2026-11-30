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
