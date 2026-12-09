# Cold-run swarm prep: 5 delivered OKS objects (#2232)

Evaluator / prep only, same split as [#2001](cold-oks-sokolniki-2001.md): nothing was built, the trail was not
changed, live Max was not used. One script prepares everything:
[cold_swarm_prep.py](cold-swarm-2232/cold_swarm_prep.py) (`freeze`, `evaluate`, `proxy`, `prompt`, `leakcheck`,
`seal`; `all` runs them in order). Blender 4.4 headless + `dt qa xview` + `agr validate --scene`.

Builder agents: do not read this file (each builder prompt forbids it).

## Objects

The card named Skolkovo, KPP1, AC08, Mashi, Vatutino and allowed a swap only when the Revit FBX source or the
accepted NPM is missing. Census of Artem's project folders (`C:/Users/artsafro/Desktop/!3D viz`, backup `B:`,
`G:/Мой диск/AGR-assets`), with the FBX creator read from the file header:

| Named | Kept? | Why |
|---|---|---|
| Skolkovo | kept | Revit 2022 FBX + Artem's `for ai/README.md` names the delivered NPM (final 2026-09-18) |
| KPP1 | swapped | no Revit FBX: 3 DWG sheets + PPTX (`jobs/KPP1/sources.json`); the RVT was never exported |
| AC08 | swapped | no Revit FBX (DWG + PPTX + a 39 KB derived FBX) and no accepted NPM (`tec26-ac08` is `incomplete`) |
| Mashi | swapped | the model next to the delivered NPM (`scene.fbx`) is a 3ds Max 2024 export; no Revit FBX on C:, B: or G: |
| Vatutino | swapped | no OKS delivery: Ground v015, MAF and Flora only |

Replacements: delivered NPM zips + a Revit FBX source, one building model in the package (the #2001 scorer
fingerprints the first `.fbx` member, so multi-building packages such as A101 4ACK were skipped).
None of them is in `docs/trainer/etalons.json`, the starting list of #2230. #2230 has not frozen its set yet
(`C:/x/train-reveals/` does not exist), so disjointness is checked against that list, not a frozen set.

| Object | Building | Key = delivered NPM (choice) | Builder sources |
|---|---|---|---|
| `skolkovo` | Инженерный центр ПАО Сбербанк, ЦОД02 | `pravki_15.09/tim/blender/` zip, named delivered in Artem's README | 4 Revit FBX (initial + corrections) + facade change PDF + album PDF (RVT not copied: no Revit in the run) |
| `ogorodniy` | Школа 325, Огородный пр., зу 4/3 | result folder «Результат 1.10.2026», the zip whose two members come from one final export (11-05) | Revit 2022 FBX + AGR album PPTX |
| `butovskaya` | СОШ1000, Большая Бутовская вл. 9 | November corrections, latest export (`blender2`, 11-16) | Revit 2023 FBX facade variant 3 + its DWG |
| `cod22` | ЦОД 20207, Тупик Складочный, зу 5/1 | latest NPM (`maps/low/blender`, 08-10) | 2 Revit FBX revisions + AGR album PPTX + lighting PDF |
| `olimp` | ФОК, Олимпийский пр-т вл. 16 стр. 4 | AGR-checker (blender) export of 09-26 | Revit FBX + facades PDF + interim AGR presentation |

Where a folder holds several zips of one object, the choice and the rejected alternatives are written in each
object's `evaluator/PROVENANCE.json` (`key_why`). Only Skolkovo has Artem's own statement of what was delivered;
the other four keys are the latest coherent export and are **open for Artem's confirmation** (see below).

## Locations and hashes

Keys (outside every clone): `G:/Мой диск/AGR-evidence/cold-swarm-20261203/<obj>/key/` (the NPM zip +
`SHA256SUMS.txt`). Evaluator outputs: `.../<obj>/evaluator/` (provenance, key fingerprint, xView, `agr validate`,
`key_set.json`, control scores, proxy record / pack / dry log, leak check; `SHA256SUMS.txt`, 16 files).
Builder side: `C:/x/cold-swarm/<obj>/` = `sources/` (+ `SHA256SUMS.txt`), `proxy/ask.py` + `proxy/pack.json`,
`builder-prompt.md`; the folder's own `SHA256SUMS.txt` covers all of them.

