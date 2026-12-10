#!/usr/bin/env bash
# Repo-wide guards every card runs next to its affected tests (rule 68 addendum, Artem 2026-11-17 «Да»).
# These checks scan the WHOLE repo (duplicate launches, D-row format, skill copy check, Blender exit code,
# route maps, job STATE headers), so a card's own affected tests never see what its diff broke elsewhere.
# Usage (inside the card worktree): bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh
# Exit 0 = green. Paste the last line (counts) into the review request together with the affected tests.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2
unset MSYS_NO_PATHCONV MSYS2_ARG_CONV_EXCL
export PYTHONUTF8=1
rc=0
T=$(mktemp -d)
echo "== duplicate_guard"
uv run python tools/architecture/duplicate_guard.py > $T/dup.txt 2>&1 || rc=1
grep -E "NEW COPY|ERROR|Traceback" $T/dup.txt | head -20
TESTS=""
for f in tests/test_decisions.py tests/test_model_maf_skill.py tests/test_blender_exit_code_guard.py \
         tests/test_route_maps_1392.py tests/test_architecture_map_1359.py tests/test_duplicate_status_1424.py \
         tests/test_job_state_headers.py \
         tests/test_search_noise_1614.py tests/test_scratch_input_guard.py; do
  [ -f "$f" ] && TESTS="$TESTS $f"
done
echo "== guard tests:$TESTS"
uv run pytest -q -p no:cacheprovider -n 4 $TESTS > $T/pytest.txt 2>&1 || rc=1
grep -E "^FAILED|^ERROR" $T/pytest.txt | head -20
tail -1 $T/pytest.txt
echo "repo_guards: $([ $rc = 0 ] && echo GREEN || echo RED)"
exit $rc
