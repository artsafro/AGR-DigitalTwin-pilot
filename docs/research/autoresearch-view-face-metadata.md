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

## Result

(filled after measurement)
