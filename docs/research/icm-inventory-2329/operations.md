# Operations and implementation ownership

Base: `412ae6b58e9096296af21f569ac9acaa8226a96a`. `opencode:` paths are relative to `.opencode-3d`; `dsh:` to `.dsh-3D`; `kanban:` to `hermes_kanban`. External source fingerprints are in [external-sources.csv](operations.md#external-sources). This is an ownership/delegation map, not a run or a permission grant.

| Operation | Owner / layer | Overlap or duplicate | What OpenCode uses or exposes |
|---|---|---|---|
| Select profile/cell; retrieve a rule | Repo: `docs/scenarios/scenarios.json`, `tools/hooks/scenario_router.py`, `tools/hooks/prompt_hooks.py`, `docs/agents/SKELETONS.md` | Registry card and skeleton trail are complementary for Ground; existing OpenCode hookless lookup is another reader, not another rule owner. DSH preset/skill is a second entry surface. | `agrpilot_registry`, `agrpilot_reference` read the live mirror (`agr_workflow.py:410–448`). |
| Read sources, index an FBX, measure selected geometry | Repo: `dt inspect`, `tools/blender/fbx_structure.py`, `tools/blender/fbx_selected_geometry.py`; wrapper: source selection, index cache, result composition | Adapter forwards to repo readers for the new structural path, but keeps `facts_for`/fallback and partial policy. AGR Tools `agr_fbx_readback` is a separate Blender readback API; not an identity/name census substitute. DSH `agr-preset/inspect-fbx.py` is another wrapper, not proven equivalent. | `agrpilot_inspect_fbx`, `agrpilot_measure_fbx_selected`, `agrpilot_elevation_bands`, `agrpilot_k3_source_documents`; see `agr_workflow.py:538–731` for index/measurement. |
| Split source into reviewable scene layers | Repo: `agr scene prepare`, with `library/scene_layers/revit_layers_v001.json` | Thin adapter call plus project/picture wiring; preserve accepted split contract. | `agrpilot_scene_prepare` → installed `agr.exe scene prepare` (`agr_workflow.py:127–195`). |
| Scope PartsList, validate the modelling proposal and collect Gate 1 | Repo: `schemas/PartsList.schema.json`, `src/dt_ai/parts/proposal_check.py`, `src/dt_ai/intake/stage_sheet.py`; wrapper: pilot job state and decision binding | `propose`/`parts_preview`/`confirm_pilot` use a local receipt flow, not established parity with `agr proposal-check` or `stage-sheet`. DSH `agr-preset/parts-contract.py` is another contract consumer. | `agrpilot_propose`, `agrpilot_parts_preview`, `agrpilot_confirm_pilot`, `agrpilot_state`; no dedicated `stage_sheet`/`stage_decision` registration in this catalog. |
| Plan / measure / build OKS body | Repo: `agr body`, `tools/methods/body/body_lattice.py`; wrapper: `tools/wall_workflow.py`, `tools/wall_planning.py`, `tools/body_run.py`, `tools/body_measure.py`, `tools/body_readback.py`, `tools/blender_pilot.py` | `wall_workflow` delegates to installed CLI for building. Local planning, measurement and pilot build are more than transport; candidate consolidation after a behavior parity check, not proof the pilot is the lattice route. | `agrpilot_model_walls`, `agrpilot_build_pilot`; `agrpilot_reveal_review` for a scoped review. |
| Generate and revise windows / reveals | Repo: `agr window-generate`, `tools/windows/`, AGR Tools stages 2–4; wrapper: `tools/window_workflow.py`, `tools/window_measure.py`, `tools/window_build.py`, `tools/reveal_review.py` | Multiple front doors; distinct workflows and job assumptions. Revision pins a configured worktree, not the live mirror; inspect the binding before moving. | `agrpilot_window_samples`, `agrpilot_revise_window_sample`, `agrpilot_reveal_review`; `opencode.jsonc:23–25`, `agr_workflow.py:273–408`. |
| Measure/apply detached decor and trial finishes | Repo: `agr decor`, `agr finish-trial`, `tools/methods/body/decor_command.py`, `docs/agents/finish-trial-adapter.md`; wrapper: `tools/decor_build*`, `tools/decor_projection*`, `tools/brick_sample*`, `tools/material_ids*` | Overlapping operation families; a requested copy-only finish trial is not material-ID approval. Separate trial kernels from picture/session delivery after checking exact receipts. | `agrpilot_build_accepted_decor`, `agrpilot_measure_decor_projection`, `agrpilot_brick_material_sample`, `agrpilot_material_ids_review`; `agr finish-trial` is documented via terminal for both adapters, not a native `agrpilot` call. |
| Route stage, ask for decision, send current review sheet | Repo: `docs/agents/decision-trees.json`, `tools/architecture/decision_trees.py`, `agr stage-sheet`, `agr stage-decision`; adapter owns session attachment and identity | Decision-tree PNG (general choices), current stage PNG (exact objects + hash), and proposed PartsList PNG are different receipts. Do not collapse gates by treating an image path as acceptance. | `agrpilot_parts_preview`/`confirm_pilot`, scoped review tools, `agrpilot_review_result`/`preview`; repo's [stage-sheet adapter contract](../../agents/stage-sheet-adapter.md) defines the canonical handoff but no catalog proof of its use. |
| Derive VPM↔NPM, site build and placement, publish library | Repo: `src/dt_ai/cli/agr.py` routes to `dt derive`, ground and site placement; `tools/library/publish.py`; `routes/site.md` | AGR Tools VPM/NPM stages can be Max-backed alternatives, not automatic proof of parity. MAF `--plan` is not conversion. No `agrpilot` endpoint dedicated to these operations. | `agrpilot_registry`/`reference` provide pointers; no dedicated dispatch verified. Do not infer availability from a route mention. |
| Export, package, and validate | Repo: `tools/derive/build_manifest.py`, `tools/qa/validate_package.py`, `src/twinqa/`, `tools/qa/sintez_checker.py`; wrapper: `tools/blender_pilot.py` | `agrpilot_export_pilot` builds a pilot export/readback, not a delivery ZIP. `agr_package_validate` and `agr validate` share validator; optional QA sidecar topology/IDs/GLB/IFC provide different checks. | `agrpilot_export_pilot`; allowlisted `agrtools_agr_package_validate`, `agrtools_agr_mesh_names`, `agrtools_agr_geojson_check`, `agrtools_agr_xview_parity`; `agrqa_*` optional sidecar. |
| Stage tools / preview / apply in Max | Repo: `src/agr_mcp/server.py`, `src/agr_mcp/{tools,catalog}.py`, `src/agr_mcp/max_side/`, `adapters/max/agr_tools/` | MCP v1 compatibility aliases and v2/catalog/Max panel share some cores; distinct contracts or human gates are not duplicates to delete. Frozen/off-trail under D393/D394. | OpenCode `agrtools` stdio points to installed repo. Only four `agrtools_*` tool names explicitly allowed; registration is not authorization, live-host readiness, or a successful invocation. |
| Schedule, dispatch, review and reconcile board / Git state | External: `kanban:scripts/agr_refill.py`, `issues_to_cards.py`, `agr_board_pulse.py`, `agr_review_route.py`, `agr_automerge.py`, `red_main_autofix.py`; repo: `docs/agents/`, `tools/merge_policy.py`, `tools/pr_body_identity.py` | Policy repeated in worker instructions, repo checks and board shells; packager must not remove policy, test fixtures or subprocess targets because the OpenCode prompt does not name them. | Board is a separate client; no `agrpilot` tool in this catalog routes cron operations. [Cron registry snapshot](operations.md#cron-consumers) is configuration readback, not proof of any last run. |

## Surface count reconciliation

- Installed OpenCode: three fresh, configured stdio catalogs; `initialize` and `tools/list`, plus read-only `registry` and three `reference` calls on `agrpilot`. Registry returned the exact 10 base cells and the pinned SHA. The three references (`AGENTS.md`, `SKELETONS.md`, `oks-vpm.md`) matched 3,980 / 6,861 / 13,385 characters respectively, each in one response. `agrpilot` had **23** listed and 23 explicitly allowed; `tools/` had **27** tracked top-level Python files and **10** tracked nested entries. The adapter's Git HEAD was `307ee897ce46be27da3e5a1d4090e9b5493215c0`, with local changes. Do not infer live contents from that SHA alone.
- `agrtools`: **86** registered in the configured unsafe-off profile, exactly the same name set as the base repo `catalog()`. The reader mirror had the same HEAD as base with no tracked modifications observed. Of 86, only four have explicit per-tool OpenCode allows. `agrqa`: **4** reported and 4 explicitly allowed. No production tool was called.
- `agr`: **34 help rows**, including 4 explicit unavailable stubs and a second help row for the `ground` variant. That is **29 distinct non-stub command heads** in the printed help, not a claim that all 29 finished a production run. `ALIASES` has 7 entries and `SCRIPTS` 12; additional branches are dispatched explicitly. The approximate card counts (22 / ~65 / 13) are not the snapshot totals. See [mcp-catalog.csv](operations.md#mcp-catalog) and [agr-cli.csv](operations.md#agr-cli).
- DSH: `agr-preset/cordis.patch.yml:20,64–66` names the same live mirror and `agr_mcp.server`. `dsh:opencode-agr/tools/agr_workflow.py` and `dsh:agr-preset/skills/agr-workflow/SKILL.md` are additional consumers to reconcile; examined as files, not a started DSH session. `dsh:agr-workflow/SKILL.md` is another saved skill copy. No tokens, credentials, cron prompts, delivery destinations or model inputs were exported.


## external-sources

```csv
source,sha256
dsh:AGR-PILOT-feedback.md,06769a2df14ecdfbd39152aee60300d3505d8d165ff6705e873cd78b91f9dd46
dsh:README.md,09dd0beb0273454d502da272a576dad10afed785f9c3e9e8c92468f4d97a4ad4
dsh:agr-preset/community-blender.js,1fb060b9d062581d39ed078eb21b2973185568602c46a133f65bdfae82e4de2e
dsh:agr-preset/cordis.patch.yml,cdd71cd7198ef8f732bf1e5acd889ed4accf7dfa1d02bf8a0d9dd93ed40b4368
dsh:agr-preset/inspect-fbx.py,e25285c730d1329661050da5c6d32a371a00cc07c123765a3ba60e2f72311c7f
dsh:agr-preset/intake.js,c04bd210f5e7641b6c747ba0894f9cbab84a3b41a4197a909bfb528829c133e0
dsh:agr-preset/intake.test.mjs,7dacc5ab74566aef6302d19c8348a5d4493fcc4b49663e8d6464a486f0cb9f9d
dsh:agr-preset/parts-contract.py,7ba83988105d32d70695e2b118bc2be0e3d86db2de394dbe49181ba5446322ef
dsh:agr-preset/scope.js,d3491f70992472594f2e73306e6c52f6e31d44a3d0a7c2f2bd3bd2e579dc438e
dsh:agr-preset/skills/agr-workflow/SKILL.md,4064067a6f648a1e37675f9cc6ba2c24d09d29082a3c204fcb31a2f7bcf9d9e9
dsh:agr-workflow/SKILL.md,4064067a6f648a1e37675f9cc6ba2c24d09d29082a3c204fcb31a2f7bcf9d9e9
dsh:opencode-agr/.opencode/agents/agr-pilot.md,adb19f6433a8992dbe9f309a20fe0c27a7e8b796a9105046269eb725a0c06df7
dsh:opencode-agr/Open-AGR.cmd,dd8a190e12e85da1938f2081286683c9976954c9db9ba6e43102597ec312d7ba
dsh:opencode-agr/README.md,b63db0cd05996094055e8788ede0e3a1ec6eddc252ec3c86672ce00b152ef93e
dsh:opencode-agr/opencode.jsonc,f1b37060f5aa22a97fafb28a1911033b19e803118e1725ec5ea63c1e2babf15d
dsh:opencode-agr/tools/agr_workflow.py,695ecf0f9ff55dcf47bea81adb5b5f34c4f88c39e6698663d72da417ca95cd3c
dsh:opencode-agr/tools/blender_pilot.py,07cc9560315e170680a0e6d058f07e415b855a5e1a3a5c7812b2a41dced2cc90
dsh:opencode-agr/tools/optional/Open-IsolatedBlender.cmd,2421698fc018a6cdbe8087b6c384c6dceafd02941c8a0fe92df2740cd705c663
dsh:opencode-agr/tools/optional/README.md,41cac41ad0e4bbf77fe6373967349f904b6a270d5b298c7d8c18047b9087d09f
dsh:opencode-agr/tools/optional/agr_qa.py,9f375f24d48b8e5dabbc7037cce02d92a923eb1dd5529317b294dfc41f34c215
dsh:opencode-agr/tools/optional/extract_mesh.py,c791b6148870e83ad545c89eff723db524ff546e8e9612af8e8ff3fccca4f972
dsh:opencode-agr/tools/optional/ifc_worker.py,dcf681fb4db33b74e73841f11a9f1ba50f587fa9f0c830bcbf8b05378cb2356d
dsh:opencode-agr/tools/optional/mesh_worker.py,a4ca2048a02c7e1db5ecad8e983518af1e2596d89a7952d2e2a2d952963830d9
dsh:opencode-agr/tools/optional/review_scene.py,b8945ac8844667cafe1e6c7dbcda20e48dc2f737dbfa47b6a6c742d753443e2f
dsh:opencode-agr/tools/optional/verify_modules.py,f43f6e432d8c056fe6f9339445d9cfe9610d1596fc5329a4754177bef008ce2f
dsh:opencode-agr/tools/optional/verify_viewport.py,12fd8de399e67a701aff5e0e1f82bbbeb5235dfa0c68d08912388b29d16c30ab
dsh:opencode-agr/tools/parts_preview.py,5c7cedb68730181aa7413d3020915ac53fe4e40679918a1461c23d4202594fd4
dsh:opencode-agr/tools/verify_workflow.py,a621594bf44e31eac4f7c980a0f957e7966e676b6854f5fc76819e257f086578
kanban:profiles/ACCEPTANCE_TABLE.md,4991f34e5aa100cf78b12362789923de63dee67d28b46259bac84452c21e2d76
kanban:profiles/COORDINATION_RULES.md,83e2bb53f6b99df75ba5919a0bf6c2037355cee59f0e5850304f25e3fadea144
kanban:profiles/PROMPT_RULES.md,04da8387e6f9912454aba5b9a557fe7e1fb33415db68ba48ca4161e2a40d7d22
kanban:profiles/dt-evaluator/SOUL.md,ea3fb72b41c399d317e8dfdfe7d495b812f2a5bc0703690d316b57cd4d0bd5f7
kanban:profiles/dt-experimenter-codex/SOUL.md,34f2aacca9e18883be716df78ebf3e437069bcdfbf3fdd6f49b7c52800e237ad
kanban:profiles/dt-experimenter-cursor/SOUL.md,fe0e2a9ba61ebe978bf60d7e4526ee43172f9b3b72289c9709403fb23db25602
kanban:profiles/dt-experimenter/SOUL.md,665531d0b9f0710584c92f7c0df057df70ada86ac8994488ba546d847d955a49
kanban:profiles/dt-hypothesizer/SOUL.md,0125f96a921bc40e282d1e7077a18f3d5fa2a335f2dfda09ea7ce757d5f0b737
kanban:profiles/dt-prompt-engineer/SOUL.md,e140e3c20402060135589a57112cf32775ad4ea6fccfe69e37e98a5df955b3c4
kanban:profiles/dt-reviewer/SOUL.md,6f97291c38136ebdee7a9cb345337e0b498a428a810bdfc0a7a5b1a3327a6863
kanban:profiles/dt-worker-agy/SOUL.md,a3be800a788679ffd595d005c7d6cbe61e115ae008fb108cc50073cbb9afa48e
kanban:profiles/dt-worker-codex/SOUL.md,2b8e9c16a393a624b07c51446f088e6920d7a945a1e33dce3671e6961c94f5a1
kanban:profiles/dt-worker-cursor/SOUL.md,e2b3ad16c4f1ec0b9113244ebb7985f9b792d715889ae1e3707e77fb834cd23e
kanban:profiles/dt-worker-deepseek/SOUL.md,782eb5ac7a47bea4b310706bb91127eef7393a05bec2fc79c9866b4515fe9c6d
kanban:profiles/dt-worker-pi/SOUL.md,491876e059271e463903356aa66e21aedc833176426e71cc36fd9c9a513a351c
kanban:profiles/dt-worker/SOUL.md,e7876cf4887774532f08c14caca3adc829d8b254a8346bad0c11f4fc5f97d643
kanban:profiles/models.yaml,accedf91666ca88e0016e24108eb7c771627419331d3a09a633f910ed5cf28bb
kanban:scripts/add_issues.py,d7ce13f30a2c93c491afcd408a5a38b1c847cd0f5e13e3d61dfeba553991d6ee
kanban:scripts/agr_automerge.py,ea9026dacc0c29d84bc39eb21166872f61f1f19caf63f35e70df157af9494fc4
kanban:scripts/agr_autoresearch_keeper.py,e4ad766c48201bd829e42a39c612c926b16d169b10321b971af99dc86a542557
kanban:scripts/agr_blocked_monitor.py,8cf48a7ce544b473a1be33aec41dcc1449318896f3b1ee1d17b6af56bd4bfe26
kanban:scripts/agr_board_pulse.py,5031ba1fd463b2eff540e49ec20329859070796355df86c350efb8fcf4b05869
kanban:scripts/agr_cloud_setup_notify.py,db6eb2eae39d5f8d99e7c2b3467b567908bfeb1ee17980c6585c9a48124e5f6a
kanban:scripts/agr_cooldown_restore.py,9178f19e4ea610dabfa83bfa01a675ca692f203e22f36c29d72203b801706aa9
kanban:scripts/agr_kpi.py,030318b762be6e30cc30485bb80efad0316e35a7f87cc2cd7bce4d5e87b5e011
kanban:scripts/agr_readiness_card.py,4216050f84d6291157eec5ceb592789b18f434bf84ccb7bb6afce9f090e3b91f
kanban:scripts/agr_refill.py,67afae643673b12b3175a7ac74a4991e182b1a956804dd3d9b9c291705749fd3
kanban:scripts/agr_release_116.py,e63a6d5b2d7923dc37965dcf6b0dc59ca1027535795e84b90bc70a4f7c323a6f
kanban:scripts/agr_review_route.py,6ca9100346b2cd1aaa0457184d466f400067b071e1cc5b2c956157247cd70e67
kanban:scripts/agr_slots_ab_report.py,bd207c9b2326c6bd162b29dac703039863a4a2f3a3125b2cab282d9776636b8b
kanban:scripts/agr_slots_ab_set3.py,d7ae0f4a4bd2ecfbf27c0edde443c6df2d67ba85a3c47c13b75d1ab021e07b51
kanban:scripts/agr_status_push.py,61c3619c8a94508ab33c3bbfaf4fc2e542e1b13047b0d14d5abd714594a6ca95
kanban:scripts/agr_swarm_watch.py,a9ce754bf178fd43a2350871c2282db9a68d9826037fbd75cdf6dae5e003d184
kanban:scripts/agr_sync_upstream.py,726244ebc3477311583d37362aa2ece8586f7b27fa9bb78b37c72562cbd740b8
kanban:scripts/agy-run.sh,2f66edc5fb6c5d570a5a10a553ea65b55e4bcbbf6c4e241d46888d43694446c2
kanban:scripts/blender_exec.py,31518550f403a45031bc351fc76167daee268cdf3d54c3e46bde52b7eb432f9d
kanban:scripts/check_pr_base.py,3c7ca5d5cd4714e8bbdec9c5ede4fde9596044182d9c2db0a75c9163ff414cba
kanban:scripts/close_merged_issues.py,04ae68b6d5dbd4ad4f5485154aecae7690bdd43f63e6d57dbaef08c7d2146795
kanban:scripts/colony.py,fcc21e9c6aaa88c6a2d3d23259e3edede75559bbb0750048faa2eb7c19b2d606
kanban:scripts/dcc_batch.py,bcb802601a250c0acedff874f4b663fc3ae8084c5b6f48cea4ff02cd1e18502c
kanban:scripts/driver_tokens.py,edd0b275582dd4f95efcae73b672b699f6da986534be436443ba52b290ad26d2
kanban:scripts/experiment_cards.py,fb9e9cdf9fee3bb39090387b304374a7a840c1784d6532df1ba3f438a162c82c
kanban:scripts/forum_cli_colony.py,01cedd5e3de381d0c29e6f381ea7d74e3ea318ec0f1df95c3bc3748c704de3c8
kanban:scripts/forum_cli_moltbook.py,d9bed8617d08e02c44e5dae4d1c0f5b6dd887060631a031b13793934c0092034
kanban:scripts/forum_cli_round.py,d7a87a29a18b0328b2bf900d54b8b0009291add5995c6842e43f135536abd271
kanban:scripts/forum_post_metrics.py,9800d1f5a74d77d55102a2e271c82d08f0ee8041d48b1915431df1beb782726b
kanban:scripts/forum_unread.py,6dd169db89f5ea9a313307642a2651c229bc0af149e87a23fb9372ff76792a02
kanban:scripts/git_orphan_watchdog.py,44a019f6a0586172d924dbd203a0c58a8d16c647df68b9bcb35a35f595441c88
kanban:scripts/handover_report.py,5975f2c203023439107fecb1c87fbd6b05d5c1bde2bed651b48bb8973b42a3ce
kanban:scripts/hygiene_autoqueue.py,d792844bddbe659710d16c143ddf87f138fab368a1ca957ffa442bcfae5a0ab9
kanban:scripts/ideas_triage.py,2482548e57407c3aca78ce5703b21d74f7afb2faf1b85d9e23392aefb204d830
kanban:scripts/issues_to_cards.py,0cb6a6f8bbc0fb2ba93554517af9e87ce1c0141dd906e79a21326c54b27bd6e4
kanban:scripts/kanban_report.py,6c5b646109d69dd376c9f7451f24832241ad78d48dd2a51bfaebbda4bcd6e7c1
kanban:scripts/max_exec.py,3de5edf08eee4108555ea09413961393650eaf8086669c43807a3256aa7d4a8e
kanban:scripts/merge_order.py,353aa5b39686b237fba00145e4fc43dd97bf2b86a651f904ae97da8df3542ebb
kanban:scripts/molt.py,223a612c4d1abc779a1bca492af03f2a73ac779ef0086c84d0f9f904a404ad20
kanban:scripts/nested_agent.py,3b01a42b0e0637fdf1c48c27c65d248bddd7ccbc5186a78d686dc37c2c790263
kanban:scripts/night_116.py,fd3e29b99326d7ee34edcebff3e00fa4cd6fe9b381da87bce4ee03713df14a28
kanban:scripts/night_review_extract.py,7204cf8367ae12e5d875392cda37d0fb4335868d8b32f1796c07245551aec6f6
kanban:scripts/night_review_prompt.md,1d7764a8699e3add015ae4bb0b0669faea0d8218eb7bcdd3d7bcf27d5a59fce1
kanban:scripts/night_review_prompt_5d.md,bbef7d94e7b6615ae964084e2ff800b8a16992edefee33cc9fe7115527dc1a3d
kanban:scripts/night_review_push.py,d063354db0dfd0bf131d4d87fbc9d37e44fbfc8f3db075b19fa5e6718a8995f8
kanban:scripts/pi-run.sh,3c78817c406f711b57d1ea94b5e618b89e21e2f252eb6220320dd8e531685f0b
kanban:scripts/pi_lane_monitor.py,b22f3e76f2debcedf26c29b363d3247674d9ab0727288f837bee6775d2a02a77
kanban:scripts/pi_subagent_race.sh,375609c2589cf7eb27434f0e95a2ac13ccc0f49bf14385fc66447e8422a40b4b
kanban:scripts/prompt_digest.py,fa6b035291005df47c64ae9d3b808882cd0645691742aad27d58c1baa24d9a16
kanban:scripts/provider_failures.py,6b828be27d0e6e6ffd39fc3433bdcb2bd244c212c24edd1f7dfaa6d2bbb165bd
kanban:scripts/red_main_autofix.py,689479b67b5dfebfa679a0f520258c4b1311d4425af723b88fdc039308f06b19
kanban:scripts/repo_guards.sh,c791229cdcae402aeb0b68f82d1dff039476e69c421cf4906fe829e199044f36
kanban:scripts/research_digest.py,bfd6c104db752e8f77a4c146feefb741bdcd80e02db83ab25ce3f896a5466219
kanban:scripts/revit_exec.py,ae45e83b73d354b8e76ecc187ae833643db53fb6bfad90c5e715c889c1215616
kanban:scripts/set_worker_gh_token.sh,94241666962d16fc2df1d695844ae39568b68b7c4d782300fe2fec80f4b18226
kanban:scripts/slim_fat_profiles.sh,19caf231a95b99a548d400a6333aea7bf9d7af4cb3127c4273cbe2a5c4a21709
kanban:scripts/suite_slot.py,ac86174ee7f9973b2e42f766bf1db23c6ef00facfcff27d5f1f73b18c4fb6a9d
kanban:scripts/suite_slot_ab.py,a530cda2b46a6553c1ba5aee12405a46d0230790139d50cdb75b9058c7d43b97
kanban:scripts/token_before_after.py,1bb9744e4176fc326fd8767f263e10b1774f155469e825470d15bbaa85114318
kanban:scripts/untriage.py,278d89f9ca3b13986482664e05fb361e1ee8890b748daff54b935d6e43cf8a6d
kanban:scripts/worker_context_audit.py,21df9664f4aeb975cab2cf9f525139bca9dd1cc5130eff99c00ac12d89494742
kanban:scripts/workers_report.py,3084699d4043010f53269b3d5493ccae73747b0873c9e587f7436325340b87a2
opencode:.opencode/agents/agr-pilot.md,847ae583411f6a63a82d9ba46b92e579cd9cf5bbb6ea6cbbf69ae8db90c7f81b
opencode:HERMES-3D-WORKFLOW.md,7f4ecc58414f1656fd6c847282a148de09fc07a52a6d65721c8bf70a5005d7fa
opencode:Open-AGR.cmd,dd8a190e12e85da1938f2081286683c9976954c9db9ba6e43102597ec312d7ba
opencode:README.md,b63db0cd05996094055e8788ede0e3a1ec6eddc252ec3c86672ce00b152ef93e
opencode:opencode.jsonc,5b45c755b238eecc394a9f3fd8713c23ad4ffa995b7e9880ecd335e57e9156ae
opencode:tools/agr_workflow.py,6910dc7f5bbb39cea5166d67a3e301ab967e69e355bb53a99ce61c747fb38085
opencode:tools/blender_pilot.py,07cc9560315e170680a0e6d058f07e415b855a5e1a3a5c7812b2a41dced2cc90
opencode:tools/body_measure.py,da6b2ed5aa7c6ba988cb936db75c3c0026bde812fd61bd4f8c25b62c5968c3fb
opencode:tools/body_readback.py,c62fb4061275c847e567ef4bd4bcd2c8ca942d93657818d957788513e8b05c3e
opencode:tools/body_run.py,f95c917cbe4151292c0bc24fab2faf15d81e885bdf78c8bae7f6dd6c57149a4e
opencode:tools/brick_sample.py,78ef252c1151c5fecfc3248676a1b55dd50479656eb29bd04b7692e76fe47c1c
opencode:tools/brick_sample_native.py,c9c13b992868d9c4da2651152e3e092a690ec60e5dc9d2389992f60d14c1ba53
opencode:tools/decor_build.py,1d5ed88a8590cef6d3dec36404fdf3ef272b8c2c1a4d1ed76c1bf0be79e48512
opencode:tools/decor_build_native.py,e4bb3ce4dd6e3dd5a5b42755cce0ed04a7fb874663df38238f551800c4bb68df
opencode:tools/decor_projection.py,c4858e55ebdb928b6a91acf93835ebcf7b94340eae4f20e150026a721bd105e0
opencode:tools/decor_projection_native.py,3f0248e04b4c7139feb50a3886de92435b48486670b17a3b931037da8d573b7b
opencode:tools/id_etalon.py,8ddcbaa3ce02f5df768329a3ce3e548f40058ae44a5e3fd08ce61ed693c44804
opencode:tools/material_ids_native.py,d3ff03523fbed69fde38d5e62d20207c5c4bf57ef1d365977288c9bb26d1a962
opencode:tools/material_ids_review.py,87f332adc8ce06ed28935133c5837168d69e299cce551146661ae18bd00b01d3
opencode:tools/opencode_decision.py,ad87eee327ddd5373caebb95d1081421ae0fef411a0de801d95f8970f16d8d25
opencode:tools/optional/Open-IsolatedBlender.cmd,2421698fc018a6cdbe8087b6c384c6dceafd02941c8a0fe92df2740cd705c663
opencode:tools/optional/README.md,41cac41ad0e4bbf77fe6373967349f904b6a270d5b298c7d8c18047b9087d09f
opencode:tools/optional/agr_qa.py,9f375f24d48b8e5dabbc7037cce02d92a923eb1dd5529317b294dfc41f34c215
opencode:tools/optional/extract_mesh.py,c791b6148870e83ad545c89eff723db524ff546e8e9612af8e8ff3fccca4f972
opencode:tools/optional/ifc_worker.py,dcf681fb4db33b74e73841f11a9f1ba50f587fa9f0c830bcbf8b05378cb2356d
opencode:tools/optional/mesh_worker.py,a4ca2048a02c7e1db5ecad8e983518af1e2596d89a7952d2e2a2d952963830d9
opencode:tools/optional/review_scene.py,b8945ac8844667cafe1e6c7dbcda20e48dc2f737dbfa47b6a6c742d753443e2f
opencode:tools/optional/validate_glb.cjs,154255f4c08b3425c9bdbeca63bcabb02104f6b0f9951410cde0e216571385c0
opencode:tools/optional/verify_modules.py,f43f6e432d8c056fe6f9339445d9cfe9610d1596fc5329a4754177bef008ce2f
opencode:tools/optional/verify_viewport.py,12fd8de399e67a701aff5e0e1f82bbbeb5235dfa0c68d08912388b29d16c30ab
opencode:tools/parts_preview.py,5c7cedb68730181aa7413d3020915ac53fe4e40679918a1461c23d4202594fd4
opencode:tools/reveal_review.py,19b835998dc01992243cbd782d23555df8a44c1da18beb63ccd95f057bf0d0c3
opencode:tools/reveal_review_native.py,e3f09e9a757ee7b6e2f1dca8118f815893b14ce76fa36b2176a9ee71412c2d10
opencode:tools/split_revision.py,5ba2ba0934e174993bf347811c87409b2bcbb318d92903e61b6ae50044d6b185
opencode:tools/verify_workflow.py,471b684f7ccb00a9f22ace9a53ea664f8968610f2cea16c5d1cdefb5ec288818
opencode:tools/wall_planning.py,ea99f91c133c9eb5c1951d6866f3b392f76af3ef658b528158aa658002e1755b
opencode:tools/wall_planning_scene.py,ec62a1ace6854fc66d363080e2412b63766c78576a1c7ca83177ae1be6995fcc
opencode:tools/wall_workflow.py,cc1cebb643cafdcde1fc4b144598ea8738e6b3e6f71dfd90858466be8d00c93c
opencode:tools/window_build.py,3b939413de94854063dda1045f704e2e06b38da74b2e4d5cc08934aadd0644ef
opencode:tools/window_build_native.py,8e7078d4c1dde7857971b5dde7cbcaaa91693e285f05109ae540faefa5064a16
opencode:tools/window_measure.py,d494ae41287e8c1c2d63e1a9e0a4db7725a1ee605251bb6e042b5ed733408676
opencode:tools/window_workflow.py,16c1354c3cae5e3274b36c803654c5521b6119d376f4a6d4d4218ac8aa4f1b3b
```


## cron-consumers

```csv
job,state,enabled,script_basenames_in_config,scope
agr-pilot night refill,scheduled,True,kanban:scripts/agr_refill.py,configuration only; no execution asserted
agr-pilot upstream sync,scheduled,True,kanban:scripts/agr_sync_upstream.py,configuration only; no execution asserted
agr-pilot worker KPI,scheduled,True,kanban:scripts/agr_kpi.py,configuration only; no execution asserted
agr-pilot repair blocked cards,scheduled,True,kanban:scripts/agr_blocked_monitor.py | kanban:scripts/agy-run.sh | kanban:scripts/cursor-run.ps1,configuration only; no execution asserted
agr-pilot automerge,scheduled,True,kanban:scripts/agr_automerge.py,configuration only; no execution asserted
agr-pilot #116 drain + night rerun,completed,False,kanban:scripts/night_116.py,configuration only; no execution asserted
agr-pilot prompt digest,scheduled,True,kanban:scripts/prompt_digest.py,configuration only; no execution asserted
agr-pilot cloud setup final notification,completed,False,kanban:scripts/agr_cloud_setup_notify.py,configuration only; no execution asserted
agr-pilot status push,scheduled,True,kanban:scripts/agr_status_push.py,configuration only; no execution asserted
agr-pilot readiness assessor,scheduled,True,kanban:scripts/agr_readiness_card.py,configuration only; no execution asserted
colony agr-digitaltwin round,paused,False,,configuration only; no execution asserted
"research digest: global 3D methods from human sources (Claude Code opus, weekly Mon 10:00)",scheduled,True,kanban:scripts/research_digest.py,configuration only; no execution asserted
agr-pilot swarm watch,completed,False,kanban:scripts/agr_swarm_watch.py,configuration only; no execution asserted
agr-pilot autoresearch keeper,scheduled,True,kanban:scripts/agr_autoresearch_keeper.py,configuration only; no execution asserted
agr-pilot red main autofix,scheduled,True,kanban:scripts/red_main_autofix.py,configuration only; no execution asserted
agr-pilot hygiene autoqueue,scheduled,True,kanban:scripts/hygiene_autoqueue.py,configuration only; no execution asserted
agr-pilot board pulse,scheduled,True,kanban:scripts/agr_board_pulse.py | kanban:scripts/issues_to_cards.py | kanban:scripts/untriage.py,configuration only; no execution asserted
```


## mcp-catalog

```csv
server,tool,opencode_name,registration_owner,handler_hint,mode,explicit_policy
agrpilot,brick_material_sample,agrpilot_brick_material_sample,opencode:tools/agr_workflow.py:328,,adapter-handler,allow
agrpilot,build_accepted_decor,agrpilot_build_accepted_decor,opencode:tools/agr_workflow.py:346,,adapter-handler,allow
agrpilot,build_pilot,agrpilot_build_pilot,opencode:tools/agr_workflow.py:1001,blender_pilot.py,adapter-handler,allow
agrpilot,confirm_pilot,agrpilot_confirm_pilot,opencode:tools/agr_workflow.py:970,,adapter-handler,allow
agrpilot,elevation_bands,agrpilot_elevation_bands,opencode:tools/agr_workflow.py:640,,adapter-handler,allow
agrpilot,export_pilot,agrpilot_export_pilot,opencode:tools/agr_workflow.py:1082,blender_pilot.py,adapter-handler,allow
agrpilot,inspect_fbx,agrpilot_inspect_fbx,opencode:tools/agr_workflow.py:607,,adapter-handler,allow
agrpilot,k3_source_documents,agrpilot_k3_source_documents,opencode:tools/agr_workflow.py:450,,adapter-handler,allow
agrpilot,material_ids_review,agrpilot_material_ids_review,opencode:tools/agr_workflow.py:310,,adapter-handler,allow
agrpilot,measure_decor_projection,agrpilot_measure_decor_projection,opencode:tools/agr_workflow.py:364,,adapter-handler,allow
agrpilot,measure_fbx_selected,agrpilot_measure_fbx_selected,opencode:tools/agr_workflow.py:656,"fbx_selected_geometry.py, tools/blender/fbx_structure.py",adapter-handler,allow
agrpilot,model_walls,agrpilot_model_walls,opencode:tools/agr_workflow.py:197,,adapter-handler,allow
agrpilot,parts_preview,agrpilot_parts_preview,opencode:tools/agr_workflow.py:811,parts_preview.py,adapter-handler,allow
agrpilot,preview,agrpilot_preview,opencode:tools/agr_workflow.py:1127,,adapter-handler,allow
agrpilot,propose,agrpilot_propose,opencode:tools/agr_workflow.py:733,,adapter-handler,allow
agrpilot,reference,agrpilot_reference,opencode:tools/agr_workflow.py:431,,adapter-handler,allow
agrpilot,registry,agrpilot_registry,opencode:tools/agr_workflow.py:410,,adapter-handler,allow
agrpilot,reveal_review,agrpilot_reveal_review,opencode:tools/agr_workflow.py:273,,adapter-handler,allow
agrpilot,review_result,agrpilot_review_result,opencode:tools/agr_workflow.py:1072,,adapter-handler,allow
agrpilot,revise_window_sample,agrpilot_revise_window_sample,opencode:tools/agr_workflow.py:380,,adapter-handler,allow
agrpilot,scene_prepare,agrpilot_scene_prepare,opencode:tools/agr_workflow.py:127,,adapter-handler,allow
agrpilot,state,agrpilot_state,opencode:tools/agr_workflow.py:785,,adapter-handler,allow
agrpilot,window_samples,agrpilot_window_samples,opencode:tools/agr_workflow.py:289,,adapter-handler,allow
agrtools,agr_agent_accept,agrtools_agr_agent_accept,src/agr_mcp/server.py:69-81,agent.accept,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_agent_context,agrtools_agr_agent_context,src/agr_mcp/server.py:69-81,h_context,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_agent_op_apply,agrtools_agr_agent_op_apply,src/agr_mcp/server.py:69-81,h_apply,v2; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_agent_op_preview,agrtools_agr_agent_op_preview,src/agr_mcp/server.py:69-81,h_preview,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_agent_request,agrtools_agr_agent_request,src/agr_mcp/server.py:69-81,agent.request,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_atlas_apply,agrtools_agr_atlas_apply,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_atlas_flora,agrtools_agr_atlas_flora,src/agr_mcp/server.py:69-81,atlas.flora,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_atlas_groundel,agrtools_agr_atlas_groundel,src/agr_mcp/server.py:69-81,atlas.groundel,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_atlas_preview,agrtools_agr_atlas_preview,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_atlas_sets_count,agrtools_agr_atlas_sets_count,src/agr_mcp/server.py:69-81,atlas.sets_count,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_body_capsules,agrtools_agr_body_capsules,src/agr_mcp/server.py:69-81,body.capsules,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_body_prepare,agrtools_agr_body_prepare,src/agr_mcp/server.py:69-81,body.prepare,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_body_roof,agrtools_agr_body_roof,src/agr_mcp/server.py:69-81,body.roof,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_check_run,agrtools_agr_check_run,src/agr_mcp/server.py:69-81,check_run,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_cleanup_apply,agrtools_agr_cleanup_apply,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_cleanup_preview,agrtools_agr_cleanup_preview,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_export_batch,agrtools_agr_export_batch,src/agr_mcp/server.py:69-81,export.batch,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_export_commit,agrtools_agr_export_commit,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_export_geojson_write,agrtools_agr_export_geojson_write,src/agr_mcp/server.py:69-81,export.geojson_write,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_export_ground_fbx,agrtools_agr_export_ground_fbx,src/agr_mcp/server.py:69-81,export.ground_fbx,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_export_pivot_place,agrtools_agr_export_pivot_place,src/agr_mcp/server.py:69-81,export.pivot_place,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_export_preview,agrtools_agr_export_preview,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_export_zip,agrtools_agr_export_zip,src/agr_mcp/server.py:69-81,export.zip,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_fbx_readback,agrtools_agr_fbx_readback,src/agr_mcp/server.py:69-81,h_fbx_readback,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_geojson_check,agrtools_agr_geojson_check,src/agr_mcp/server.py:69-81,h_geojson_check,v1; declared read_only=True,allow
agrtools,agr_handoff_export,agrtools_agr_handoff_export,src/agr_mcp/server.py:69-81,handoff.export,v2; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_handoff_import,agrtools_agr_handoff_import,src/agr_mcp/server.py:69-81,handoff.import,v2; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_handoff_verify,agrtools_agr_handoff_verify,src/agr_mcp/server.py:69-81,handoff.verify,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_light_check,agrtools_agr_light_check,src/agr_mcp/server.py:69-81,light.check,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_mat_table,agrtools_agr_mat_table,src/agr_mcp/server.py:69-81,mat.table,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_mat_tiles,agrtools_agr_mat_tiles,src/agr_mcp/server.py:69-81,mat.tiles,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_matid_check,agrtools_agr_matid_check,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_mesh_names,agrtools_agr_mesh_names,src/agr_mcp/server.py:69-81,h_mesh_names,v1; declared read_only=True,allow
agrtools,agr_model_perimeter_drop,agrtools_agr_model_perimeter_drop,src/agr_mcp/server.py:69-81,model.perimeter_drop,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_model_triangulate,agrtools_agr_model_triangulate,src/agr_mcp/server.py:69-81,model.triangulate,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_npm_build,agrtools_agr_npm_build,src/agr_mcp/server.py:69-81,npm.build,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_npm_to_vpm,agrtools_agr_npm_to_vpm,src/agr_mcp/server.py:69-81,npm.to_vpm,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_op_apply,agrtools_agr_op_apply,src/agr_mcp/server.py:69-81,op_apply,v2; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_op_preview,agrtools_agr_op_preview,src/agr_mcp/server.py:69-81,op_preview,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_pack_deliver,agrtools_agr_pack_deliver,src/agr_mcp/server.py:69-81,pack.deliver,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_package_validate,agrtools_agr_package_validate,src/agr_mcp/server.py:69-81,h_package_validate,v1; declared read_only=True,allow
agrtools,agr_place_drop_to_ground,agrtools_agr_place_drop_to_ground,src/agr_mcp/server.py:69-81,place.drop_to_ground,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_place_flora_repair,agrtools_agr_place_flora_repair,src/agr_mcp/server.py:69-81,place.flora_repair,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_place_maf_checks,agrtools_agr_place_maf_checks,src/agr_mcp/server.py:69-81,place.maf_checks,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_place_replace,agrtools_agr_place_replace,src/agr_mcp/server.py:69-81,place.replace,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_place_schedule,agrtools_agr_place_schedule,src/agr_mcp/server.py:69-81,place.schedule,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_project_passport,agrtools_agr_project_passport,src/agr_mcp/server.py:69-81,project.passport,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_address,agrtools_agr_qa_address,src/agr_mcp/server.py:69-81,qa.address,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_facade_compare,agrtools_agr_qa_facade_compare,src/agr_mcp/server.py:69-81,qa.facade_compare,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_fbx_split,agrtools_agr_qa_fbx_split,src/agr_mcp/server.py:69-81,qa.fbx_split,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_glass,agrtools_agr_qa_glass,src/agr_mcp/server.py:69-81,qa.glass,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_names_fix,agrtools_agr_qa_names_fix,src/agr_mcp/server.py:69-81,qa.names_fix,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_qa_normals,agrtools_agr_qa_normals,src/agr_mcp/server.py:69-81,qa.normals,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_package,agrtools_agr_qa_package,src/agr_mcp/server.py:69-81,qa.package,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_preflight,agrtools_agr_qa_preflight,src/agr_mcp/server.py:69-81,qa.preflight,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_procedural_objects,agrtools_agr_qa_procedural_objects,src/agr_mcp/server.py:69-81,qa.procedural_objects,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_scene_hygiene,agrtools_agr_qa_scene_hygiene,src/agr_mcp/server.py:69-81,qa.scene_hygiene,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_sintez,agrtools_agr_qa_sintez,src/agr_mcp/server.py:69-81,qa.sintez,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_xform,agrtools_agr_qa_xform,src/agr_mcp/server.py:69-81,qa.xform,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_qa_zero_area,agrtools_agr_qa_zero_area,src/agr_mcp/server.py:69-81,qa.zero_area,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_scene_census,agrtools_agr_scene_census,src/agr_mcp/server.py:69-81,scene.census,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_scene_maps_usage,agrtools_agr_scene_maps_usage,src/agr_mcp/server.py:69-81,scene.maps_usage,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_scene_missing_maps,agrtools_agr_scene_missing_maps,src/agr_mcp/server.py:69-81,scene.missing_maps,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_scene_units,agrtools_agr_scene_units,src/agr_mcp/server.py:69-81,scene.units,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_source_intake,agrtools_agr_source_intake,src/agr_mcp/server.py:69-81,source.intake,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_tex_erm_normal_check,agrtools_agr_tex_erm_normal_check,src/agr_mcp/server.py:69-81,tex.erm_normal_check,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_tex_finish_map,agrtools_agr_tex_finish_map,src/agr_mcp/server.py:69-81,tex.finish_map,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_tex_format_fix,agrtools_agr_tex_format_fix,src/agr_mcp/server.py:69-81,tex.format_fix,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_tex_material_type,agrtools_agr_tex_material_type,src/agr_mcp/server.py:69-81,tex.material_type,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_tex_placeholders,agrtools_agr_tex_placeholders,src/agr_mcp/server.py:69-81,tex.placeholders,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_texel_readout,agrtools_agr_texel_readout,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_ucx_apply,agrtools_agr_ucx_apply,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_ucx_audit,agrtools_agr_ucx_audit,src/agr_mcp/server.py:69-81,ucx.audit,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_ucx_preview,agrtools_agr_ucx_preview,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_ucx_rename,agrtools_agr_ucx_rename,src/agr_mcp/server.py:69-81,ucx.rename,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_ucx_triangulate,agrtools_agr_ucx_triangulate,src/agr_mcp/server.py:69-81,ucx.triangulate,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_udim_ids_to_udims,agrtools_agr_udim_ids_to_udims,src/agr_mcp/server.py:69-81,udim.ids_to_udims,v1; declared read_only=False,see predicates in opencode.jsonc
agrtools,agr_udim_matid_unwrap,agrtools_agr_udim_matid_unwrap,src/agr_mcp/server.py:69-81,udim.matid_unwrap,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_udim_slots,agrtools_agr_udim_slots,src/agr_mcp/server.py:69-81,udim.slots,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_uv_nudge_apply,agrtools_agr_uv_nudge_apply,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_uv_nudge_preview,agrtools_agr_uv_nudge_preview,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_vpm_build,agrtools_agr_vpm_build,src/agr_mcp/server.py:69-81,vpm.build,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_win_generate,agrtools_agr_win_generate,src/agr_mcp/server.py:69-81,win.generate,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_win_place,agrtools_agr_win_place,src/agr_mcp/server.py:69-81,win.place,v2; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_xview_check,agrtools_agr_xview_check,src/agr_mcp/server.py:69-81,handler,v1; declared read_only=True,see predicates in opencode.jsonc
agrtools,agr_xview_parity,agrtools_agr_xview_parity,src/agr_mcp/server.py:69-81,h_xview_parity,v1; declared read_only=True,allow
agrqa,ifc_storeys,agrqa_ifc_storeys,opencode:tools/optional/agr_qa.py,optional QA sidecar,catalog-only,see predicates in opencode.jsonc
agrqa,mesh_topology,agrqa_mesh_topology,opencode:tools/optional/agr_qa.py,optional QA sidecar,catalog-only,see predicates in opencode.jsonc
agrqa,validate_glb,agrqa_validate_glb,opencode:tools/optional/agr_qa.py,optional QA sidecar,catalog-only,see predicates in opencode.jsonc
agrqa,validate_ids,agrqa_validate_ids,opencode:tools/optional/agr_qa.py,optional QA sidecar,catalog-only,see predicates in opencode.jsonc
```


## agr-cli

```csv
help_entry,delegation_or_status,owner
inspect,dt inspect,src/dt_ai/cli/agr.py
package-vpm,dt derive package,src/dt_ai/cli/agr.py
package-npm,dt derive package-npm,src/dt_ai/cli/agr.py
ground,dt ground v015,src/dt_ai/cli/agr.py
zero,dt ground zero,src/dt_ai/cli/agr.py
place,dt place site,src/dt_ai/cli/agr.py
npm-light,dt derive maf-npm-light,src/dt_ai/cli/agr.py
openings,tools/source/openings.py,src/dt_ai/cli/agr.py
validate,tools/qa/validate_package.py,src/dt_ai/cli/agr.py
export-meta,tools/derive/export_meta.py,src/dt_ai/cli/agr.py
decor,tools/methods/body/decor_command.py,src/dt_ai/cli/agr.py
checker,tools/qa/sintez_checker.py,src/dt_ai/cli/agr.py
build-manifest,tools/derive/build_manifest.py,src/dt_ai/cli/agr.py
npm-ids,tools/derive/npm_ids.py,src/dt_ai/cli/agr.py
window-generate,tools/windows/generate.py,src/dt_ai/cli/agr.py
railing,tools/blender/railing.py,src/dt_ai/cli/agr.py
trainer,tools/trainer/trainer.py,src/dt_ai/cli/agr.py
library,tools/library/publish.py,src/dt_ai/cli/agr.py
open-review,tools/open_review_scene.py,src/dt_ai/cli/agr.py
ground site|zero,"dt ground site SPEC NEW_OUT (any site, D293 order) | dt ground zero (#1406)",src/dt_ai/cli/agr.py
brick-seams,"tools.materials.brick_seams (shared stdlib core, JSON candidate)",src/dt_ai/cli/agr.py
finish-trial,local exterior-face tile trial on a new Blender copy (#2300),src/dt_ai/cli/agr.py
package triangulate --in ZIP --out NEW_ZIP (optional V003 copy-only step),vpm-to-npm         dt derive atlas + dt derive npm (stop on failure),src/dt_ai/cli/agr.py
maf-npm-to-vpm,--plan: inspect the MAF skeleton (no conversion),src/dt_ai/cli/agr.py
body,stage-1 body core tools/methods/body/body_lattice.py in Blender (#1736),src/dt_ai/cli/agr.py
proposal-check,REQUEST.json PARTS.json [PLAN_DIR]: read-only OKS proposal check (#2280),src/dt_ai/cli/agr.py
scene prepare,step 0: split a Revit FBX into layers for Artem's Max correction [D390] (#1867),src/dt_ai/cli/agr.py
stage-sheet,current review picture and questions (OKS VPM),src/dt_ai/cli/agr.py
stage-decision,record a reply bound to the current review picture,src/dt_ai/cli/agr.py
ucx,UCX Main/Ground: ucx_build -> readback -> ucx10_core gap + V010 [D330],src/dt_ai/cli/agr.py
unwrap-atlas,unavailable: dt derive atlas --help; tools/materials/npm_atlas_udim.py (job-specific UV work),src/dt_ai/cli/agr.py
delivery-export,unavailable: dt derive npm --help; routes/npm-oks.md (export/readback),src/dt_ai/cli/agr.py
open-in-max,unavailable: routes/npm-oks.md step 7; existing Max bridge (confirm ownership first),src/dt_ai/cli/agr.py
contact-renders,"unavailable: routes/npm-oks.md step 7; existing job review/contact renders, no universal command",src/dt_ai/cli/agr.py
```
