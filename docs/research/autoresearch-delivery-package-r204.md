# #204 — V003 Star NPM residual claim diagnosis (OBSERVE)

## Frozen contract

H204: all three residual `claim` sites after #203's diagnostic C1 on the exact Staropetrovskiy November 20 NPM Ground member are indexed multi-fan pinches, not distinct coincident boundary IDs. A site means a distinct contracted claim origin (keep the number of claimed directed edges separately). On each site count incident extended-top face fans joined only through an indexed radial edge after the same C1 contraction; retain the raw ID fan count and contraction membership too. Independently count other contracted boundary IDs at **exact** same XY (and report minimum nonzero XY separation, not a new tolerance). Report origin/target/predecessor IDs, angular choices and face counts. Projected fan overlap vs connectivity are different facts; this is not a survey of outer rims.

Primary delivery metric remains the number of `fail` stages V001–V007 (median of three paired official package runs; `not_run/review` never pass). This round has no export candidate and cannot measure a before/after package metric: diagnose a prerequisite only. Auxiliary H204 metric: median count of sites with multiple indexed fans and no distinct exact-XY boundary ID, out of three (report each run and spread). Confirm iff all three runs reproduce #203's three edges and all three unique origins qualify, refute if a reproducible site does not, inconclusive on failed parity, control, budget or missing inputs. No KEEP without a real package reducing the primary metric by ≥1, unchanged collateral check identities/status, active passing delivery and operator-rejected calibration, ≤0.5% same-camera acceptance-sheet changed pixels and measured maximum vertex movement. No model edit, tolerance/check change, Max, SINTEZ, xView or Sokolniki input; #1507/#2075 and placement decisions stay out. No goal controller for this finite observation-only replay; no production experiment commits or automatic application.

Budget: one hypothesis, zero new fix candidates, three fresh pairs of Star NPM and the retained native #203 controls, constructed local discriminants once per process, ≤180 s total for native replay (abort rather than reduce repeats), then classify each of the three independent native reads. Stop after those reads. No VPM split confirmation this round. Known-bad controls: overlapping triangles with one shared indexed origin and outgoing rays 0°/30°, incoming back rays 60°/90° (one claimed edge, two fans, no duplicate boundary XY); split that origin into distinct same-XY IDs (no claim, one fan per ID, one exact-XY peer per origin). Same-ID disjoint sectors 0°/20° and 90°/110°: two fans, no claim and no exact-XY peer. These are constructed topology controls, not operator-rejected packages. #203 native clean 1.25 m, missing side 0 m, duplicate top refusal, and active step clean C1 refusal→1.25 m must retain prior outcomes (all six historical controls verified by existing run). Untouched delivery packages are `not_exercised` as fix/visual controls.

Replay inputs: existing #202/#203 harness from immutable `dcccd6915c1f8fc77f60a8b268bed42c8f2f3d81`, unchanged validator from main `b3e5d218` (record exact revision at execution), native package `C:/x/staropetrovskiy-maf-claude/final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip` SHA-256 `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f`, extracted Ground member and geometry matched to #203. Replay is limited to readers of the pinned snapshot and a compatible Blender. From repository root, with fresh `tmp/ar204`:

```bash
mkdir -p tmp/ar204/harness
git archive dcccd6915c1f8fc77f60a8b268bed42c8f2f3d81 docs/research/autoresearch-delivery-package-r202 docs/research/autoresearch-delivery-package-r203 | tar -x -C tmp/ar204/harness
uv run --offline --locked python docs/research/autoresearch-delivery-package-r204/diagnose.py tmp/ar204/harness/docs/research tmp/ar204/native tmp/ar204/receipt.json
```

## Round log

**Кратко (RU).** H204 подтверждена: в 3/3 свежих импортах Star NPM все три
остаточных отказа `claim` после C1 приходятся на вершины с двумя раздельными
веерами граней по индексам. Ни у одной вершины нет второго граничного ID с
точно тем же XY. В одном случае есть близкий сосед (1.099 мм); это повод
посмотреть сечение, а не основание вводить допуск или сваривать вершины.
Готовность общего исправления не установлена: V003 по-прежнему падает.

| Readback edge | Incoming predecessors selecting that edge | Faces per indexed fan | IDs in C1 vertex | Nearest distinct nonzero XY (m) |
|---|---|---|---|---:|
| 1059 → 828 | 812, 822 | 2 / 2 | 1059 | 0.053318 |
| 1061 → 255 | 252, 833 | 1 / 2 | 1061 | 0.001099 |
| 1219 → 835 | 829, 6061 | 4 / 1 | 1219 | 1.796208 |

Fresh native result 3/3, 3/3, 3/3; median 3 of 3, spread 0. The two fans at
all three origins already exist before C1 remaps indices. C1 still returns
`fail` on the Ground operand. Each fresh import matched the complete #203
facts SHA-256 and all three contracted directed edge IDs; Blender 5.1.2;
Star readback + #203 diagnostics median 2.584 s, spread 0.520 s; entire
native series (including controls) 11.364 s. Driver revision
`edca57bd773f4048edbb858f7509c9d0ea0c9da8`; first setup attempt failed before
native import with `ModuleNotFoundError: tools`, repaired by resolving the
checkout import root without modifying the harness or input.

| Evidence scope | Result |
|---|---|
| Unchanged delivered Star NPM Ground | Tested: exact source and FBX hashes unchanged; C1 `fail→fail`; fresh native mesh only, not the whole ZIP. No candidate geometry written (zero changed vertices in source; candidate displacement not measured). |
| Constructed local overlap, split-origin and disjoint controls | All expected in 3/3 evaluations: only overlapping same-ID fans double-claim; split origin exercises exactly one XY peer per ID; disjoint same-ID fans are a clean no-claim control. Indexed multi-fan alone is not a sufficient failure predicate. |
| Historical native controls | All six expected outcomes in each of three fresh Blender launches, including the active clean step, missing skirt side and open riser. |
| Whole-package primary count, independent passing/rejected delivery calibration and acceptance-sheet pixels | Not measured. Historical Star NPM count remains 3 (`V001`, `V003`, `V004`, #201), not a fresh paired result. Other deliveries, VPM transfer and Sokolniki `not_exercised`. |

**Recommendation (no KEEP; adoption inconclusive).** Add report-only provenance
for `claim` to the proposed shared package-fix preflight (core + `agr`): the
origin, outgoing edge, both predecessor IDs, raw/contracted radial face fans
and exact XY peers. Use it to select native section views for an operator;
never automatically split or weld a vertex, bypass the refusal, or change
1 m. Next: (1) inspect indexed face fan and contour provenance on the three
Star NPM sites against the independent site boundary, especially 1061;
(2) bind an actual passing Ground control and a rejected ZIP plus same-camera
sheets before proposing any repair. #1507/#2075 ownership remains unchanged.

[Receipt](autoresearch-delivery-package-r204/receipt.json) SHA-256
`ef326e8c5128a8cbd6cad27879f438b76768b7589e35877486f7d75e914cc09d`.
Replay is limited by the availability of the pinned Star snapshot. The receipt
stores per-run angles, fan face IDs, exact input hashes and readback hashes.

Affected tests: `uv run --offline --locked python -m pytest -q -o addopts= --basetemp "$TMPDIR/ar204-affected" docs/research/autoresearch-delivery-package-r204/test_diagnose.py tests/qa/test_scene.py tests/test_ground_skirt_contacts_1315.py` — 703 passed (8 warnings in non-finite fixture tests).
Full suite: deferred to merge batch (rule 68).