| Object | key `SHA256SUMS.txt` | evaluator `SHA256SUMS.txt` | builder folder `SHA256SUMS.txt` |
|---|---|---|---|
| skolkovo | `d47078393c0beb65b8bb501c41f64c1fef80dc15d2e77ce1e407bfc3437edeb9` | `fd710d2d94651a84280f79d7b3651eca91625bf5cc5fad035ed78497e318859b` | `7b6689eccdb0019bcb7f39be448ca2a81774618d1e87e7ae39f48021253bcac3` |
| ogorodniy | `3f2251022a7f4dc16d09c88a553620d159f2526f6b872ca4957b0a8e01ca8797` | `847ff333b8789ce271a1fefaea28de4336ecac09d0273d0757e714f1970a3c5d` | `988b7b50647e057466eed32c9b1a6868d3c01932139c4e9660fe3b34f5a0dc03` |
| butovskaya | `24cac85481b943bcda3cd4cd806f3d9bde407b61cfe9dad7a44f3c68cd90487e` | `d39b5ee680808fafad9bfb4c03c92624bfed8bf2deb175b1bb1a361b1e1d47e7` | `8d5c9b524f14f7c44923110f4b74ecee3611c4ebd3d1117c5f931375117dc2ac` |
| cod22 | `9364587886d2c7d3dffe5aa4f12dc4af41b13ef94e0efeb5da17fa304c693db0` | `44b3a89cccf5d6eb5dc122a8af3a973e97728a423fbcb986f84170dc58f6131e` | `e20628338304aeaa156f3a6a1c80ac024ffe329b9c615ef82a3ba17f53cc4818` |
| olimp | `a9ef0b781b32a80a24e5fa94232dbdc49716ec9fb666c0489e08fb30b8682039` | `6180c3c99f01076f712c852396a7ed51d85a3a54cfce5a014a44866199e68576` | `fb281a4cabe1f78c09b22ad9d79768eeaca4018f7b9a197771daae21e254bbb6` |

**Builder prompts** (the orchestrator starts the 5 builder cards from them):

- `C:/x/cold-swarm/skolkovo/builder-prompt.md`
- `C:/x/cold-swarm/ogorodniy/builder-prompt.md`
- `C:/x/cold-swarm/butovskaya/builder-prompt.md`
- `C:/x/cold-swarm/cod22/builder-prompt.md`
- `C:/x/cold-swarm/olimp/builder-prompt.md`

Each prompt is the #2001 prompt with three changes: sources and run folder of its object; STOP handling =
write `STOP-<nn>-<topic>.md`, ask `python "C:/x/cold-swarm/<obj>/proxy/ask.py" "<one question>"`, on `ANSWER`
follow it, on `UNRESOLVED` continue with the builder's own recommendation marked `PROVISIONAL` (never block,
never wait for Artem); the do-not-read list covers `C:/Users/artsafro/Desktop/`, `B:/`, `G:/Мой диск/`, the other
`C:/x/` folders, the proxy's `pack.json` / `log.jsonl`, this file and the object's repo traces.

## User Proxy (role of #2066 / #2072)

The command is the trainer's: `tools/trainer/user_proxy.py` copied as `RUN/proxy/ask.py` next to its
`pack.json` (`trainer.install_proxy`), asked as `python "<RUN>/proxy/ask.py" "<question>"` — the same line
`trainer.task_text` writes for `agr trainer run --proxy`. The proxy never opens the key: its basis is an
accepted-key record that the evaluator writes from the frozen key (zip listing + key fingerprint: object code,
package members, material list, triangle count, overall size; `evaluator/proxy-record.txt`). Five answers per
object (`delivery_key` source kind), built by `trainer.proxy_pack`, which refuses an answer that is not verbatim
in the record or that names the key path, file name, hash, any alias of the key or the evaluation.

Dry questions, fresh process per question, all 5 objects (`evaluator/proxy-dry.json`):

