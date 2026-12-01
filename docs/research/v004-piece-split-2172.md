# #2172 — V004: defects inside one piece fail, crossings between pieces are reported [D443]

**Кратко (RU).** По решению Артёма 2026-12-01 [D443] пересечения МЕЖДУ отдельными кусками одного меша
(отдельно смоделированные элементы Revit) больше не дефект V004: они идут в отчёт с числами. V004 по-прежнему
падает на дефектах ВНУТРИ куска: дубликаты + самопересечения внутри одного куска > 100, изолированные
вершины/рёбра/полигоны, рёбра нулевой длины. На 14 сданных пакетах TEC26 (копии, оригиналы не тронуты)
V004 `topology defects` было fail на 12/14, стало pass на 14/14; число упавших стадий V001–V007 упало на 1
у 12 пакетов (AC08 без изменений, это контроль «не должно меняться»). Внутри кусков остались только 12
дубликатов у Los (лимит 100); самопересечений внутри кусков — 0 на всех 14. Контрольные плохие случаи
(самопересекающийся один кусок, дубликаты в куске, изолированные элементы) по-прежнему fail (тесты).

## Rule

A piece is a connected group of polygons joined through shared 0.002 m vertex clusters (the #197 / #219
split, `src/twinqa/geometry/topology.py`). Pieces that touch within the tolerance are one piece (the
conservative side: their crossings stay counted). `count_defects` adds `pieces`,
`intra_piece_self_intersections`, `inter_piece_self_intersections`, `inter_piece_piece_pairs` and the gate
`duplicates_and_intra_piece_self_intersections`; the raw `duplicates_and_self_intersections` is kept.
`src/twinqa/scene.py::_topology_finding` gates on the split; a readback without a valid split (missing keys,
non-integer, negative, inconsistent sums) falls back to the raw count, so it is never weaker than before.

## 14 TEC26 FINAL packages, before / after (OBSERVE on copies)

Runner `docs/research/v004-piece-split-2172/run.py` (inputs pinned by SHA-256 from #219, fresh copy per run,
inputs re-hashed equal after the run), table by `run.py --table`. Before = `origin/main` `b8fff3e8`, after = branch
`2cef2718`, official `agr validate <copy> --scene --profile {npm|vpm} --json`, 2 runs per side, identical
on 14/14. Receipts: `G:/Мой диск/AGR-evidence/2172-v004-piece-split/` (`SHA256SUMS.txt` SHA-256
`369872fa…6753`, 114 files; `run1/result.json` `7dd2f28f…66be`).

| Package | failed V001–V007 before → after | V004 stage | V004 topology | gated (dup + intra) after | inter-piece pairs after (report) |
|---|---|---|---|---|---|
| AC04 Los NPM | 2 → 1 | fail → review | fail → pass | 12 | 485 |
| AC04 Los VPM | 3 → 2 | fail → review | fail → pass | 12 | 485 |
| AC05 Bmpp NPM | 2 → 1 | fail → review | fail → pass | 0 | 680 |
| AC05 Bmpp VPM | 3 → 2 | fail → review | fail → pass | 0 | 680 |
| AC06 Prg_1 NPM | 2 → 1 | fail → review | fail → pass | 0 | 6 992 |
| AC06 Prg_1 VPM | 3 → 2 | fail → review | fail → pass | 0 | 6 992 |
| AC07 Prg_2 NPM | 2 → 1 | fail → review | fail → pass | 0 | 6 994 |
| AC07 Prg_2 VPM | 3 → 2 | fail → review | fail → pass | 0 | 6 994 |
| AC08 Nku NPM (control: no change) | 1 → 1 | review → review | pass → pass | 0 | 44 |
| AC08 Nku VPM (control: no change) | 2 → 2 | review → review | pass → pass | 0 | 44 |
| AC09 Sakv NPM | 2 → 1 | fail → review | fail → pass | 0 | 124 |
| AC09 Sakv VPM | 2 → 1 | fail → review | fail → pass | 0 | 124 |
| Truba NPM | 3 → 2 | fail → review | fail → pass | 0 | 13 129 |
| Truba VPM | 3 → 2 | fail → review | fail → pass | 0 | 13 129 |

Inter-piece counts equal the #219 Blender split on all six Main meshes (485 / 680 / 6 992 / 6 994 / 124 /
13 129): parity with the independent research method. Remaining intra-piece defects: only the 12 duplicates
on `SM_Los_1(_001)_Main` (≤ 100, pass); 0 intra-piece self-intersections on every mesh. V004 stage stays
`review` from its other findings (unchanged). Failing findings left after the change are outside V004:
V001 FBX count / Ground FBX / GeoJSON (#200, D235), V003 triangulated (#217), AC06 VPM V001 FBX set / main FBX
and V007 texture address (the #219 name-binding side finding).

Gaps: the TEC26 packages contain no real intra-piece crossing, so the real-data "must still fail" control is
synthetic (tests `tests/qa/test_topology_pieces_2172.py`); Sokolniki held out by the card.
