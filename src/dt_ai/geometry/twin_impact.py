"""Pattern: new-case. Trace revision impact and hold incomplete connected updates."""
from collections import defaultdict, deque
from heapq import heappop, heappush

WRITES = {"translate", "resize"}


def graph(rows, declarations, protected):
    """Edges run from prerequisite to dependent. Merge scene and project declarations."""
    index = {r["id"]: r for r in rows}
    edges = set()
    for mapping in declarations:
        if not isinstance(mapping, dict) or mapping.keys() - index.keys():
            raise ValueError("unknown dependent or invalid dependencies")
        for child, parents in mapping.items():
            if (not isinstance(parents, list) or
                    any(not isinstance(k, str) or k not in index or k == child for k in parents)
                    or len(set(parents)) != len(parents)):
                raise ValueError("invalid prerequisite list")
            edges.update((k, child) for k in parents)
    if not edges:
        return None
    parents, children = defaultdict(set), defaultdict(set)
    for a, b in edges:
        children[a].add(b)
        parents[b].add(a)
    roots = sorted(k for k in parents.keys() | children.keys() if index[k]["source_changes"])
    impacted, queue = set(roots), deque(roots)
    while queue:
        for child in children[queue.popleft()]:
            if child not in impacted:
                impacted.add(child)
                queue.append(child)

    order, ready = [], []
    degrees = {k: len(parents[k] & impacted) for k in impacted}
    for k, count in degrees.items():
        if not count:
            heappush(ready, k)
    while ready:
        key = heappop(ready)
        order.append(key)
        for child in children[key]:
            degrees[child] -= 1
            if not degrees[child]:
                heappush(ready, child)
    cyclic = impacted.difference(order)
    # Keep a whole affected chain together when only part can be updated.
    # Changes in a working host may not be present in the incoming design.
    # Follow these down through unchanged intermediaries without treating a
    # hand-painted material as an edit to placement.
    dirty = {k for k in children if k in protected or
             (k not in impacted and set(index[k]["local_changes"]) - {"materials"})}
    unsafe, queue = set(dirty), deque(dirty)
    while queue:
        for child in children[queue.popleft()]:
            if child not in unsafe:
                unsafe.add(child)
                queue.append(child)
    blocked = cyclic | (unsafe & impacted)
    for k in impacted:
        row = index[k]
        if row["action"] not in WRITES | {"already_current", "within_tolerance"}:
            blocked.add(k)
        # A missing prerequisite can already match the candidate. A repaint
        # or an ignored delta does not coordinate a child with a moved parent.
        if "removed" in row["source_changes"] and children[k]:
            blocked.add(k)
        if any(index[parent]["action"] in WRITES for parent in parents[k]):
            if row["action"] == "within_tolerance" or "vertices" not in row["source_changes"]:
                blocked.add(k)
    queue = deque(blocked)
    while queue:
        k = queue.popleft()
        for peer in (parents[k] | children[k]) & impacted:
            if peer not in blocked:
                blocked.add(peer)
                queue.append(peer)
    for key in sorted(impacted):
        row = index[key]
        row["depends_on"] = sorted(parents[key])
        if key in blocked and row["action"] in WRITES | {"unchanged", "preserve", "within_tolerance"}:
            row["proposed_action"] = row["action"]
            row["action"] = "dependency_review"
    return dict(edges=[list(edge) for edge in sorted(edges)], roots=roots, impacted=sorted(impacted),
                order=[k for k in order if k not in blocked], cycle_blocked=sorted(cyclic),
                local_risks=sorted(dirty), held=sorted(blocked))
