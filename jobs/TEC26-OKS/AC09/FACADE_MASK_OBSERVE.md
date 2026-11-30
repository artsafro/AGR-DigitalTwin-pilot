# AC09 zero-shot facade masks — OBSERVE only (#2144)

This replay tests the [Grounding DINO + SAM2 orthophoto method](https://isprs-archives.copernicus.org/articles/XLIX-B2-2026/517/2026/) on a different input domain: an annotated architectural slide, not Vienna orthophotos. Published orthophoto precision is not a transferable benchmark score. No training, model edits, 3ds Max, automatic material assignment, or production gate are involved.

## Reproduce locally on CPU

From the repository root in Git Bash. Use an external staging root with a fresh result directory:

```bash
root=C:/x/2144-facade-masks
job=jobs/TEC26-OKS/AC09
uv venv --python 3.12.11 "$root/runtime"
uv pip sync --strict --python "$root/runtime/Scripts/python.exe" "$job/facade_mask_runtime.txt" \
  --index https://download.pytorch.org/whl/cpu
hf="$root/runtime/Scripts/hf.exe"
"$hf" download IDEA-Research/grounding-dino-tiny --revision a2bb814dd30d776dcf7e30523b00659f4f141c71 \
  --include model.safetensors config.json preprocessor_config.json tokenizer_config.json tokenizer.json \
  special_tokens_map.json added_tokens.json vocab.txt --local-dir "$root/models/dino"
"$hf" download facebook/sam2.1-hiera-tiny --revision de431c4043854a71d8101e17995dfe596bf101a5 \
  --include model.safetensors config.json preprocessor_config.json processor_config.json \
  --local-dir "$root/models/sam"
PYTHONUTF8=1 "$root/runtime/Scripts/python.exe" tools/experiments/facade_masks_ac09.py "$root" run-v002 \
  --font C:/Windows/Fonts/arial.ttf
```

Download only public checkpoints. Both weight files and all processor/tokenizer files have pinned sizes and SHA-256 in `facade_mask_models.json`; safetensors only. The model payload totals 846,220,082 bytes including configs and tokenizer; the installed CPU environment occupied about 3.2 GiB on the test host. Configure the runtime before staging customer data if desired. The replay sets Hub/Transformers offline flags and disables Hub telemetry; model loads use local paths and `local_files_only`. Transformers reports a config-type warning because the pinned SAM 2.1 repository supplies the video configuration and the replay instantiates its image predictor.

Stage these byte-identical copies in `$root/inputs/`. Do not point the run at production versions or commit the inputs:

| File | Authority relative to `G:/Мой диск/AGR-evidence/tec26-oks/` |
|---|---|
| `slide53.png` | `presentation-facades/slide53.png`, SHA-256 also in `build-v001/compare.json` |
| `geometry-173.json`, `geometry-369.json` | `AC09/gate1-v002/`: source triangulations from the existing census |
| `max-dump-009.json` | Copy from this job in Git; original polygon keys and source material IDs |

Hash all copies into `inputs/SHA256SUMS.txt` and compare against the authority. The replay checks the pinned input and checkpoint bytes again immediately before publishing. It creates only a **new** `run-vNNN` directory, opens its members exclusively, and writes the complete checksum manifest last. Treat an output with no valid manifest as incomplete. Do not reuse a prior run directory after any failure.

## Measurement and proposal conventions

- The accepted semantic reference is the [slide-53 legend and production override](BUILD_REPORT.md#binding-legend-and-overrides), not historical Gate 1 colors. The accepted reading is not a pixel-label archive: `facade_mask_reference.json` is a new manual rectangular tracing of that reading, bound to the exact slide. Compare both zero-shot masks and the current source-ID render against the same tracing. Metrics are pixel precision/recall/IoU over each full crop (including background); `null` means the denominator is absent, not a pass. Ordinary glazing is evaluated separately from curtain wall; this slide has no positive curtain-wall example.
- DINO runs once per class prompt and uses a strict box score `>0.50`, text threshold `0.25`. A one-view exploration at box threshold `0.25` found duplicate full-elevation/window and door/window hypotheses. The four-view replay fixes `0.50`; south is therefore development evidence, not a holdout. SAM2 uses one mask per detector box, then unions masks within each class. No training, palette correction or manual edits to prediction masks.
- Registration is explicit per named elevation: outward axis, body width, and slide zero datum. Do not interpret apparent pixel size as a design dimension or stretch the source 2.567 m roof to the slide. Native source triangles map to their unique object-local polygons (handle and zero-based polygon index); a CPU z-buffer picks the front face at each pixel centre. Existing interior/occluded polygons still get disposition rows; UCX is outside this reading. The proposal includes the original ID alongside a nullable candidate ID. A candidate requires strictly more than 65% **exclusive** support across all its visible pixels. Glazing is removed from the whole-window envelope before testing frame support; curtain wall is scored but not mapped because there is no authorized source ID. A proposal is not an instruction to change the face, material, geometry, UVs or export profile.
- `prediction-<view>-<class>.png` and `reference-<view>-<class>.png` are independent binary (L, 0/255) native-crop masks; the crop frame is `[left, top, right, bottom)`, origin top left in the pinned 912×827 source image. A later render-vs-slide consumer must match image hash, crop and registration; this is not the judge itself. `metrics.json` keeps the DINO box dispositions, score counts and registration; `faces-<view>.json` keeps all source polygon IDs, proposals and abstention reasons; `faces-combined.json` retains every face once and abstains on contradictory IDs between views. The Russian-caption sheet contains derived masks only, no source slide RGB pixels.
- The south stress samples are a horizontal mirror (unflipped solely for scoring) and an untitled left partial crop (truth clipped to surviving pixels). Neither is projected because its independent orientation/identity is not established. They diagnose sensitivity; they do not cover arbitrary occlusion or perspective.
