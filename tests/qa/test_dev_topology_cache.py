"""Synthetic local cache checks. Delivery readback must always run fresh."""

import pytest

from tools.blender.fbx_readback import cache_namespace, cached_counts, mesh_key
from twinqa.geometry.topology import count_defects

V = [[0, 0, 0], [0, 1, 0], [1, 0, 0], [1, 1, 0]]
P = [[0, 1, 2], [2, 1, 3]]
E = [[0, 2]]


def test_counts_only_reuse_matching_inputs(tmp_path):
    code = tmp_path / "implementation"
    code.write_bytes(b"one")

    def seed(runtime="5.1", tol=0.002, indexed=False):
        return cache_namespace([code], runtime, "2", tol, indexed)

    def key():
        return mesh_key(seed(), V, P, E)

    ref = key()
    assert (
        len(
            {
                ref,
                mesh_key(seed(), V[::-1], P, E),
                mesh_key(seed(), V, P[::-1], E),
                mesh_key(seed(), V, P, []),
                mesh_key(seed(), V, [[0, 1, 2, 2, 1, 3]], E),
                mesh_key(seed("other"), V, P, E),
                mesh_key(seed(tol=0.003), V, P, E),
                mesh_key(seed(indexed=True), V, P, E),
            }
        )
        == 8
    )
    code.write_bytes(b"two")
    assert ref != key()


def test_corruption_and_swapped_records_are_cache_misses(tmp_path):
    counts = count_defects(V, P, E)

    def run(key="one"):
        return cached_counts(tmp_path, key, 0.002, lambda: counts)

    assert run() == (counts, False)
    assert cached_counts(
        tmp_path, "one", 0.002, lambda: pytest.fail("unexpected recompute")
    ) == (counts, True)
    (tmp_path / "two.json").write_bytes((tmp_path / "one.json").read_bytes())
    assert run("two") == (counts, False)
    for junk in (b"bad", b"x" * 8193, b"wrong\n[]"):
        (tmp_path / "one.json").write_bytes(junk)
        assert run() == (counts, False)


def test_no_errors_or_partial_counts_cached(tmp_path):
    for result in ({"error": "failure"}, {"isolated_edges": 0}):
        assert cached_counts(tmp_path, "key", 0.002, lambda result=result: result) == (
            result,
            False,
        )
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="broken"):
        cached_counts(tmp_path, "key", 0.002, lambda: int("broken"))
    assert not list(tmp_path.iterdir())
