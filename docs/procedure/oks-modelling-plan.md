# OKS trail Step 3: modelling plan before geometry (#1896)

For `oks-npm` and `oks-vpm`. This is an offline, read-only preparation step before
`body`, not a second modelling route, a DCC import, or human approval.

```text
uv run python tools/methods/body/modelling_plan.py SPLIT.json ACCEPTED.fbx RECIPE.json NEW_DIR --font CYRILLIC.ttf
```

1. After Step 0, read back the **human-corrected** scene, not the proposal. Export the
   normalized `agr-oks-split/1` inventory below using the exact corrected layer and
   object names and externally documented family labels. The tool verifies the scene
   digest, not FBX internals or the authenticity of the human attestation. The Step 0
   operator owns the readback and the acceptance reference; do not convert a proposal by
   relabelling it. For an intentionally unaccepted proof sheet only, use `--preview`
   with `status: proposed` and `approval_ref: null`.
2. Propose a disposition for **each exact `(layer, family)`** present, even if the
   same family appears on multiple layers or is omitted. Preserve accepted membership:
   if a family needs two dispositions in one layer, get explicit family subdivisions
   in the inventory before planning. Do not guess or move objects at this step.
3. Show the single `modelling_plan.png` and obtain Artem's approval of that picture
   before modelling. `modelling_plan.json` carries the exact input hashes, per-row
   object names (including omissions), reasons, and the PNG SHA-256. Exit 0, a
   `pending_picture_acceptance` status, and preview `draft_unaccepted_split` are all
   **not** modelling approval. Record the approval separately against the exact hashes
   (first case: Sokolniki plan sokolniki-v002 on split v004, accepted [D407]).

## Input contract

- `SPLIT.json`: `schema: agr-oks-split/1`, `status: accepted|proposed`, `object` (display
  name), `scene_sha256` (hex SHA-256 of the exact scene argument), `approval_ref`
  (nonempty reference to Artem's decision in accepted mode), `layers` (ordered exact
  name list; may include empty layers), `objects` (nonempty rows with unique `name`,
  `layer`, and `family`). Populated `00_…` is unresolved and cannot be planned.
- `RECIPE.json`: `schema: agr-oks-modelling-recipe/1`, `split_sha256` (hex SHA-256 of
  the full split JSON bytes), `profile: npm|vpm`, `simplification_cm` (5–10 cm),
  `simplification` (what is simplified and what is protected), `typical_floors`
  (repeated module and unique levels, or a reason not to repeat),
  `expected_triangles`, `planning_ceiling_triangles`, `comparison` (historical
  observations or an explicit unavailable reason), and `rows`. Each row has `layer`,
  `family`, `representation: geometry|inset|texture|not_shown`, `reason`. Use Russian
  display text. The estimate must be positive and strictly below the declared planning
  ceiling (leave headroom), which is bounded by the 150,000 project target [D010].
  This is not the VPM regulatory limit or a measured export count.
- Optionally pass `--evidence MANIFEST.json` to record the comparison evidence's
  digest, and `--split-image SOURCE.png --reference-image REFERENCE.png` to display
  two existing renders. The tool binds bytes, not the truth of narrative claims.

The 5–10 cm field is a **planning proposal**, not blanket permission to move vertices:
protect the silhouette, openings, roof levels and finish boundaries. Use planar walls
and consider merging redundant niches; keep required relief even when simplified
with primitives. Follow the OKS inset/texture split [D336] and request explicit
approval for exceptions. Images do not replace geometry QA or delivery gates.

Use a clean output directory whose parent already exists. A rerun must use a new
name. On errors exit 2; ignore incomplete directories from interrupted writes. No
scene writes, no reclassification, no DCC launch. The final snapshot check detects
input bytes changed across reads, not edits made and restored between reads.

## DSH / OpenCode adapter: check before showing the proposal [D466]

From the repository checkout, run `uv run agr proposal-check REQUEST.json PARTS.json`
before showing the text proposal. When presenting Step 3, run
`uv run agr proposal-check REQUEST.json PARTS.json PLAN_DIR` instead. AGR Tools MCP
or any Python adapter can call `dt_ai.parts.proposal_check.check_proposal(request_path, parts_path, plan_dir=None)`.
Proceed to **present**, not to build, only on exit 0 **and** JSON `status: "pass"`
(in-process: require `status == "pass"`). Treat all other outcomes, missing or
unparseable stdout included, as refusal. Show the `reasons[].message` strings;
`reasons[].code` and optional `part_id` are for routing and diagnostics.

The adapter takes `scenario` (`oks-vpm` or `oks-npm`), `stage` (`body` or `windows`),
and `goal` (`model` or `control_copy`) from the actual user request, not from the
executor's proposed operations. Do not relabel a modelling task as `control_copy`:
that goal requires the user's explicit `request_text` or `approval_ref`. For model
proposals, put the plan text in the same request file. Example:

```json
{
  "scenario": "oks-vpm",
  "stage": "body",
  "goal": "model",
  "body": {
    "operation": "lattice",
    "input": "BodyPlan",
    "measurements": ["Контуры этажей, высоты и габариты проёмов"],
    "acceptance_material": ["Наложение сечений на исходник и обзор собранного этажа"]
  },
  "windows": {
    "type_determination": "Определить тип по форме, габаритам и членению",
    "library_match": "Сверить профиль, размеры и раскладку с библиотекой",
    "generator_when": "Нет совпадения в библиотеке: agr window-generate"
  }
}
```

Use `contour_rebuild` for body parts in `PARTS.json` in the `body` stage (the
[body route](../domain/areas/body.md)). In the `windows` stage an existing body
can remain context. In either stage describe the
[window route](../scenarios/oks-vpm.md#rules-that-bind-this-cell) when windows or
frames are listed. The check requires these declarations; it does not verify the
actual measurements, a library match, the operator's identity or human approval.
The FBX reader's `keep` stays an inventory default, not a modelling decision.

For a picture, the adapter must run `modelling_plan.py` successfully in a new,
adapter-owned directory and put the SHA-256 of the **producer's exact**
`modelling_plan.json` bytes into `step3_plan_sha256` in `REQUEST.json`. Never pin
an untrusted candidate's manifest. Display only `plan.picture` from `PLAN_DIR`,
comparing the bytes actually displayed with `plan.picture_sha256`; never substitute
another image. No `PLAN_DIR` means no checked picture (`plan: null`). Before consuming
a pass, compare `request_sha256` and `parts_sha256` with the exact bytes being used;
these are snapshot identities, not a write permit or a substitute for Gate 1.

**Артёму:** запрос на моделирование проверяется до показа: для тела нужна сборка
из BodyPlan, для окон — тип, сверка с библиотекой и условие запуска генератора.
`keep` стен и целых оконных блоков не заменяет моделирование; контрольная копия —
отдельный явный запрос. Для Step 3 показываем только проверенный лист плана, не
рендер исходника. Результат проверки не означает согласование.
