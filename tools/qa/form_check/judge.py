"""Form check v1 - VLM pair judge, rig of #41/#45/#49 (OBSERVE only).

* Two judges: fresh Claude CLI (`claude -p`, Read only, no session persistence) and fresh Codex exec
  (`gpt-6.1-sol`, read-only sandbox, prompt via stdin - the npm shim cuts argv at the first newline, #41 repair 2).
* Each call runs in its own opaque directory holding only `X.png` / `Y.png`; variant names, paths and the truth
  never reach the judge.
* Every pair is shown in both orders (A,B) and (B,A); only order-consistent verdicts are kept, anything else is
  `no_decision` (never a pass, never an error). Unparsed answers are `not_measured`.
* Questions: the #49 equivalence question for every pair, and the 'extra recess' pair question. Never
  "matches the drawing" / "required form" (#47: a better-than question ranks render cleanliness).
* Judges do not measure depth or ~10 cm chamfers (#45: shading draws a niche at any depth; #49: both judges
  call a 0.10 m chamfer `Same`). Depth comes only from the scene detector.

De-biased reference protocol (#2143, arXiv 2606.20364; OBSERVE only, never a gate):
* the judge ALWAYS sees the reference (slide crop or accepted key) next to one candidate render from the slide
  camera: exactly 2 images per call (`MAX_IMAGES_PER_CALL`), never a contact sheet of many views;
* every item is judged in both image orders (reference first / render first); verdicts that differ = `abstain`;
* the judge model family must differ from the builder's (`check_independent`); an unknown builder is an error;
* `rank_pair` ranks an accepted vs a rejected version of one facade against the same reference.

new-case: tools/qa/form_check/judge.py - form check v1 VLM pair judge
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CODEX_MODEL = "gpt-6.1-sol"  # #41 repair 1: the config default is rejected for this account
SPEC = ("Each image shows a building fragment as orthographic views of an untextured grey model, labelled panels: "
        "facade elevations and a plan seen from above. Both images use the same views and the same scale. "
        "White inside the grey wall means an opening.")


def equivalence_prompt(x="X.png", y="Y.png"):
    """#49 question (verbatim apart from the generic SPEC)."""
    return (f"{SPEC}\nTwo renders of a building fragment, made with the same views: render X = file {x}, render Y = "
            f"file {y} (both in the current directory). Ignore differences that come only from mesh triangulation, "
            "shading or rendering noise, and any geometric difference smaller than about 5 cm. Do X and Y show the "
            "same building form (same walls, openings, recesses and corners)? Answer Same, Different or Unsure. "
            'Reply with one line of JSON only, e.g. {"form":"Same"}.')


def recess_prompt(x="X.png", y="Y.png"):
    """'Extra recess' pair question (#41 Q1 / #45 recess family, asked as a comparison, not against a drawing)."""
    return (f"{SPEC}\nTwo renders of a building fragment, made with the same views: render X = file {x}, render Y = "
            f"file {y} (both in the current directory). Ignore differences that come only from mesh triangulation, "
            "shading or rendering noise. Does one render show a recess or niche in a wall (a wall surface set back "
            "from the facade, or a step in the outer wall line) that the other render does not show? Answer X (only "
            "X has it), Y (only Y has it), None or Unsure. Reply with one line of JSON only, e.g. "
            '{"extra_recess":"None"}.')


def reference_prompt(ref="X.png", cand="Y.png"):
    """#2143 'looks wrong' question: one candidate render judged against the reference, never vs another model."""
    return (f"File {ref} is the REFERENCE: the design slide (or accepted key) of one building facade. File {cand} is "
            "a RENDER of a 3D model of that facade, from the same camera and at the same scale (both in the current "
            "directory). Ignore drawing-style differences: dimension and leader lines, hatching, line weight, "
            "labels, lighting, shading, texture noise and the ground drawn below the line. Does the render look "
            "WRONG compared with the reference: wrong colours, a wrong number or spacing of vertical ribs/seams, "
            "missing, extra or moved openings, doors or bands, or wrong proportions? Answer verdict Match (no "
            "visible error) or Wrong or Unsure, and score 0-10 for how faithful the render is to the reference "
            '(10 = identical). Reply with one line of JSON only, e.g. {"verdict":"Match","score":8}.')


