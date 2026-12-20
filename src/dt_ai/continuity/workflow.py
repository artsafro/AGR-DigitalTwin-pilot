"""One deterministic preview operation per call, resumable across processes and model changes."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

import numpy
import shapely

from dt_ai.continuity import registry, reuse
from dt_ai.continuity.registry import digest
from dt_ai.placement import engine, scene, site


def _hash(value):
    return digest(json.dumps(value, sort_keys=True, allow_nan=False).encode())


def _version():
    return _hash([numpy.__version__, shapely.__version__, *[
        digest(Path(file).read_bytes()) for file in (__file__, registry.__file__, reuse.__file__,
                                                   engine.__file__, scene.__file__, site.__file__)
    ]])


def _marker(run_id, row):
    return (f"AGR preview {run_id}. {row['actor']} completed {row['tool']} "
            f"with SHA256 {row['checksum']}. Next operation {row['following']}. Preview only.")


def _checkpoint(db, root, pins, run_id, actor, args, plan, expected, inspect, run):
    db.row_factory = sqlite3.Row
    db.execute("BEGIN" if inspect else "BEGIN IMMEDIATE")
    if not inspect:
        db.execute("""CREATE TABLE IF NOT EXISTS previews (
        run_id TEXT, tool TEXT, following TEXT, actor TEXT, inputs TEXT, payload BLOB, checksum TEXT,
        PRIMARY KEY (run_id, tool))""")
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='previews'").fetchone()
    rows = db.execute("SELECT * FROM previews WHERE run_id=? ORDER BY rowid", (run_id,)).fetchall() if exists else []
    steps = ["placement"] + (["scene-plan"] if plan is not None else []) + ["done"]
    if len(rows) >= len(steps):
        raise ValueError("unexpected checkpoint count")
    for i, row in enumerate(rows):
        if (row["tool"] != steps[i] or row["following"] != steps[i+1] or json.loads(row["inputs"]) != pins
                or digest(row["payload"]) != row["checksum"]):
            raise ValueError("damaged preview checkpoint")
    before = _marker(run_id, rows[-1]) if rows else None
    next_tool = steps[len(rows)]
    if expected is not None and expected != next_tool:
        raise ValueError(f"expected operation is stale, next is {next_tool}")
    executed = None
    if not inspect and next_tool != "done":
        if next_tool == "placement":
            def calculate():
                return engine.report_json(registry.place(args)).encode()

            if run is None:
                payload = calculate()
            else:
                # Preserve exact point order, seed, surface, library and label assignment.
                payload = run.cached("placement", "site", args, (__file__, site.__file__), calculate, binary=True)
                reasons = scene.stop_reasons(json.loads(payload))
                if reasons:
                    raise scene.PlacementStopped(reasons)
        else:
            # Scene pivots and bottom-face indices always belong to the current passport.
            output = scene.make_plan(json.loads(rows[0]["payload"]), **plan)
            payload = engine.report_json(output).encode()
        executed = next_tool
        next_tool = steps[len(rows)+1]
        db.execute("INSERT INTO previews VALUES (?,?,?,?,?,?,?)",
                   (run_id, executed, next_tool, actor, json.dumps(pins), payload, digest(payload)))
        rows.append(db.execute("SELECT * FROM previews WHERE run_id=? AND tool=?", (run_id, executed)).fetchone())
    if registry.project(root)[3] != pins:
        raise ValueError("project changed while computing preview")
    db.commit()
    history = [{k: r[k] for k in ("tool", "actor", "checksum")} for r in rows]
    data = dict(schema="agr-preview/1", inputs=pins, run_id=run_id, executed=executed,
                next_tool=next_tool, history=history, delivery_passed=False)
    if rows:
        report = json.loads(rows[0]["payload"])
        data.update(totals=report["totals"], status=report["status"], findings=report["findings"])
    return data, before, _marker(run_id, rows[-1]) if executed else None, rows


def advance(job, *, actor, memory=None, expected=None, revision=None, inspect=False, include_result=False, toolbox=None, auto=False):
    """The local receipt is authoritative. Memory can corroborate but never supply executable data."""
    root = Path(job).absolute()
    if root != root.resolve() or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", actor):
        raise ValueError("expected physical job and a model identifier")
    pins, args, plan = registry.load(root)
    version = _version()
    scope = _hash([str(root), root.name])[:24]
    run_id = _hash([scope, pins, version])
    if revision is not None and revision != run_id:
        raise ValueError("stale preview revision")
    path = root / ".agr-preview.sqlite"
    if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1)):
        raise ValueError("unsafe journal")
    if auto and toolbox is None:
        raise ValueError("automatic reuse requires --toolbox")
    # Small previews cost less than opening a shared cache on the pilot workload.
    bypass = auto and len(args["points"]) < 16
    run = reuse.PreviewRun(root, toolbox, version) if toolbox is not None and not inspect and not bypass else None
    target = ":memory:" if inspect and not path.exists() else path
    with closing(sqlite3.connect(target, timeout=10)) as db:
        data, previous, current, rows = _checkpoint(db, root, pins, run_id, actor, args, plan, expected, inspect, run)
    if bypass and data["executed"] == "placement":
        data["toolbox"] = {"placement": "bypass"}
    if run and run.stages:
        data["toolbox"] = {"placement": run.stages[0]["state"]}
        if data["status"] == "pass":
            try:
                run.publish()
            except (ValueError, OSError) as exc:
                data["toolbox"]["save_error"] = str(exc)
    data["version"] = version
    data["handoff"] = {"from": rows[-1]["actor"] if rows else None, "revision": run_id,
                       "expected": data["next_tool"], "mode": "preview_only"}
    if include_result:
        data["results"] = {row["tool"]: json.loads(row["payload"]) for row in rows}
    data["memory"] = {"status": "disabled"}
    if memory:
        method = "AGRPlacement" + ("Plan" if plan is not None else "Only") + version[:12]
        data["memory"] = memory.exchange(scope=scope, actor=actor, previous=previous,
                                         current=current, method=method,
                                         publish=data["next_tool"] == "done" and data.get("status") == "pass")
    return data
