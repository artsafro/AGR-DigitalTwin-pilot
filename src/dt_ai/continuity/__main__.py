"""Run an isolated placement preview or suggest agent tools for a scenario stage."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from adapters.max.agr_tools.passport_core import PassportError
from dt_ai.continuity.memory import Mnemos
from dt_ai.continuity.registry import local, suggest
from dt_ai.continuity.workflow import advance


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("--actor", default="local")
    p.add_argument("--suggest", nargs=2, metavar=("SCENARIO", "STAGE"))
    p.add_argument("--bindings", help="Job-relative JSON of command arguments for --suggest")
    p.add_argument("--inspect", action="store_true", help="Return progress without executing a step")
    p.add_argument("--revision", help="Refuse stale handoffs, even at the same stage")
    p.add_argument("--expect", choices=["placement", "scene-plan", "done"])
    p.add_argument("--result", action="store_true", help="Include deterministic artifacts")
    p.add_argument("--auto", action="store_true", help="bypass placement cache below 16 points")
    p.add_argument("--toolbox", type=Path, help="trusted local placement cache")
    p.add_argument("--mnemos", type=Path, help="Absolute path to the optional local Mnemos executable")
    p.add_argument("--store", type=Path)
    p.add_argument("--share-methods", action="store_true", help="Share fixed method markers in this store")
    a = p.parse_args(argv)
    if bool(a.mnemos) != bool(a.store) or (a.share_methods and not a.mnemos):
        p.error("supply both --mnemos and --store for memory")
    if a.bindings and not a.suggest:
        p.error("--bindings requires --suggest")
    try:
        root = a.job.absolute()
        if a.suggest:
            from jsonschema import ValidationError
            bindings = json.loads(local(root, a.bindings).read_bytes()) if a.bindings else {}
            try:
                result = suggest(root, *a.suggest, bindings)
            except ValidationError as exc:
                raise ValueError(exc.message) from exc
        else:
            memory = Mnemos(a.mnemos, a.store.resolve(), a.share_methods) if a.mnemos else None
            result = advance(root, actor=a.actor, memory=memory, expected=a.expect, revision=a.revision, inspect=a.inspect,
                             include_result=a.result, toolbox=a.toolbox, auto=a.auto)
        print(json.dumps(result, allow_nan=False, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RuntimeError, PassportError, sqlite3.Error) as exc:
        print(json.dumps(dict(status="refused", reason=str(exc))), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
