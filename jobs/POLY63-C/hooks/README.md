# 63C Stage 2: window matching

To match windows to openings on the 63C body, run the [shared Stage 2 planner](../../../tools/windows/stage2.py)
manually from the repository root:

```sh
uv run python tools/windows/stage2.py 63C BODY_DUMP.npz CROP.npz opening-types.csv floor.json STAGE2.json
```

Pass the body mesh dump (`BODY_DUMP.npz`), Revit crop dump (`CROP.npz`), opening-type registry
(`opening-types.csv`), and floor specification (`floor.json`) in that order. The last argument is a
new output path for the Stage 2 plan (`STAGE2.json`). Use `--help` after `63C` to check the CLI.

This is a manual recipe, not a skeleton hook. It does not supply the input files. The JSON is a plan,
not evidence of a successful import, watertightness, or model acceptance.
