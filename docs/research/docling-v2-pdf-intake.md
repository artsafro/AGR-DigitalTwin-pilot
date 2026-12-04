# Granite Docling V2 for stage-0 PDF intake (#2250)

Status: OBSERVE. No pipeline, source, scene, package or acceptance-gate changes.

## Кратко

- Не подключать Granite Docling V2 500M как обязательный шаг `agr intake pdf`.
- На семи входах Docling вернул 46/96 точных ячеек против 11/96 у PyMuPDF, но ни одной целой строки из 41 против одной у PyMuPDF.
- Среди найденных фрагментов порядок у Docling лучше (74/75 против 83/88), но он нашёл меньше фрагментов (82/105 против 95/105).
- Медиана по полным страницам: 214,57 с на CPU у Docling против 0,625 с у PyMuPDF; на занятой RTX 3060 Ti зафиксировано до 3,08 GiB выделенной CUDA-памяти.
- В проверенных проектных PDF Московского не подтверждены размеры ни для одной из 38 позиций; 35/39 не закрыты, пакет не менялся.

## Corpus and scope

All page numbers below are one-based **physical PDF pages**, not drawing sheet labels.
The original PDFs were read only. The scored set is seven inputs, not seven equally sized full pages.

| Input ID | Source | Physical pages and region | What is scored |
| --- | --- | --- | --- |
| `sok_p01_legend` | `СОКОЛЬНИКИ_УВК1000_АР_R23_вар1.pdf` | p. 1 of 2; normalized bbox `[0.09, 0.565, 0.30, 0.915]` | 12 finish rows, 24 text cells; swatches excluded |
| `mosA_p03_legend` | `ЛСР-МОСК-ШК1200_П_АР_В3_Книжки_Схемы фасадов.pdf` | p. 3 of 3 (printed sheet 04); bbox `[0.52, 0.605, 0.995, 0.785]` | 12 finish rows, 36 text cells in two side-by-side groups, read left group first; **not** a MAF schedule |
| `reg_p28`–`reg_p32` | [Moscow regulation supplied in the repo](../../standards/source/Rasporyajenies19012026trebovaniya%282%29.pdf) | pp. 28–32, whole pages | 17 sampled rows, 36 table cells and 81 requirement-text anchors; not a transcription of every cell |

The Sokolniki album has a repeated finish legend on the neighbouring physical p. 2; it does not have a p. 9. The reference to p. 9 §5.10 is to the NPM texture-map requirements in the regulation, not an album page or a finish schedule. It is not part of the pp. 28–32 score. No Moskovsky project PDF containing the MAF schedule or passports was located in the job sources, local intake or retained job evidence. The roof/facade legend is a **proxy for layout only**, and no MAF extraction accuracy is inferred from it. `ЛСР-МОСК-ШК1200_ФР_03_09_2026.pdf` (job [source index](../../jobs/moskovsky-sosh1200/sources.json), 4 pp.) is a negative control for the MAF search, not a scored table input.

The previous worker manually transcribed the samples from page renders, before running either extractor. Frozen `truth.json`, 2026-12-03 15:27:51 CET: SHA-256 `1e629ca67db996fd767f164e0f487083ead6212387e683e7ebc5b82df44bed9f`. It has 41 scored rows after the two 12-row legends and 17 regulation rows are combined. One spotted transcription discrepancy (`конструкции` vs. printed `констуркции` in the Moskovsky legend) is recorded as an erratum; the headline scores use the frozen bytes, without silently fixing the reference. Evidence contains source hashes, sample crops, raw reader outputs and the score scripts. The truth is agent-made, not an independent production sign-off.

## Comparison protocol