QUESTIONS = {"equivalence": (equivalence_prompt, "form"), "recess": (recess_prompt, "extra_recess"),
             "reference": (reference_prompt, None)}
MAX_IMAGES_PER_CALL = 2
VERDICTS = ("Match", "Wrong")
_FAMILIES = (("anthropic", ("claude", "opus", "sonnet", "haiku")), ("openai", ("codex", "gpt", "o3", "o4")),
             ("google", ("gemini",)))


class JudgeError(ValueError):
    """Input the de-biased protocol refuses (no reference, judge == builder, > 2 images); never a pass."""


def model_family(name):
    n = str(name or "").strip().lower()
    for fam, prefixes in _FAMILIES:
        if any(n.startswith(p) for p in prefixes):
            return fam
    raise JudgeError(f"unknown model {name!r}: cannot tell its family")


_RUNNERS = {"anthropic": "claude", "openai": "codex"}   # family -> the CLI run_call can start


def runner_for(judge):
    """CLI that judges for this model, derived from its family (never from the bare label); a family with
    no runner is an error, not a silent fallback to another CLI (review r1 P1-1)."""
    fam = model_family(judge)
    if fam not in _RUNNERS:
        raise JudgeError(f"judge {judge!r}: no runner for the {fam} family (have {sorted(_RUNNERS)})")
    return _RUNNERS[fam]


def check_independent(judge, builder):
    """The judge must be a different model family than the one that built the candidate, and runnable."""
    runner_for(judge)
    if not builder:
        raise JudgeError("builder model unknown: a judge cannot be proven independent")
    if model_family(judge) == model_family(builder):
        raise JudgeError(f"judge {judge!r} is the same model family as builder {builder!r}")


def reference_jobs(items, judge="codex", builder=None):
    """items: [{'id', 'reference', 'candidate'}]. One fresh call per item x order, 2 images each.
    AB: X = reference, Y = candidate; BA: X = candidate, Y = reference."""
    check_independent(judge, builder)
    seen, out = set(), []
    for it in items:
        iid, ref, cand = it.get("id"), it.get("reference"), it.get("candidate")
        if not iid or iid in seen:
            raise JudgeError(f"missing or duplicate item id {iid!r}")
        seen.add(iid)
        if not ref or not Path(ref).is_file():
            raise JudgeError(f"{iid}: reference image required, got {ref!r}")
        if not cand or not Path(cand).is_file():
            raise JudgeError(f"{iid}: candidate image missing: {cand!r}")
        if Path(ref).resolve() == Path(cand).resolve():
            raise JudgeError(f"{iid}: reference and candidate are the same file")
        for order in ("AB", "BA"):
            out.append({"id": uuid.uuid4().hex[:10], "pair": iid, "judge": judge, "question": "reference",
                        "order": order, "imgs": [ref, cand] if order == "AB" else [cand, ref]})
    return out


def parse_reference(parsed):
    """{'verdict', 'score'} with verdict in Match/Wrong/Unsure and a finite score 0..10, else None."""
    if not isinstance(parsed, dict):
        return None
    v, s = parsed.get("verdict"), parsed.get("score")
    if v not in (*VERDICTS, "Unsure") or isinstance(s, bool) or not isinstance(s, (int, float)):
        return None
    if not (s == s and 0 <= s <= 10):        # NaN / inf / out of range
        return None
    return {"verdict": v, "score": float(s)}


def cell_reference(ab, ba):
    """Both orders must give the same Match/Wrong verdict; otherwise 'abstain'. Unparsed = 'not_measured'."""
    if ab is None or ba is None:
        return "not_measured"
    if ab["verdict"] == ba["verdict"] and ab["verdict"] in VERDICTS:
        return {"verdict": ab["verdict"], "score": (ab["score"] + ba["score"]) / 2}
    return "abstain"


