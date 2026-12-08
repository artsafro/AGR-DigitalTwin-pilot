# Window samples adapter contract (#2288)

`agr-window-samples/1` is the OKS VPM **first-piece review**, after the adapter has
verified Gate 1 and the accepted body version. It does not build or accept a body,
certify a delivery, or publish an owner decision. [D140], [D322], [D471]. Use
agent-owned headless Blender 5.1.2 (`path: deviation`, [D255]); no live Max, Desktop,
AGR Tools installation, exported FBX, atlas, UV/UDIM work or repetition.

## Call and display

```sh
uv run agr window-samples JOB --body ACCEPTED/body.blend --openings OPENINGS.json --out NEW
uv run agr window-samples revise NEW --sample W-e1d68591 --remark "дострой нижнее примыкание у одного окна" --out NEW_REVISION
```

`--body` also accepts the accepted version directory containing `body.blend`.
Set `--catalogue-root` (which takes precedence over `AGR_WINDOW_CATALOGUE_ROOT`)
to a hash-manifested library version. With neither override, the default is
`G:/Мой диск/AGR-evidence/k3-e2e/windows/2288-library-v004`. If the default has
no `catalogue.json` file, the proposal can still be generated using bundled
candidate diagnostics, but no native catalogue asset is claimed. If an explicit
root (flag or environment) has no `catalogue.json` file, a new proposal fails
closed (exit 2, `ERROR: каталог не подключён: <path>/catalogue.json` on stderr),
with no stdout JSON, new version or PNG. It does not fall back to the default.
An invalid inventory is also an error, not an empty catalogue.
`--blender` overrides `TWINQA_BLENDER` / the pinned executable.
The function interface is `tools.windows.samples.create(job, body, openings, out,
source=..., window_types=..., catalogue_root=..., blender=...)` and
`revise(job, sample, remark, out, from_version=..., blender=...)`.

For K3's OpenCode copy use the accepted wall evidence, not a heuristic new aperture
measurement. All inputs are local copies; `window-task.json` from the accepted body
handoff sits beside the observations:

```sh
uv run agr window-samples K3 --body COPY/body.blend --openings COPY/measurements.json \
  --source COPY/scene_layers_revised.blend --window-types COPY/window-types.json \
  --catalogue-root V004 --out K3-SAMPLES-V001
uv run agr window-samples revise K3 --from-version K3-SAMPLES-V001 --sample W-e1d68591 \
  --remark "дострой нижнее примыкание у одного окна" --out K3-SAMPLES-V002
```

OpenCode and DSH invoke the same version of this command. Read one JSON object
from stdout after exit 0: `schema`, `status`, `out`, `image` and `images` (absolute
PNG paths), `sheet_sha256`, `choices`, and `repetition: false`. `image` is the first entry;
display **every** `images` entry directly in chat, not just its path. Before display,
match the PNG bytes to the `artifacts` digests in `out/decision.json`; the
first PNG also has `sheet_sha256`. Receipt and source/placement inputs are distinct
from a decision. In the #2284/#2276 sense of a staged artefact and a hash-bound
reply, this is only a pending proposal (`stage: window-samples`, `decision: null`,
`status: awaiting_decision`, `reply_options: accept/revise/defer`). An adapter must
not turn it into `agr-gate1-confirmation/1` or fabricate an accepted stage reply.
An opened picture, exit 0, nonempty remark, receipt or unchanged scene is not approval.
`agr window-samples repeat JOB` refuses; even with `--decision` the separate production
step is not implemented here. Do not reinterpret repeat refusal as a success.

## Openings and catalogue selection

`agr-window-sample-input/1` is the normalized JSON interface. Use `source_scene`
(a path relative to the report, or an absolute path), `source_sha256`, `body_sha256`,
and `openings` (nonempty list). Each row contains:

- `source_name` (exact native object name, unique), optional `source_glass_name`,
  optional safe `id` for a representative, `width_m`, `height_m`,
  `panes_m` as measured `[left, bottom, right, top]` clear-light rectangles;
- measured `frame_profile_m` (`face_m`, `depth_m`, `impost_m`, optional
  `face_bottom_m`, `face_top_m`); for stepped sashes use `sash_outer_m`,
  `sash_front_m`, `sash_depth_m` aligned one-to-one with the lights and `null`
  entries for fixed lights;
- `origin_xyz` at exterior lower-left of the source frame face, unit and
  right-handed `tangent_xy`, `inward_xy`, `front_setback_m` from the facade;
  `opening_width_m`, world `opening_bottom_m`/`opening_top_m`, `reveal_m` from the
  accepted model report, and optional `opening_offset_m` from the centred mouth.

