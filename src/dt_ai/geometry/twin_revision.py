"""Pattern: new-case. Three-way component revisions in a declared common frame."""
from collections import Counter
from html import escape

import numpy as np

from dt_ai.geometry import recognition, twin_impact, twin_resize
from dt_ai.geometry.twin_assemblies import collect


def _changes(old, new):
    if old is None or new is None:
        return ["added" if new else "removed"] if old or new else []
    fields = [k for k in ("kind", "faces", "materials") if getattr(old, k) != getattr(new, k)]
    if not np.array_equal(old.points, new.points):
        fields.append("vertices")
    if (bool(old.aperture) != bool(new.aperture) or
            (old.aperture and (old.aperture[1] != new.aperture[1] or
                               not np.array_equal(old.aperture[0], new.aperture[0])))):
        fields.append("host")
    return fields


def _decide(row, old, new, local, tolerance, locked, rule):
    remote, edits = row["source_changes"], row["local_changes"]
    if "assembly" in row:
        return "locked"
    if not remote:
        return "preserve" if edits else "unchanged"
    remaining = _changes(local, new)
    if not remaining or (remote == ["vertices"] and remaining == ["materials"]):
        return "already_current"
    if locked:
        return "locked"
    if not old or not new:
        return "conflict" if edits else remote[0]
    if not local:
        return "conflict"
    if any(p.aperture or p.kind == "unclassified" for p in (old, new, local)):
        return "unverified"
    if set(edits) - {"materials"}:
        return "conflict"
    if remote != ["vertices"] or new.points.shape != old.points.shape:
        return "review"
    # Even sub-nanometre residuals can invert a nearly collinear face.
    if not twin_resize.consistent(old.points.tolist(), new.points.tolist(), old.faces):
        return "deformation"
    delta = new.points - old.points
    error = float(np.linalg.norm(delta, axis=1).max() * 1000)
    row["max_displacement_mm"] = error
    if not np.allclose(delta, delta[0], rtol=0, atol=1e-9):
        spec = rule and twin_resize.describe(old.points.tolist(), new.points.tolist(), old.faces, rule["axes"])
        if not spec:
            return "deformation"
        if error <= tolerance + 1e-8:
            return "within_tolerance"
        row["resize"] = spec
        return "resize"
    if error <= tolerance + 1e-8:
        return "within_tolerance"
    row["translation_m"] = delta[0].tolist()
    return "translate"


def plan(reference, candidate, working, tolerance_mm, locks, facade_depth_mm, render, *,
         parametric=None, dependencies=(), surfaces=None):
    tolerance = recognition.tolerance(tolerance_mm)
    depth = recognition.tolerance(facade_depth_mm)
    if depth > 250:
        raise ValueError("facade depth must not exceed 250 mm")
    systems, search, contacts = {}, "disabled", set()
    if depth:
        _, groups, search = collect(reference, working, tolerance, depth, contacts=contacts)
        systems = {v["reference_id"]: v for v in groups.values()}
    rows = []
    names = reference.keys() | candidate.keys() | working.keys()
    rules = twin_resize.rules({} if parametric is None else parametric, names)
    for name in sorted(names):
        old, new, local = reference.get(name), candidate.get(name), working.get(name)
        row = dict(id=name, source_changes=_changes(old, new), local_changes=_changes(old, local))
        if name in systems:
            row["assembly"] = systems[name]
        protected = name in locks or name in contacts or search == "crowded"
        if name in contacts:
            row["possible_attachment"] = True
        row["action"] = _decide(row, old, new, local, tolerance, protected, rules.get(name))
        if row["action"] == "resize" and rules[name]["uv"] == "auto":
            from dt_ai.geometry.twin_texture import propose
            proposal = propose(old, new, (surfaces or {}).get(name))
            if proposal is None:
                row["action"] = "texture_review"
            else:
                row["texture"] = proposal
                resize = row["resize"]
                proposal["preserved_uv_ratio"] = resize["edge_density_ratio"]
                resize.update(uv="vpm-repeat", edge_density_ratio=[1., 1.])
        rows.append(row)
    # Without a stationary source component a global frame shift is plausible.
    if not any(r["id"] in reference and not set(r["source_changes"]) - {"materials"} for r in rows):
        for row in rows:
            if row["action"] in twin_impact.WRITES:
                row["action"] = "check_frame"
    impact = twin_impact.graph(rows, dependencies, locks | contacts)
    counts = Counter(r["action"] for r in rows)
    unresolved = sum(v for k, v in counts.items() if k not in
                     ("unchanged", "already_current", "preserve", "within_tolerance", "translate", "resize"))
    report = dict(mode="revision", components=rows, counts=dict(counts), unresolved=unresolved,
                  assembly_search=search, tolerance_mm=tolerance,
                  status="review" if unresolved or counts["translate"] or counts["resize"] or search == "crowded" else "within_limits")
    if impact:
        report["graph"] = impact
    return report, _html(rows, counts) if render else ""


def _html(rows, counts):
    body = []
    for row in rows:
        if row["action"] == "unchanged":
            continue
        members = row.get("assembly", {}).get("member_ids", [])
        detail = ""
        if "resize" in row:
            spec = row["resize"]
            low, high = spec["edge_density_ratio"]
            detail = ", ".join(f"{k} {v[-1][0]-v[0][0]:.5g} → {v[-1][1]-v[0][1]:.5g} m"
                               for k, v in spec["axes"].items())
            if "texture" in row:
                data = row["texture"]
                detail += f' · UDIM {data["tile"]} · repeat {min(data["after_px_m"]):.3g} px/m minimum'
            elif row["action"] == "texture_review":
                detail += " · check texture assignment and tile capacity"
            else:
                detail += f" · UV preserved · edge density ×{low:.3g}–{high:.3g}"
        fields = [row["id"], row["action"], ", ".join(row["source_changes"]),
                  ", ".join(row["local_changes"]), ", ".join(members), ", ".join(row.get("depends_on", [])), detail]
        body.append("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in fields) + "</tr>")
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>AGR · Revision</title><style>body{font:16px system-ui;color:#143345;margin:4%}'
            'table{border-collapse:collapse}th,td{padding:.6em;text-align:left;border-bottom:1px solid #ddd}'
            'th{background:#d9f1ec}</style><h1>AGR · Revision</h1>'
            f'<p>{len(rows)} components · {counts["unchanged"]} unchanged · {counts["translate"]} moves · {counts["resize"]} resizes</p>'
            '<p>Advisory only. Review UV stretch, baked lighting and dependent parts before updating a copy.</p>'
            '<table><tr><th>ID</th><th>Action</th><th>Source</th><th>Working</th><th>Members</th><th>Depends on</th><th>Dimensions</th></tr>'
            + "".join(body) + "</table>")
