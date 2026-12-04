# #2300 K3 finish trial: 88bb16f behind 1ccfb7f

**Local experiment, not a project decision.** Replay of the 2026-12-04 OpenCode Desktop control,
cross-checked with the K3 notes on [#2288](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2288).
The K3 log records Artem's acceptance of the wall mesh and separate permission to try brick,
not acceptance of the working IDs or confirmation of the field finish. The source mesh label
`Шт_фасад` is not evidence of plaster: RAL 020 30 20 also occurs for the 280×85 mm facing tile.
The applicable project finish of the recessed field remains **unknown**.

## Inputs and binding

The Desktop control's job artifacts were read only and replayed on copies. Neither the desktop
source directory nor working Max was opened. The copied assembly SHA-256 equals the scene
registered for the original brick request. The projection report and source triangles match the
hashes bound to the decor decision and report. Every measured section of the detached strip
`1ccfb7f` names `88bb16f` as its exterior support. The source triangles give one rectangle on the
outward plane (normal `[0,-1,0]`, depth `-20.664999 m`, horizontal and vertical bounds
`[8.540436,9.635975,11.100000,14.25] m`). The rectangle independently overlaps exactly the three
native `SM_Body_Main` faces previously witnessed: **179, 485, 794** (zero-based). The shader is
masked to the actual rectangle even where those polygons extend outside it.

Trial tile face: **280×85 mm**; trial joint: **10 mm**; alternating phase: **half the horizontal
pitch**, giving **290×95 mm** pitch. Colour: recorded digital sRGB **(105, 63, 67)** at pixel
`[622,169]` of `ТЗ_Архитекторы/file.ObyMIe.png` from the prior control; recorded swatch SHA-256
`01a50b195dff0941a0b7749fbe85136b8d00985ae2c6fcb40c4e8a9a9dadec04`. This is not calibrated RAL or
fresh swatch access.

## Execution and evidence

Windows evidence fallback: `C:/x/2300-k3/evidence/`, with `SHA256SUMS.txt` and a labelled, fixed-view
comparison in `v002/comparison.png`. Re-run with a **new** output directory, using the request from
`inputs/request.json`:

```bash
uv run agr finish-trial C:/x/2300-k3/evidence/inputs/request.json --experiment --out C:/x/2300-k3/evidence/v003
```

Actual output `v002/trial.blend` was reopened in Blender 5.1.2. The independent readback also
reopened the accepted wall and pre-trial assembly: their body coordinates, topology, transforms,
UV layers and unit scale agree with the trial. Native shader constants confirm tile width/height,
joint and pitch in metres at 1 m/scene unit. **Three of 1071** body face slots changed, **1068**
others and **36** other mesh objects retained their assignments; the sampled strip remains
untiled. The before and after images are 720×720 from the same 3.78 m orthographic frame, with
124692 differing decoded RGB pixels (illustrative only, not the material-scope test).

| File | SHA-256 |
| --- | --- |
| `inputs/accepted-body.blend` | `a1e03877d504256d1a3cf3896919da58ac616d10df70757fbc0a7de7daf37b24` |
| `inputs/assembly.blend` | `22a94e1c49dd286dbed7f0b53748e28ab6087b9350125d035508ce6401d1f5b5` |
| `v002/trial.blend` | `f1495b782e9cc89a1b5efd7388b5a48b7d2ad41e9ebe6a7bef8f077052cb9bf6` |
| `v002/before.png` | `f826d61662447252f64ee291c183f99373fcae5823706a3a7fd77a265e01b29b` |
| `v002/after.png` | `fef0fb63067fd396bf9818c5619b030c62330dc95e1c48918256e3a19fbfc4a9` |
| `v002/comparison.png` | `bc532fd73d17196f4ab84baeaafa38a7c3616bdd41cdab54e1074a0937c46d54` |
| `v002/receipt.json` | `f71c9bf94cc5fae64493476a9f2a180febf7775cbf878ace1b9ff0bfddf53ee2` |

`v002/replay-inputs.json` compares SHA-256 before/after for all six original job artifacts and their
read-only copies. The runtime also checked request/assembly hashes before and after native execution.
Without `--experiment` and with no accepted-ID receipt, the same K3 request exited 2 before creating
an output folder. Neither run changed the route, recorded a project decision, accepted working IDs,
produced a floor texture map or released UV work. The older UV pilot #1326 was not used or modified.