K3 uses the thin OpenCode join: exact source-window names, snapshot hashes,
accepted body/report/source hashes and measured ring/side/station identifiers.
The #2286 measurement adapter consumes `agr-body-measurement/1` already produced
by the body step: the `--window-types` sidecar is `agr-window-source-observations/1`
with the same `source_scene`, `source_sha256`, `body_sha256`, `openings_sha256`
and `windows` (source rows above). Its opening fields come from the body report,
not the sidecar. Unmatched readings, different source names, or stale hashes
are errors, not partial success. The common step does not measure the wall plan.
Curved/non-rectangular sash geometry and unproved source positions are unsupported.

[D140] grouping: stable input order, first representative, clear-light/subdivision
match within 20 mm including stepped sashes, **separate sizes at 1 mm or more**
in either dimension; profile differences of 2 mm or more also split. No
transitive grouping; ambiguous group membership is refused. The catalogue is
ranked by max size delta plus max field delta in millimetres (a 1000 mm penalty
for incompatible layouts). Eligibility is a separate gate: size, sash/field
layout, F100/F73/F58 family, source profile, ready and confirmed native VPM, then
physical frame and glass geometry. All candidate reasons survive in `decision.json`
and the Blender readback. For each sample, `decision.json` stores the selection
in `samples[].choice`. The CLI's `choices[<sample id>]` exposes `route`, `asset`,
`catalogue_checked` and `label`; `label` is the same selection caption printed
on the PNG sheet.

| Outcome | `route` | `asset` | `catalogue_checked` | CLI `label` / PNG caption |
|---|---|---|---|---|
| A matching library asset passed the gates | `library` | `<asset ID>` | `true` | `<asset ID>` |
| The catalogue was checked but no asset qualified (including a valid inventory with an empty `assets` list) | `windowgen` | `null` | `true` | `сгенерирован · подходящего каталожного типа нет` |
| The default catalogue was unavailable and was not checked | `windowgen` | `null` | `false` | `сгенерирован · каталог не подключён` |

For an older generated sample without `catalogue_checked`, the CLI reports
`null` for that field and uses `сгенерирован · нет сведений о проверке каталога`
as the label. Missing evidence is not a negative match result.

The generator route calls the shared
`windowgen_core.build_type` used by `agr window-generate`, with measured source
profile and per-sash offsets. Physical asset probes check the saved outline,
clear-light edge midpoints, pane count, mid-depth and 15–20 mm per-edge glass cover;
a ready metadata row is not a physical pass. Glass cover is not frame-to-wall cover.
The chart's signed gaps compare the native frame to the accepted reveal report;
below, it includes the actual retained bottom profile when present. The receipt
keeps planned and native measurements separate.

## A lower junction remark

Use the explicit previous version or pass `--from-version`; no search for “latest”.
Inputs and previous artifacts are hash-checked. Only the named sample is eligible
for an edit. A vertical cut in the same coordinates includes every mesh crossing
the local assembly, regardless of its name. A separate, geometrically measured
lower element is shown in both views. A readable integral bottom is cut from the
physical source in the proven frame datum; the measured loop and the minimum
vertical gap over its shared depth with the frame are reported in mm. It does
not infer the width by extruding a centre-line section. Unknown remarks fail;
missing/open/ambiguous source profiles return `revision_status: drawing_required`,
mark the junction on the paired section, request the bottom junction sheet from
АР, and preserve the prior `.blend` bytes. Successful revisions return
`revision_status: awaiting_decision`; both outcomes are review-only and maintain
non-target geometry/transform hashes. The previous combined scene is never overwritten.

## Resume after a HEAD update or a repeated proposal

The published versions and their `decision.json` receipts are the job state; there is no
other store. `uv run agr window-samples state VERSION [--expect-sha256 SHA]` (read-only) verifies
the version and its revision chain (`revision.parent` + `parent_sha256`) and prints the binding:
`job`, `decision_sha256`, `acceptance_sha256` (`window-task.json`), `body_sha256`, the
`pending_revision`, per-sample artifact hashes and every previous version. Changed or missing
body, source, openings, acceptance or sample bytes fail closed (exit 2) with an itemized
`path/expected/actual` list. Repository `library/windows/*.json` pins are resolved in the current
checkout: a moved or updated HEAD is reported as `scenario_drift`, not as a model change.

Restarting `revise` with the same version, sample and remark returns the published pending
revision unchanged (`resumed: true`), even with a different `--out`. A proposal (`create`) whose
`--out` sits beside a pending version of the same job resumes that pending head when its bound
inputs are identical; with other inputs it is refused until the operator passes
`--supersede <pending decision.json SHA-256>`. `revise` from a version that is not the job's
pending head (a stale `--from-version` after a restart) is refused the same way: the error names
the head path and its SHA-256, nothing is written and Blender is not called. Neither path
approves anything or replaces a pending job silently. The version folder (`--out`'s parent) is
the job store: keep every version of one job beside each other.