def aggregate_reference(records):
    """-> {item: cell}. A duplicated or missing (item, order) is an error, never collapsed."""
    by = {}
    for r in records:
        if r.get("question") != "reference":
            raise JudgeError(f"not a reference record: {r.get('question')!r}")
        o = by.setdefault(r["pair"], {})
        if r["order"] in o:
            raise JudgeError(f"duplicate {r['order']} record for {r['pair']}")
        o[r["order"]] = r["answer"]
    for item, o in by.items():
        if set(o) != {"AB", "BA"}:
            raise JudgeError(f"{item}: needs both orders, got {sorted(o)}")
    return {item: cell_reference(o["AB"], o["BA"]) for item, o in by.items()}


def rank_pair(accepted, rejected):
    """'correct' when the rejected version ranks strictly below the accepted one, 'abstain' when either cell has
    no order-consistent verdict, else 'wrong' (a tie is 'wrong': not ranked below)."""
    if not isinstance(accepted, dict) or not isinstance(rejected, dict):
        return "abstain"
    rk = lambda c: (c["verdict"] == "Match", c["score"])  # noqa: E731
    return "correct" if rk(accepted) > rk(rejected) else "wrong"


def calibration_summary(outcomes):
    """outcomes: list of rank_pair results. passed only when EVERY pair is correct (abstain is not a pass)."""
    n = len(outcomes)
    bad = [o for o in outcomes if o not in ("correct", "wrong", "abstain")]
    if bad:
        raise JudgeError(f"unknown outcomes {bad}")
    c, w, a = (outcomes.count(k) for k in ("correct", "wrong", "abstain"))
    return {"pairs": n, "correct": c, "wrong": w, "abstain": a,
            "accuracy_decided": (c / (c + w)) if c + w else None, "accuracy_all": (c / n) if n else None,
            "abstain_rate": (a / n) if n else None, "passed": bool(n) and c == n}


def parse(stdout):
    for s in reversed(re.findall(r"\{[^{}]*\}", stdout or "")):
        try:
            return json.loads(s)
        except ValueError:
            continue
    return None


def cell_equivalence(ab, ba):
    if ab is None or ba is None:
        return "not_measured"
    if ab == ba and ab in ("Same", "Different"):
        return ab
    return "no_decision"


def cell_recess(ab, ba):
    """AB shows X=A, Y=B; BA shows X=B, Y=A. Returns 'A' / 'B' (which one has the extra recess), 'None',
    'no_decision' or 'not_measured'."""
    if ab is None or ba is None:
        return "not_measured"
    m_ab = {"X": "A", "Y": "B", "None": "None"}.get(ab)
    m_ba = {"X": "B", "Y": "A", "None": "None"}.get(ba)
    return m_ab if m_ab is not None and m_ab == m_ba else "no_decision"


def jobs(pairs, judges=("claude", "codex"), questions=("equivalence", "recess")):
    """pairs: [{'id', 'a_png', 'b_png'}]. One fresh call per judge x question x order."""
    out = []
    for p in pairs:
        for j in judges:
            for q in questions:
                for order in ("AB", "BA"):
                    imgs = [p["a_png"], p["b_png"]] if order == "AB" else [p["b_png"], p["a_png"]]
                    out.append({"id": uuid.uuid4().hex[:10], "pair": p["id"], "judge": j, "question": q,
                                "order": order, "imgs": imgs})
    return out


def claude_envelope(stdout):
    """(text, usage, models) of `claude -p --output-format json` output. Anything that is not a result envelope
    (an older CLI, a bare JSON answer) is returned as the text, with no usage."""
    try:
        env = json.loads(stdout)
    except ValueError:
        return stdout, None, None
    if not isinstance(env, dict) or env.get("type") != "result":
        return stdout, None, None
    text, model_usage = env.get("result"), env.get("modelUsage")
    return (text if isinstance(text, str) else "", env.get("usage"),
            sorted(model_usage) if isinstance(model_usage, dict) else None)


