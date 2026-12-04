# K3 OpenCode proposal regression (#2280)

`k3_parts.json` is the unmodified `parts_list` object from the recorded
`k3_proposal_37aa68f0.json`, excluding the outer envelope (local source path,
job metadata and the executor's proposed copy-only pilot description).
Original envelope SHA-256:
`2538ac09f31eae416cb02f0f917f3393d5444d98a0a7be7777fa0233b2053b8b`.

The regression supplies `goal: model` from the user task, not from the
executor's copy-only description. `WallsOpenings` and `FramesInBlocks` must
both be reported. No source FBX, DCC runtime or K3 modelling is needed.
