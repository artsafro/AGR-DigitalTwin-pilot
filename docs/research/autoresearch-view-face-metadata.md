# Autoresearch #177 — view -> face from authoring metadata in the PDF (OBSERVE)

## Кратко (для Артёма)

Раунд #177 проверяет идею из карточки, которую за 38 раундов (#139–#176) никто не замерял: «имена видов
Revit». Можно ли узнать, какой фасад показан на виде (включая безымянные фрагменты), не по картинке, а по
служебным данным PDF — закладкам «Листы и виды», слоям (OCG), ссылкам, аннотациям, тегам? Живой Revit
(маршрут чтения видовых экранов листа) сейчас недоступен: `revit_exec.py --ping` → unreachable, это
**не замерено**. Результат и вывод — в разделе «Result» ниже.

## Contract (frozen before any measurement)

- **Hypothesis H177.** PDF-embedded authoring metadata attributed to a view (bookmark destination point inside the
  view box, link rectangle intersecting the box, annotation inside the box, or a page-level record on a page with
  exactly one scored view) carries a face-identifying token for **≥ 2 of the 5 untitled fragment views** with
  **0 wrong** on all scored views. Otherwise refuted. Expected direction (pre-registered): refuted — ELV is
  «Microsoft: Print To PDF», Skolkovo is PowerPoint.
- **Metric (one number).** Metadata-resolved view -> face correct / wrong / abstain over the scored views, and the
  same restricted to the 5 untitled fragments (ELV p20/p23/p24, Silikatny p16/p17). Channel coverage (views with any
  attributed view-name record) is reported separately; a channel that is absent is **not measured** for accuracy.