def run_call(job, calls_dir, scratch_dir, timeout=420):
    calls_dir, scratch_dir = Path(calls_dir), Path(scratch_dir)
    if len(job["imgs"]) > MAX_IMAGES_PER_CALL:
        raise JudgeError(f"{len(job['imgs'])} images in one call; the protocol allows {MAX_IMAGES_PER_CALL}")
    cli = runner_for(job["judge"])
    out = calls_dir / f"{job['id']}.json"
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    d = scratch_dir / job["id"]
    d.mkdir(parents=True, exist_ok=True)
    for name, src in zip(("X.png", "Y.png"), job["imgs"]):
        shutil.copyfile(src, d / name)
    if job["question"] == "reference":       # the reference is X in AB and Y in BA (order swap)
        prompt = reference_prompt(*(("X.png", "Y.png") if job["order"] == "AB" else ("Y.png", "X.png")))
    else:
        prompt = QUESTIONS[job["question"]][0]()
    if cli == "claude":
        cmd = [shutil.which("claude"), "-p", prompt, "--allowedTools", "Read", "--no-session-persistence",
               "--strict-mcp-config", "--output-format", "json"]
        stdin, inp = subprocess.DEVNULL, None
    else:
        cmd = [shutil.which("codex"), "exec", "-m", CODEX_MODEL, "--skip-git-repo-check", "--ephemeral", "-s",
               "read-only", "-C", str(d), "-i", str(d / "X.png"), "-i", str(d / "Y.png"), "-"]
        stdin, inp = None, prompt
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, input=inp, stdin=stdin)
        stdout, stderr, rc = p.stdout, p.stderr[-2000:], p.returncode
    except subprocess.TimeoutExpired:
        stdout, stderr, rc = "", "TIMEOUT", -9
    usage = models = None
    if cli == "claude":                              # harness audit 2026-12-07 F6: the answer is the envelope's
        stdout, usage, models = claude_envelope(stdout)   # `result`; usage by billing class, model ids
    parsed = parse(stdout)
    if job["question"] == "reference":
        answer = parse_reference(parsed)
    else:
        answer = (parsed or {}).get(QUESTIONS[job["question"]][1])
    tok = re.search(r"tokens used\s*\n\s*([\d\s,]+?)\s*(?:\n|$)", f"{stdout}\n{stderr}")
    rec = {**job, "prompt": prompt, "rc": rc, "wall_s": round(time.time() - t0, 1), "stdout": stdout[-3000:],
           "stderr": stderr, "parsed": parsed, "answer": answer,
           "tokens": int(re.sub(r"\D", "", tok.group(1))) if tok and re.sub(r"\D", "", tok.group(1)) else None,
           "usage": usage, "models": models}
    out.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    return rec


def run(jobs_list, calls_dir, scratch_dir, workers=4):
    Path(calls_dir).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(lambda j: run_call(j, calls_dir, scratch_dir), jobs_list))


def aggregate(records):
    """-> {pair: {judge: {'equivalence': cell, 'recess': cell}}, plus 'consensus' per question}."""
    by = {}
    for r in records:
        by.setdefault(r["pair"], {}).setdefault(r["judge"], {}).setdefault(r["question"], {})[r["order"]] = r["answer"]
    res = {}
    for pair, judges in by.items():
        res[pair] = {}
        for j, qs in judges.items():
            res[pair][j] = {q: (cell_equivalence if q == "equivalence" else cell_recess)(o.get("AB"), o.get("BA"))
                            for q, o in qs.items()}
        asked = {q for j in judges for q in res[pair][j]}
        for q in ("equivalence", "recess"):
            if q not in asked:
                continue
            cells = [res[pair][j].get(q) for j in judges]
            dec = [c for c in cells if c not in (None, "no_decision", "not_measured")]
            res[pair].setdefault("consensus", {})[q] = (dec[0] if dec and len(set(dec)) == 1 and len(dec) == len(cells)
                                                        else "split" if len(set(dec)) > 1 else "no_decision")
    return res