- **Baseline:** PyMuPDF 2.2 document open, `get_text("text", sort=False)` and default `find_tables` on the same pages/crops, without model inference. The text layer plus manual inspection of rendered pages is the current workflow; this measurement is the automated component, not a timed human read or a benchmark of the separate `dt index-pdf` pypdf inventory command.
- **Candidate:** [IBM Granite Docling V2 500M](https://huggingface.co/ibm-granite/granite-docling-v2-500m) (Apache 2.0), snapshot `54ee27705cf09546fe711a6641a30fc65db52bf9`. Local Python 3.12.11, PyTorch 2.14.1+cu126, Transformers 5.25.1, docling-core 2.109.0. Render at 144 dpi full page / 150 dpi ROI, learned coarse/fine routing, greedy generation, max 12,288 new tokens, DocLang deserialization. Full comparison: CPU FP32, four intra-op threads; separate controls: CPU BF16 and CUDA BF16. Weights and caches in `C:/x/docling-v2/`. No 2B run: sampled shared-GPU headroom was insufficient for the previously measured 500M peak.
- **Exact grid:** NFC, case-fold, collapse whitespace; preserve punctuation, numbers and alphabet. Match rows monotonically one-to-one; an exact row has the same cell count and same text in every column; a correct cell must match the corresponding column of the aligned row. The alignment maximizes exact rows then exact cells. Empty output is zero recall, not success. Swatches are not text cells. Layout variants that recover text in merged cells or shift it into other columns can score poorly; these are meaningful downstream schema errors.
- **Reading order:** use the same punctuation/space-tolerant normalized text anchors for both readers. Count forward adjacent pairs *among found anchors* (and report how many anchors were found). Missing anchors cannot contribute; an extractor can be highly ordered on only a small fraction of the page. Legend anchors are concatenated row cells and regulation anchors are manually selected fragments, not a full token-order score. The original loose text/cell score is retained for comparison, not treated as verified cell identity.
- **Timing:** seconds per input, one sample each. Baseline includes open/extract/table detection; model timing includes processor/routing/generation/decode and sync on CUDA, but excludes weight load, rasterization, deserialization and result writes; CPU rasterization is reported separately in its metrics. The full-page median excludes the separately identified ROIs. Older CUDA samples and resumed CPU samples are different strata; do not average them together. PyTorch peak allocated CUDA memory is not whole-process dedicated residency under WDDM.

## Results

| Input | Region | PyMuPDF cells | Docling cells | PyMuPDF rows | Docling rows | PyMuPDF order | Docling order | PyMuPDF s | Docling CPU s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `reg_p28` | page | 1/17 | 16/17 | 0/8 | 0/8 | 7/7 | 9/9 | 2.236 | 224.970 |
| `reg_p29` | page | 2/8 | 2/8 | 1/4 | 0/4 | 14/14 | 12/12 | 0.618 | 214.570 |
| `reg_p30` | page | 1/2 | 2/2 | 0/1 | 0/1 | 17/18 | 15/15 | 0.658 | 199.420 |
| `reg_p31` | page | 2/2 | 2/2 | 0/1 | 0/1 | 17/17 | 16/16 | 0.605 | 227.050 |
| `reg_p32` | page | 5/7 | 6/7 | 0/3 | 0/3 | 15/15 | 14/14 | 0.625 | 203.060 |
| `sok_p01_legend` | crop | 0/24 | 0/24 | 0/12 | 0/12 | 10/11 | 2/2 | 11.463 | 223.290 |
| `mosA_p03_legend` | crop | 0/36 | 18/36 | 0/12 | 0/12 | 3/6 | 6/7 | 36.764 | 198.700 |
| **Total / page median** | — | 11/96 | 46/96 | 1/41 | 0/41 | 83/88 | 74/75 | 0.625 | 214.570 |

Cell recall improves from 11.5% to 47.9%, but exact sampled rows go from 1 to 0. Baseline finds 95/105 order anchors and retains 159/177 loose text checks; Docling finds 82/105 and 151/177. The older permissive substring scorer reads 67/96 cells and 25/41 rows for Docling versus 15/96 and 4/41 for PyMuPDF. That contrast matters: it is evidence for text recovery in and around tables, not for safe column binding. E.g. on regulation p. 29, area/triangle-limit pairs appear in columns 3–4 of a wider grid; a row may read correctly to a human without matching the reference schema.

- On Sokolniki p. 1, the FP32 result repeats rows 1–6, drops 7–12, and misreads `Бетонная` as `Бепонная`, despite ending before the token cap. PyMuPDF has all 12 descriptions but swaps rows 3/4 in native order. Neither reader produces a table for the legend. CPU BF16 changes the output (finds 7–10 but still drops 11–12), so the failure is not resolved by using that precision.
- The Moskovsky p. 3 FP32 legend becomes six-cell horizontal rows, joining two independent three-cell vertical lists. It retains some finishes but does not emit the original row layout. On a separate whole-sheet pass, Sokolniki p. 1 took 355.57 s and generated malformed DocLang; the full sheet did not rescue the finish table.
- The CPU full-page median is about 343× the measured PyMuPDF extraction median. This is a workstation fallback cost, not a throughput estimate for an idle GPU.

| Runtime stratum | Measured inputs | Latency per input (s) | CUDA memory |
| --- | --- | --- | --- |
| PyMuPDF (CPU) | All 7 scored inputs | Per-input above | No CUDA |
| Granite 500M FP32 (CPU) | All 7 scored inputs | Per-input above | No CUDA |
| Granite 500M BF16 (CPU), sensitivity only | Reg p. 29, Sokolniki ROI, Moskovsky ROI | 222.30 / 599.63 / 354.56 | No CUDA |
| Granite 500M BF16 (RTX 3060 Ti 8 GiB, 2026-12-03 shared/contended) | Reg pp. 28, 30 only | 492.22 / ~169.8 (prior operator's p. 30 timing; raw p. 30 output survived, its metrics entry did not) | Observed allocator peak 3.08 GiB on p. 28; weight allocation 1.01 GiB. No clean-GPU baseline. |

The resumed session initially had about 1.3 GiB free with Max/Blender present, and did not sustain safe headroom for a repeat. The CPU p. 28 DocLang is not byte-identical to the CUDA p. 28 output even though both score 16/17 exact cells; do not infer GPU accuracy on either legend from the CPU run. A clean all-input RTX rerun and a real, position-bound MAF schedule remain unmeasured.

## Recommendation

**Do not adopt** 500M as the default stage-0 `agr intake pdf` reader or a source for automatically entering sizes, finishes or regulation values. The model's cell-recall gain does not survive as complete rows, while it omits or duplicates content that was already in the text layer. Keep the text layer and source images as the first evidence. If needed, test the model as an opt-in, region-scoped second opinion on pages that lack useful text, with source-page/bbox retained and human verification of each row, number and unit. Reconsider only after a controlled GPU run on a held-out set of real MAF schedules and finish tables shows reliable row binding, acceptable latency and bounded false positives on pages without schedules. No pipeline implementation is proposed in this PR.

## Moskovsky MAF and fencing search

The source ledger for the 38 `not_run: no source` positions is the `moskovsky-v001-e2e/accepted-decisions-20261203/MAF-SIZES.ru.md` evidence from [#2233](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2233), which points to the [DXF table `9D52D2`](../../jobs/moskovsky-sosh1200/intake/all_tables.json). Positions 02–33 and 35–40 are the search targets; 01 and 34 are controls outside the target set. Article/name matches and dimension strings are only leads. A hit requires a project source page, the identified position/product, labelled axes and units. Do not use facade levels, title-block dimensions, a marketing rendering or the printed quantity of a fence as L/W/H.

| Source checked | Physical page | Observation |
| --- | --- | --- |
| Moskovsky ФР | 1 | Location plan, no dimensioned MAF schedule |
| Moskovsky ФР | 2–4 | Facade renderings; p. 2 labels facade finishes, not MAF dimensions |
| Moskovsky АР В3 | 1–2 (printed 02–03) | Building elevations and finish legends; `594 × 841` is drawing paper format, not a MAF dimension |
| Moskovsky АР В3 | 3 (printed 04) | Roof/axonometric sheet and finish legend; no cited MAF/fence schedule |
| Grand Line supplier leaflet, **not a project specification** | 1 | 3D panel table including Profi: width options 2500/3000/3100 mm, heights up to 2430 mm. Bastion 2D: width 2510 mm, heights 1030/2030/2430 mm. No project position binding. |
| Grand Line supplier leaflet, **not a project specification** | 2 | Industrial fence system examples; no project position binding |
| Project DXF table `9D52D2`, not a PDF | no PDF page | Pos. 35 `H=2.5 m`, quantity `635` running m; pos. 39 `H=4 m`, quantity `391` running m. These are existing height labels and schedule quantities, not a newly recovered approved L/W/H detail. See the existing [fence evidence](../../jobs/moskovsky-sosh1200/maf/fence_kit.md#4-section-step-and-component-sizes--evidence) for the unapproved catalog analogy. |

**Project PDF result: 0/38 confirmed L/W/H sets and 0/2 confirmed position-bound fence details.** All seven physical project PDF pages were checked visually and with PyMuPDF; Docling FP32 attempted the same seven full pages separately from the scored ROIs. Six produced readable Markdown. The AR V3 p. 1 output had mismatched DocLang XML tags, so no structured readback was credited; raw character data were searched as unbound leads only. There were no position/name/article candidates from either reader, and the `594 × 841` format is explicitly rejected as evidence. The missing passport source is a coverage gap, not a measurement of MAF extraction recall. Do not update #2233 or change the package based on this result.

## Replay and evidence

The benchmark is an external research harness, not a new repo tool. Replays must use a fresh output directory. `scripts/paths.py` maps four source labels to the read-only originals; identify relocated copies by `source-search-baseline.json` hashes, never by filename alone. The Windows `G:` path below is the mounted Drive; mounted-file readback does not imply verified remote sync.

From the local research environment (`C:/x/docling-v2`, with the pinned cached snapshot and venv), the comparison and search replay is:

```bash
export HF_HOME=C:/x/docling-v2/hf USE_HUB_KERNELS=NO PYTHONIOENCODING=utf-8
venv/Scripts/python.exe scripts/run_pymupdf.py runs/replay-pymupdf
AGR_DOCLING_CPU_FP32=1 venv/Scripts/python.exe scripts/cpu_replay.py ibm-granite/granite-docling-v2-500m runs/replay-granite sok_p01_legend mosA_p03_legend reg_p28 reg_p29 reg_p30 reg_p31 reg_p32 mos_p01 mos_p02 mos_p03 mos_p04 mosA_p01 mosA_p02 mosA_p03 sok_p01
venv/Scripts/python.exe scripts/score.py runs/replay-pymupdf runs/replay-granite
venv/Scripts/python.exe scripts/compare.py runs/replay-pymupdf runs/replay-granite
venv/Scripts/python.exe scripts/source_search.py runs/replay-granite
```

Evidence: `G:/Мой диск/AGR-evidence/docling-v2/`. Mounted readback verified all 129 members against `SHA256SUMS.txt` (manifest SHA-256 `c70dd75c060685baf62f58936612231358ae51cafe2c3707320a9fd6a6a5fc02`). `comparison.json` and `source-search-final.json` were independently regenerated byte-for-byte before sealing; source hashes for the four inventoried PDFs and #2233 ledger matched before/after. `runs/*/metrics.json` retains per-input timing, parse status and memory measurements where applicable. The frozen truth, alternate errata scores, raw DocLang/Markdown/grid JSON, previews and scripts are outside git. The current author readback test is attached to the review handoff (the sealed initial copy predates the documentation ownership-row registration). Run it from worktree `tmp/` with `PYTHONDONTWRITEBYTECODE=1` so imports leave the seal intact. No customer originals, model weights or caches are committed.
