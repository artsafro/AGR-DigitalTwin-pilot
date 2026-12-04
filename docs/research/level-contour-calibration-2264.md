# OKS level contour: calibration checkpoint (#2264)

[D462](../decisions.md) selects 63A/63C/G22 as typical-band controls only, the Sokolniki Revit → D409 body v006 pair for roofs, and K3 DSH v001 plus cold-run #2001 as negatives. The current calibration is **not approved for closure**.

Russian per-level table, per-zone JSON, input readback receipts, reproduction driver and K3 section sheet: `G:/Мой диск/AGR-evidence/2264-level-contour/cal-v002/` (`SHA256SUMS.txt`). The sheet uses one world XY transform for both columns; the final two DSH sections (+61.80 / +62.20 m) are empty. Revit K3 readback excluded four `Ось сетки` meshes. Inputs were hashed before and after readback; Blender 4.4/5.1 headless, no Max.

| Control | Measured scope | Result |
|---|---|---|
| 63A, 63C, G22 k2 accepted stage 2 | Four cuts each inside the accepted typical band | 12/12 pass; roof explicitly out of scope |
| K3 DSH v001 | Ten witness sections | 9/10 fail; upper sections +61.80 and +62.20 m absent |
| Sokolniki builder #2001, `stage-3-v156/body-single-diagnostic.fbx` | Sixteen witness sections and ten roof probes | 13/16 sections fail, including +11.12, +13.22 and +17.42 m; no roof hit at the three corresponding deck witnesses |
| Sokolniki accepted v006 (D409), exact `body_quad.fbx` | Sixteen witness sections and ten roof probes | 6/16 sections fail the provisional check; north deck section +13.22 m IoU 0.860, Hausdorff 14.842 m; six upper deck probes show +22.020 → +22.700 m, while the +22.700 m parapet agrees |

Three distinct calibration attempts are retained: whole-source sections with nominal 0.50 m closure; restricting Revit to the 220 accepted `01_ТЕЛО` objects (no closed main envelope at multiple levels without curtain/other layers); and same-plane faces with enlarged 4/6 m closing (at +13.22 m best Hausdorff still 14.10 m, and worse contours on other levels). The direct vertical probes do not depend on closure. At `(18,50)`, `(20,50)`, `(15,55)`, `(20,60)`, `(25,55)` and `(20.34,53.765)` the +0.680 m difference persists; the parapet probe `(7.525,51.639)` differs by less than 1 mm. The two frozen copies of the accepted FBX both hash to `544fec992ddcdf9500969c90ccaff294710d9dcdb3c4b9f12b4e307d2ef04957`.

The provisional experimental limits (IoU > 0.90, sampled Hausdorff < 2 m, sampled |dz| < 0.20 m, no unmatched measured exterior loops) separate the typical bands and the negatives; they do not establish the required positive roof control. Do not widen a global tolerance or discard the upper-deck finding to force acceptance. Keep the original D409 model as accepted work, independent of the new diagnostic result.