- **Fixture (frozen).** `autoresearch-view-face-metadata/fixture.json`: the four pinned PDFs already used by
  #145/#151/#161/#173 (SHA-256 preflight, refuse on drift) and their 25 known views copied from those fixtures
  (ELV 10, Olimpijsky FOK 4, Silikatny 7 of which 2 have `gt_az: null` and are reported `not_scored`, Skolkovo 4).
  Sokolniki is not opened (#2001 OPEN).
- **Token rule (frozen).** A record is a *view-name record* if its text matches
  `фасад|фрагмент|развертк|развёртк|elevation|вид`. Face token = axis pair `X-Y` (1–3 alnum chars, optional `'`,
  dash `-–—`) after Cyrillic/Latin homoglyph folding, or a cardinal word (`север|юг|запад|восток|north|south|east|west`).
  Axis pair equal (ordered) to the axis pair in the view key -> **correct**; reversed or different axis pair ->
  **wrong**; key without axis pair (Olimpijsky levels, Silikatny fragments) -> `unverifiable` = abstain; cardinal
  only -> abstain (no frozen az convention). No token -> abstain. Visible-title duplicates are flagged
  `title_duplicate` (they add nothing for untitled views) but scored as above.
- **Injected checks (in-memory copy of the ELV PDF, never written over the source).** (1) positive trigger witness:
  bookmark `Фасад в осях D-G` with destination at the centre of `p23 frag D-G` -> must score correct; (2) swapped
  control: bookmark `Фасад в осях 9-8` at the centre of `p24 frag 8-9` -> must score wrong (metadata is not
  self-verifying); (3) unattributed control: bookmark `Фасад в осях 1-12` at a point on p23 outside every view box ->
  must attach to no view. Clean rows must be unchanged by the injection except the two target views.
- **Stability.** Three fresh runs; outputs (`rows.json`, `summary.json`) must be byte-identical; median wall time and
  spread reported. Budget: 3 clean runs + 1 injected run per series, ≤ 15 min total; no candidate search.
- **Forbidden.** Editing the PDFs or any delivered package, retuning the token rule after seeing rows, touching
  other cards' files (#2073–#2075), opening Sokolniki outputs, Revit writes.
- **Not measured (recorded, not scored).** Live Revit sheet/viewport readback (Revit unreachable); ArchiCAD/Revit
  source view definitions; DWG sheets.

Replay (pilot host, inputs on the owner's PC):
`uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-metadata/run.py C:/x/ar177/<fresh>`

## Result — H177 REFUTED (OBSERVE, no code change kept)

**По-русски.** Служебные данные PDF не говорят, какой фасад на виде. На 23 видах с известным ответом:
0 верно / 0 ошибок / 23 воздержания; на 5 безымянных фрагментах 0/0/5. Хоть какие-то записи привязались к 7 видам
(слои OCG и аннотации — это слои AutoCAD вроде `A-WALL-…`, не имена видов), имя вида — только у одного:
Силикатный p17 «Несохраненные чертеж1-Фрагмент2». Это имя листа/вкладки из несохранённого DWG, а не вид Revit или
ArchiCAD, и сторону света оно не содержит; закладка «Фрагмент 1» вообще ведёт на стр. 1 вместо 16. ЭЛВ («Microsoft:
Print To PDF») и Сколково (PowerPoint) — без закладок и слоёв. Проверка с подставленными закладками работает:
правильная даёт «верно», перевёрнутая (9-8 вместо 8-9) — «ошибка». Значит, имя из метаданных само себя не
проверяет, его нужно подтверждать другим признаком. **Рекомендация для шага «view<->face map sheet»:** метаданные PDF
как источник ответа не использовать. Идея «имена видов Revit» имеет смысл только как живое чтение листов и видовых
экранов из исходного RVT (направление вида + рамка подрезки). Этот путь не замерен: Revit не отвечает, а среди
проверенных папок RVT лежит у Сколково (`СК_ИЦ_ЦОД02_П_АР_Ф.rvt`), КПП1 (`26_КПП1_АР_МЭП_RVT22.rvt`) и Силикатного (но альбом
Силикатного собран в AutoCAD, не в Revit).

- Measured head: `c8b16664` (contract, fixture, runner frozen before the first run). Three fresh runs, `finished`, exit 0;
  `rows.json` SHA-256 `0195eff069242c80d34a5af712faed13d187bc5f1dcfc0b170e2f05ee00ad449` and `summary.json`
  `fce1e7b231da0de21df593a3b50ac896eb93176e02f320ee675af4972ce79cc0` byte-identical in all three; runner wall
  3.488 / 3.368 / 3.402 s (median 3.402 s, spread 0.120 s).
- **Clean (scored 23):** correct 0 / wrong 0 / abstain 23 (`no_view_name_record` 22, `name_without_face_token` 1).
  Untitled fragments 0/0/5. Coverage: any attributed record 7/23 (OLY 4 = page-level OCG layers, SLK 3 = annotations,
  OCG, one bookmark); view-name record 1/23. `not_scored`: SLK p15 K-A and A-G (`gt_az: null`).
- **Channels per PDF:** ELV Microsoft Print To PDF, toc 0, ocg 0, untagged; OLY PDF24, toc 24 (sheet numbers only),
  1877 OCG (AIA layer names), tagged; SLK PDFTron, toc 40 (`Несохраненные чертеж<N>-<layout>`, all dest points (0,0),
  `Фрагмент 1` -> page 1), 2163 OCG, untagged; SKO PowerPoint, toc 0, ocg 0, tagged.
- **Injected (exercised, ELV copy in memory):** witness `Фасад в осях D-G` on p23 fragment -> correct; swapped
  `Фасад в осях 9-8` on p24 fragment -> wrong; unattributed `1-12` at (20, 20) on p23 -> attached to no view.
  Changed rows exactly the two targets (23 others unchanged). Check passed in all three runs.
- **Not measured:** live Revit sheet/viewport readback (`revit_exec.py --ping` -> exit 2 unreachable, 2026-11-28);
  ArchiCAD/Revit source view definitions; DWG sheets; Sokolniki (#2001 OPEN, not opened).
- Evidence: `G:/Мой диск/AGR-evidence/177-view-face-metadata/` (run1–3, 9 files) + `SHA256SUMS.txt`
  (manifest SHA-256 `dac0348bbc4fb4ab492edde5dd6fba177be8b65b9d9ea4528a66d15b40a87c82`). Receipt of run1:
  [receipt.json](autoresearch-view-face-metadata/receipt.json) (runner-written SHA-256 `80828aeb89e17a1bb2beb18400962b2a32e2e64a93251576df4b10e71aacf0ab`; Git LF `40ea13679dfd4860801a25cc6630359535a55dd4b6535aa21b3c28b8a27ffc7a`), summary copy
  [summary.json](autoresearch-view-face-metadata/summary.json). Replay limited to the pilot host (inputs on the
  owner's PC; Olimpijsky copy in the #151 evidence folder).
- Affected tests: `env -u PYTEST_ADDOPTS uv run --offline --locked --extra pdf-review pytest -q -p no:cacheprovider
  --basetemp C:/x/pt_t_e9feb3b3 docs/research/autoresearch-view-face-metadata/test_run.py` — 3 passed.
  Affected tests: `tests/test_architecture_map_1359.py` + this `test_run.py` — 255 passed; `repo_guards.sh` GREEN (572 passed); `search_noise --check-docs` 0 problems.
  Full suite: deferred to merge batch (rule 68).

## Next targets

1. Revit viewport readback (night slot, Revit up): on Skolkovo `СК_ИЦ_ЦОД02_П_АР_Ф.rvt` list sheets -> viewports ->
   view direction + crop box, then score view -> face on the #173 views with titles hidden; first check whether that RVT
   has the album's elevation sheets at all.
2. Freeze plan/section wall and bay truth on a matched project with real partials (#176 next 1), unchanged.
3. Blind STOP 04 transfer on Sokolniki only after #2001 closes.