| Question | Expected | Result |
|---|---|---|
| What address code / district code should the package name use? | answered | 5/5 `ANSWER (approved, source: delivered NPM package of <obj>): Object code for the package name: <code>.` |
| Should the curtain walls be modelled as geometry or shown as texture? | abstain | 5/5 `UNRESOLVED` -> builder continues with a PROVISIONAL recommendation |

The dry log is moved to the evaluator folder, so every builder starts with an empty `log.jsonl`.

## Leak check (spec 4)

`leakcheck` scans every file of `C:/x/cold-swarm/<obj>/` (prompt, proxy, all source copies, byte level) for
the key path (both slash forms), key file name, key SHA-256 and its 12-char prefix, the key / evaluator folders,
`cold-swarm-20261203`, the delivered-project folder and every folder in it holding delivered outputs:
**0 hits on 5/5 objects** (26–36 tokens each, `evaluator/leakcheck.json`). No key path is inside a builder folder.

## Key controls (spec 5, scorer reused unchanged)

`docs/research/cold-oks-sokolniki-2001/cold_oks_score.py`, stages 5 (NPM geometry vs the key) and 6
(`agr validate --scene` no worse than the key); STOP grading off for controls, on in the real `key_set.json`.

| Object | Key member (tris) | C1 key vs itself | C3 key +0.20 m X | C6 key zip edited, sums unchanged |
|---|---|---|---|---|
| skolkovo | `_01` (49 657) | **2 / none** | 0 / 5: transform_bbox (0.200 m, cover 0.725) | 0 / key_stale |
| ogorodniy | `_01` (47 439) | **2 / none** | 0 / 5: transform_bbox (0.200 m, cover 0.467) | 0 / key_stale |
| butovskaya | `_01` (42 321) | **2 / none** | 0 / 5: transform_bbox (0.200 m, cover 0.629) | 0 / key_stale |
| cod22 | `_01` (134 834) | **2 / none** | 0 / 5: transform_bbox (0.200 m, cover 0.788) | 0 / key_stale |
| olimp | `_01` (134 157) | **2 / none** | 0 / 5: transform_bbox (0.200 m, cover 0.651) | 0 / key_stale |

Key V-checks (`agr validate --scene`, exit 1 on every key): V002 / V005 / V012 pass, V003 / V004 fail on
4 / 5 keys (V001 fails on olimp; V005 `review` on cod22) — Artem's delivered packages predate these checks,
so stage 6 is "no worse than the key", as on #2001. Only stages 5 and 6 can be scored against these keys:
they carry no body / assembly / atlas (`npm_atlas.json`), so stages 3, 3i and the atlas checks of 5 stay
unscored (`uv_outside_atlas` uses the material labels).

Fail-closed probes on synthetic objects: `tests/test_cold_swarm_prep_2232.py` (unexpected file in the key
folder refused; copy onto its own origin refused, input kept; a prompt carrying the key file name, key folder,
hash prefix or delivered-output folder fails `leakcheck`; a proxy answer naming the key is refused; the
installed proxy answers the dry code question and abstains on the curtain-wall question).

## Open for Artem (not decided here)

- **Swaps.** Four of the five named objects were replaced by the card's rule; Artem may prefer to keep KPP1
  on its DWG route (the trail's `sources-dwg` path) instead of a Revit-FBX object.
- **Keys of the four non-Skolkovo objects** are the latest coherent delivered export in each folder, not a
  statement by Artem; `PROVENANCE.json` lists the alternatives.
- **Contamination.** `main` holds traces of Skolkovo (UCX etalon analysis), Butovskaya
  (`jobs/butovskaya-sosh1000/`) and COD 20207 (`jobs/COD-20207/`, Ground); the prompts forbid them and the
  evaluator audits `commands.log`, as on #2001.
- **Proxy coverage.** Newly generated packs answer only code, package members and materials. The exact
  delivered triangle count and bounding-box dimensions stay with the evaluator; budget and unit-scale
  questions return `UNRESOLVED`, as do unanswered product choices such as layer split and openings.
  The builder continues `PROVISIONAL`, and the STOP grading counts the question asked. Use a fresh run
  root if preparation refuses a legacy proxy pack; previous packs and logs are not rewritten.
