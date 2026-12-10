#!/usr/bin/env bash
# R256 candidate (OBSERVE): baseline repo_guards.sh with duplicate_guard overlapped with the guard tests.
# Same commands, same test list, same -n 4; output printed in the baseline order after both finish.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2
unset MSYS_NO_PATHCONV MSYS2_ARG_CONV_EXCL
export PYTHONUTF8=1
rc=0
T=$(mktemp -d)
uv run python tools/architecture/duplicate_guard.py > $T/dup.txt 2>&1 &
DUP=$!
TESTS=""
for f in tests/test_decisions.py tests/test_model_maf_skill.py tests/test_blender_exit_code_guard.py \
         tests/test_route_maps_1392.py tests/test_architecture_map_1359.py tests/test_duplicate_status_1424.py \
         tests/test_job_state_headers.py \
         tests/test_search_noise_1614.py tests/test_scratch_input_guard.py; do
  [ -f "$f" ] && TESTS="$TESTS $f"
done
uv run pytest -q -p no:cacheprovider -n 4 $TESTS > $T/pytest.txt 2>&1 || rc=1
wait $DUP || rc=1
echo "== duplicate_guard"
grep -E "NEW COPY|ERROR|Traceback" $T/dup.txt | head -20
echo "== guard tests:$TESTS"
grep -E "^FAILED|^ERROR" $T/pytest.txt | head -20
tail -1 $T/pytest.txt
echo "repo_guards: $([ $rc = 0 ] && echo GREEN || echo RED)"
exit $rc
