# OKS level contour: scoped calibration (#2264)

[D462 and D467](../decisions.md) select 63A/63C/G22 as typical-band controls only, the Sokolniki Revit → D409 body v006 pair for roof heights only, and K3 DSH v001 plus cold-run #2001 as negatives.

Russian per-level table, per-zone JSON, input readback receipts, reproduction drivers and K3 section sheet: `G:/Мой диск/AGR-evidence/2264-level-contour/cal-v003/` (`SHA256SUMS.txt`). The sheet uses one world XY transform for both columns; the final two DSH sections (+61.80 / +62.20 m) are empty. Revit K3 readback excluded four `Ось сетки` meshes. Inputs were hashed before and after readback; Blender 4.4/5.1 headless, no Max. The raw `cal-v002` evidence is unchanged.

| Control | Measured scope | Result |
|---|---|---|
| 63A, 63C, G22 k2 accepted stage 2 | Four cuts each inside the accepted typical band | 12/12 pass; roof explicitly out of scope |
| K3 DSH v001 | Ten witness sections | 9/10 fail; upper sections +61.80 and +62.20 m absent |
| Sokolniki builder #2001, `stage-3-v156/body-single-diagnostic.fbx` | Sixteen witness sections and ten roof probes | 13/16 sections fail, including +11.12, +13.22 and +17.42 m; no roof hit at the three corresponding deck witnesses |
| Sokolniki accepted v006 (D409), exact `body_quad.fbx` | Ten height probes in five roof zones; separate diagnostic contour comparison | Roof heights PASS 10/10 under D467 (max sampled deviation <1 mm at readback precision). Pure Revit comparison remains visible: six upper deck probes show +22.020 → +22.700 m. The contour comparison is not a positive control: 6/16 diagnostic failures, including +13.22 m (IoU 0.860, Hausdorff 14.842 m). |

Three distinct calibration attempts are retained: whole-source sections with nominal 0.50 m closure; restricting Revit to the 220 accepted `01_ТЕЛО` objects (no closed main envelope at multiple levels without curtain/other layers); and same-plane faces with enlarged 4/6 m closing (at +13.22 m best Hausdorff still 14.10 m, and worse contours on other levels). The direct vertical probes do not depend on closure. At `(18,50)`, `(20,50)`, `(15,55)`, `(20,60)`, `(25,55)` and `(20.34,53.765)` the +0.680 m difference persists; the parapet probe `(7.525,51.639)` differs by less than 1 mm. The two frozen copies of the accepted FBX both hash to `544fec992ddcdf9500969c90ccaff294710d9dcdb3c4b9f12b4e307d2ef04957`.

The pilot limits (IoU > 0.90, sampled Hausdorff < 2 m, sampled |dz| < 0.20 m, no unmatched measured exterior loops) separate these controls. The twelve typical cuts have minimum IoU 0.962 and maximum Hausdorff 1.366 m. K3 loses three loops on each of the two missing upper cuts; the Sokolniki builder also misses three lower roof probes. These are calibration limits, not a regulation. The calibration uses a 0.50 m gap approximation; that is not proof of closure.

D467 changes only the v006 upper-roof calibration target: six deck samples and one parapet sample at +22.700 m, with both raw Revit and approved target Z in `sok-key-d467.json`. It does not change the production metric, the negative controls, or the v006 contour verdict. The known +13.22 m mismatch remains unexplained. A positive control with a deck below the parapet awaits another accepted body.

The archived v003 roof values are **point** measurements, not area results. PR #2287 review P1-1
found that a corner penthouse and a partially raised tier could evade that sampling. The updated BODY
check keeps the calibrated limits and compares the model top across exposed flat source footprints;
the two reviewer fixtures fail at +30 m with 4 m and 3 m deviation, respectively. It also checks upper
geometry outside the top plan. D467 remains an exception for its recorded height witnesses, not an
area-wide certification or a change to the Revit comparison.
