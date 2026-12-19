"""Run independent synthetic Studio jobs with a private export process and a separate reader."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import nullcontext
import json
from pathlib import Path
import sqlite3
import time

from adapters.max.agr_tools.passport_core import PassportError
from dt_ai.continuity import studio
from dt_ai.continuity.performance import summarize
from dt_ai.continuity.session import BlenderSession
from dt_ai.continuity.strategy import MODES
from dt_ai.core.io import write_json


async def run(jobs, output, *, blender, toolbox=None, auto=False, isolated=False, actor="batch",
              strategy=None):
    roots = [Path(p).absolute() for p in jobs]
    target = Path(output).absolute()
    if strategy is not None and strategy not in MODES:
        raise ValueError("unknown facade strategy")
    if not roots or not blender or ((auto or strategy) and not toolbox):
        raise ValueError("expected Blender and at least one job, automatic mode requires a toolbox")
    if (target.resolve() != target or target.exists() or len({p.name.casefold() for p in roots}) != len(roots)
            or any(p.resolve() != p or target.is_relative_to(p) or p.is_relative_to(target) for p in roots)):
        raise ValueError("expected distinct job names and a separate unused output directory")
    if toolbox is not None:
        store = Path(toolbox).absolute()
        if store.resolve() != store or any(store.is_relative_to(p) or p.is_relative_to(store)
                                          for p in [target, *roots]):
            raise ValueError("expected a separate physical toolbox")
    started = time.perf_counter()
    results = []
    manager = nullcontext() if isolated else BlenderSession(studio.ROOT, blender, target/"logs")
    target.mkdir(parents=True)
    with manager as session:
        for job in roots:
            start = len(session.calls) if session else 0
            result = await studio.coordinate(job, target/"jobs"/job.name, actor=actor, blender=blender,
                                             toolbox=toolbox, auto=auto, session=session, strategy=strategy)
            if session:
                result["blender_calls"] = session.calls[start:]
            results.append(result)
            write_json(target/"records"/f"{job.name}.json", result)
    report = dict(mode="isolated" if isolated else "persistent", jobs=[p.name for p in roots],
                  seconds=time.perf_counter()-started, performance=summarize(results),
                  delivery_passed=False)
    if strategy:
        report["strategies"] = [r["toolbox"]["policy"]["strategy"] for r in results]
    if session:
        report.update(starts=session.starts, calls=len(session.calls))
    write_json(target/"batch.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("jobs", nargs="+", type=Path)
    parser.add_argument("--blender", required=True)
    parser.add_argument("--toolbox", type=Path)
    parser.add_argument("--strategy", choices=MODES, help="facade geometry selection, implies --auto")
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--isolated", action="store_true", help="launch Blender afresh per operation")
    parser.add_argument("--actor", default="batch")
    args = parser.parse_args()
    try:
        print(json.dumps(asyncio.run(run(**vars(args))), indent=2))
    except (ValueError, RuntimeError, KeyError, TypeError, OSError, sqlite3.Error, PassportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
