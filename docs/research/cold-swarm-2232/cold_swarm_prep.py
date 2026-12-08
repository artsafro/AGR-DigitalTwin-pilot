"""Cold-run swarm prep (#2232): five delivered OKS objects - frozen keys, builder sources, prompts, User Proxy.

new-case: docs/research/cold-swarm-2232/cold_swarm_prep.py - evaluator-side prep of cold OKS runs (key / builder
split of #2001) for several delivered objects at once.

Evaluator only: nothing is built. Keys live outside every clone (KEY_ROOT on Google Drive); the builder gets only
RUN_ROOT/<obj>/{sources, builder-prompt.md, proxy}. The User Proxy is tools/trainer/user_proxy.py (#2066/#2072):
its pack is built by tools/trainer/trainer.proxy_pack from an accepted-key record written by this script from the
key's own fingerprint, and is refused when an answer names the key path, file name or hash.
Builder and evaluator output trees must be disjoint. Existing extracted FBX, stale-key and proxy outputs are
reused read-only only when their generated payload still matches; otherwise supply a fresh output root.

    uv run python docs/research/cold-swarm-2232/cold_swarm_prep.py all [--only OBJ ...]
    uv run python docs/research/cold-swarm-2232/cold_swarm_prep.py freeze|evaluate|proxy|prompt|leakcheck [--only OBJ]

Blender 4.4 headless runs the #2001 scorer's fingerprint / perturb modes; `dt qa xview` and `agr validate` give the
key's xView and V-check reports. Every step fails closed: a copy whose hash differs from its origin, a key folder
that does not verify, a leaking prompt / proxy file or a dry question that is not answered as expected exits 1.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import ntpath
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath

REPO = Path(__file__).resolve().parents[3]
KEY_ROOT = Path("G:/Мой диск/AGR-evidence/cold-swarm-20261203")
SCRATCH_ROOT = Path("C:/x")  # Legacy launch defaults; not a source of durable inputs.
RUN_ROOT = SCRATCH_ROOT / "cold-swarm"
WORK = SCRATCH_ROOT / "ev_2232"
BLENDER = "C:/Program Files/Blender Foundation/Blender 4.4/blender.exe"
SCORER = REPO / "docs/research/cold-oks-sokolniki-2001/cold_oks_score.py"
DESK = "C:/Users/artsafro/Desktop/!3D viz"
BACKUP = "B:/Backup/Desktop/!3D viz"

# Object -> delivered NPM (the key) + Revit FBX sources. Paths are relative to `project`.
OBJECTS = {
    "skolkovo": {
        "title": "Инженерный центр ПАО Сбербанк, ЦОД02 (Сколково)",
        "project": f"{DESK}/NTR/14_Skolkovo",
        "key": "pravki_15.09/tim/blender/0809_BolshoyBulvar_64.zip",
        "key_why": "Artem's `for ai/README.md`: delivered NPM = pravki_15.09/tim/blender/0809_BolshoyBulvar_64.zip "
                   "(final 2026-09-18, LP checked byte by byte against the zip)",
        "sources": [
            "for ai/01_source/01_initial_2026-05-26/СК_ИЦ_ЦОД02_П_АР_3DView(Navisworks)forAGR(fbx).fbx",
            "for ai/01_source/02_pravki_2026-09-15/fbx/СК_ИЦ_ЦОД02_П_АР_Ф-3DView.fbx",
            "for ai/01_source/02_pravki_2026-09-15/fbx/СК_ИЦ_ЦОД02_молниеотводы.fbx",
            "for ai/01_source/02_pravki_2026-09-15/fbx/генплан - забор и ограждение.fbx",
            "for ai/01_source/02_pravki_2026-09-15/Изменение фасадов.pdf",
            "for ai/02_album/20226-АГК_Инженерный центр ПАО Сбербанк.pdf",
        ],
        "aliases": ["for ai/03_LP", "for ai/04_HP", "pravki_15.09/tim", "pravki_15.09/LP", "itog", "LP", "maps"],
        "contamination": ["Сколково / Skolkovo / ЦОД02",
                          "docs/research/ucx-etalon-analysis.md", "docs/domain/areas/ucx.md (etalon readbacks)"],
    },
    "ogorodniy": {
        "title": "Школа на 325 мест, Огородный проезд, зу 4/3 (ОГ ШК325)",
        "project": f"{DESK}/!Weltbau/7_Ogorodniy",
        "key": "npm_vpm/НПМ, ВПМ/Огородный зу 4_3, ХЛБ Результат 1.10.2026/blender/0305_OgorodnyjProezd_ZU_4_3.zip",
        "key_why": "result folder «Результат 1.10.2026»: of its three NPM zips this one has both members from the "
                   "same final export (2026-11-05 09:02); the nested blender zip (2026-10-16) and the Max zip "
                   "(Ground 11-05, building 10-16) are older or mixed",
        "sources": [
            "ОГ_ШК325_АР_(м)_R22_rumyantsev-a-3Dвид-{3D-rumyantsev-a}.fbx",
            "АГР, НПМ, ВПМ СОШ325 Огородный СОШ 325.pptx",
        ],
        "aliases": ["npm_vpm", "viz"],
        "contamination": ["Огородный / ШК325 / СОШ325"],
    },
    "butovskaya": {
        "title": "Школа на 1000 мест, ул. Большая Бутовская вл. 9 (СОШ1000), фасад вариант 3",
        "project": f"{DESK}/!Weltbau/6_Butovskaya",
        "key": "NPM/November_pravki/blender2/0711_BolshayaButovskaya_Vl_9.zip",
        "key_why": "latest NPM of the November corrections (blender2, 2026-11-16 11:02); the BLENDER zip "
                   "(2026-11-12) is the earlier export of the same corrections",
        "sources": [
            "v3/БУТОВСКАЯ_СОШ1000_АР_Ф_В3_11.09.2026.fbx",
            "v3/БУТОВСКАЯ_СОШ1000_АР_Ф_В3_11-09-2026-fbx.dwg",
        ],
        "aliases": ["NPM", "viz"],
        "contamination": ["Бутовская / Butovskaya / СОШ1000 / butovskaya-sosh1000", "jobs/butovskaya-sosh1000/"],
    },
    "cod22": {
        "title": "ЦОД 20207, Тупик Складочный, зу 5/1",
        "project": f"{DESK}/NTR/22_COD",
        "key": "maps/low/blender/0309_Tup_Skladochnyj_ZU_5_1.zip",
        "key_why": "latest NPM (maps/low/blender, 2026-08-10 19:51); the maps/low Max zip (19:50) and the "
                   "«Промежуточный результат» zip (2026-08-03) are earlier",
        "sources": [
            "Исходные данные/001 - Исходные данные/3D модели/20207_АГР_ВПМ-НПМ.fbx",
            "Исходные данные/001 - Исходные данные/3D модели/260521/20207_АГР_ВПМ-НПМ_260521.fbx",
            "Исходные данные/001 - Исходные данные/Альбом/Альбом АГР_260522.pptx",
            "Исходные данные/001 - Исходные данные/Альбом/20207_ЦОД_свет_задание.pdf",
        ],
        "aliases": ["maps", "Промежуточный результат (2)"],
        "contamination": ["ЦОД 20207 / COD-20207", "jobs/COD-20207/"],
    },
    "olimp": {
        "title": "ФОК, Олимпийский пр-т вл. 16 стр. 4",
        "project": f"{DESK}/Dima_Andrew",
        "key": "blender/0105_OlimpijskijPrKt_Vld_16_Str_4.zip",
        "key_why": "AGR-checker (blender) export of the delivered NPM, 2026-09-26, same pattern as Skolkovo's "
                   "delivered zip; the root Max zip of the same day is the pre-checker export",
        "sources": [
            "ZЦИМ01_Олимпийский02_ФОК02_АГР02_FBX.fbx",
            "АР.2_ Фасады_29.07.2026.pdf",
            "АГР_Презентация_промежуточная13.07.2026 (2).pptx",
        ],
        "aliases": ["blender", "vlad", "maps", "maps_npm", "0105_OlimpijskijPrKt_Vld_16_Str_4.zip",
                    "0105_OlimpijskijPrKt_Vld_16_Str_4_01.fbx"],
        "contamination": ["Олимпийский / ФОК02"],
    },
}

# Named in the card, replaced by the rule "swap only if the Revit FBX source or the accepted NPM is missing".
SWAPPED = {
    "KPP1": "no Revit FBX: sources are 3 DWG sheets + PPTX (`jobs/KPP1/sources.json`), the RVT was never exported",
    "AC08": "no Revit FBX (DWG + PPTX + a 39 KB derived geometry FBX) and no accepted NPM (etalon `tec26-ac08` "
            "is `incomplete`, v007/v010 verdicts not bound)",
    "Mashi": "the only model next to the delivered NPM (`28_Mashi_Parivaevoy/scene.fbx`) is a 3ds Max 2024 FBX, "
             "no Revit export found on C:, B: or G:",
    "Vatutino": "no OKS delivery: Vatutino deliveries are Ground v015, MAF and Flora (`jobs/VATUTINO-SITE/`)",
}

STOP_TOPICS = ("layer-split, source-authority, parts-list, lines-sheet, local-cuts, openings, modelling-plan, "
               "roof, finish-zoning, atlas-layout, windows, curtain-walls, delivery-contacts, scope, acceptance")

DRY = {  # one answerable and one abstain question per object
    "answered": "What address code / district code should the package name use?",
    "unresolved": "Should the curtain walls be modelled as geometry or shown as texture?",
}


def sha256(p: Path, *, suffix: bytes = b"") -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    h.update(suffix)
    return h.hexdigest()


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def trainer():
    sys.path.insert(0, str(REPO / "tools/trainer"))
    import trainer as t  # noqa: PLC0415
    return t


def scorer():
    return _load_module("cold_oks_score", SCORER)


def paths(obj):
    o = OBJECTS[obj]
    key_src = Path(o["project"]) / o["key"]
    kd = KEY_ROOT / obj / "key"
    return {"key_src": key_src, "key_dir": kd, "key": kd / key_src.name, "ev": KEY_ROOT / obj / "evaluator",
            "run": RUN_ROOT / obj, "sources": RUN_ROOT / obj / "sources", "work": WORK / obj}


def write_sums(folder: Path, names) -> Path:
    lines = [f"{sha256(folder / n)} *{n}" for n in sorted(names)]
    out = folder / "SHA256SUMS.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def copy_verified(src: Path, dst: Path) -> str:
    """Copy src -> dst (never onto itself) and prove the copy hash equals the origin hash."""
    if not src.is_file():
        raise SystemExit(f"missing origin: {src}")
    if dst.exists() and dst.resolve() == src.resolve():
        raise SystemExit(f"copy target is the origin: {dst}")
    want = sha256(src)
    if not (dst.is_file() and sha256(dst) == want):
        dst.parent.mkdir(parents=True, exist_ok=True)
        part = dst.with_name(dst.name + ".partial")
        shutil.copyfile(src, part)
        part.replace(dst)
    got = sha256(dst)
    if got != want:
        raise SystemExit(f"copy differs from origin: {dst}")
    return got


# ----------------------------------------------------------------------------- freeze
def freeze(obj):
    p, o = paths(obj), OBJECTS[obj]
    names = [Path(s).name for s in o["sources"]]
    if len(set(names)) != len(names):
        raise SystemExit(f"{obj}: duplicate source file names {names}")
    key_sha = copy_verified(p["key_src"], p["key"])
    extra = [f for f in p["key_dir"].iterdir() if f.is_file() and f.name not in (p["key"].name, "SHA256SUMS.txt")]
    if extra:
        raise SystemExit(f"{obj}: unexpected files in the key folder: {[f.name for f in extra]}")
    write_sums(p["key_dir"], [p["key"].name])
    src = {}
    for rel in o["sources"]:
        src[Path(rel).name] = copy_verified(Path(o["project"]) / rel, p["sources"] / Path(rel).name)
    write_sums(p["sources"], list(src))
    p["ev"].mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p["key"]) as z:
        members = [i.filename for i in z.infolist()]
    prov = {"object": obj, "title": o["title"], "key_origin": str(p["key_src"]), "key_sha256": key_sha,
            "key_members": members, "key_why": o["key_why"],
            "sources": {n: {"origin": str(Path(o["project"]) / r), "sha256": src[n]}
                        for n, r in zip(names, o["sources"])}}
    (p["ev"] / "PROVENANCE.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{obj}: key {p['key'].name} {key_sha[:12]}, {len(src)} sources")
    return prov


# ----------------------------------------------------------------------------- evaluate (key controls)
def _run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", **kw)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def _blender(*args):
    code, out = _run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(SCORER), "--",
                      *args], timeout=1800)
    if code:
        raise SystemExit(f"blender {args[0]} failed ({code}): {out[-800:]}")


def _xview(fbx: Path, out: Path):
    code, txt = _run(["uv", "run", "dt", "qa", "xview", str(fbx), "--out", str(out), "--profile", "NPM"],
                     cwd=REPO, timeout=1800)
    if not out.is_file():
        raise SystemExit(f"xview failed ({code}): {txt[-800:]}")


def _validate(zip_path: Path, out: Path):
    r = subprocess.run(["uv", "run", "agr", "validate", "--profile", "npm", "--scene", "--json", str(zip_path)], cwd=REPO,
                       capture_output=True, encoding="utf-8", errors="replace", timeout=1800)
    try:
        report = json.loads(r.stdout)
    except ValueError:
        raise SystemExit(f"agr validate gave no JSON ({r.returncode}): {(r.stdout + r.stderr)[-800:]}") from None
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return r.returncode


def _key_fbx_target(obj, archive, work):
    # Match the scorer's first FBX selection; use the same target for preflight and extraction.
    member = next((n for n in archive.namelist() if n.lower().endswith(".fbx")), None)
    if member is None:
        raise SystemExit(f"{obj}: key has no FBX member")
    parts = member.split("/")
    is_reserved = getattr(ntpath, "isreserved", lambda part: PureWindowsPath(part).is_reserved())
    if (any(not part or part in (".", "..") or part.endswith((" ", "."))
            or is_reserved(part)
            or any(c in '\\:<>"|?*' or ord(c) < 32 for c in part) for part in parts)
            or parts[0].lower() in {"npm_shift20.fbx", "stale-key"}):
        raise SystemExit(f"{obj}: unsupported FBX extraction path: {member}")
    target = work.joinpath(*parts)
    for parent in (work, *(work.joinpath(*parts[:i]) for i in range(1, len(parts)))):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            break
        if not _plain(info, stat.S_ISDIR):
            raise SystemExit(f"{obj}: extraction parent is not a plain directory: {parent}")
    return member, target


def _reuse_key_fbx(obj, archive, member, target):
    try:
        info = target.lstat()
    except FileNotFoundError:
        return False
    if _plain(info, stat.S_ISREG) and info.st_size == archive.getinfo(member).file_size:
        with archive.open(member) as expected, target.open("rb") as actual:
            for block in iter(lambda: expected.read(1 << 20), b""):
                if actual.read(len(block)) != block:
                    break
            else:
                if not actual.read(1):
                    return True
    raise SystemExit(f"{obj}: extraction target already exists: {target}; use a fresh output root")


def evaluate(obj):
    p, c = paths(obj), scorer()
    kc = c.keycheck(p["key_dir"])
    if not kc["ok"]:
        raise SystemExit(f"{obj}: key does not verify: {kc['problems']}")
    ev, w = p["ev"], p["work"]
    with zipfile.ZipFile(p["key"]) as z:
        member, target = _key_fbx_target(obj, z, w)
        if not _reuse_key_fbx(obj, z, member, target):
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with z.open(member) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
            except FileExistsError:
                raise SystemExit(f"{obj}: extraction target already exists: {target}; use a fresh output root") from None
    fp, xv, vk = ev / "fp_key_npm.json", ev / "xv_key_npm.json", ev / "validate_key.json"
    _blender("fingerprint", str(p["key"]), str(fp))
    _xview(target, xv)
    vcode = _validate(p["key"], vk)
    st5 = {"fingerprint": str(fp), "key_file": p["key"].name, "xview": str(xv)}
    key_set = {"stages": {"5": st5, "6": {"validate": str(vk)}}}
    (ev / "key_set.json").write_text(json.dumps(key_set | {"score_stops": True}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    ks_ctl = key_set | {"score_stops": False}
    cand_key = {"run": {"control": "C1 key itself"},
                "stages": {"5": {"fingerprint": str(fp), "xview": str(xv)}, "6": {"validate": str(vk)}}}
    # C3: the key moved +0.20 m in X must fail; C6: the key folder with an edited zip must score 0 (stale)
    shifted, fp_s = w / "npm_shift20.fbx", ev / "fp_npm_shift20.json"
    _blender("perturb", str(p["key"]), str(shifted), "shift", "0.2", "0", "0")
    _blender("fingerprint", str(shifted), str(fp_s))
    cand_shift = {"run": {"control": "C3 shift"}, "stages": {"5": {"fingerprint": str(fp_s), "xview": str(xv)}}}
    stale = w / "stale-key"
    if not _reuse_output(obj, "evaluate", p, stale):
        shutil.copytree(p["key_dir"], stale)
        with open(stale / p["key"].name, "ab") as f:
            f.write(b"\0")
    res = {"C1": c.score(p["key_dir"], ks_ctl, cand_key, run_dir=w),
           "C3": c.score(p["key_dir"], ks_ctl, cand_shift, run_dir=w),
           "C6": c.score(stale, ks_ctl, cand_key, run_dir=w)}
    want = {"C1": lambda r: r["passes"] == 2 and r["first_failing_stage"] is None,
            "C3": lambda r: r["passes"] == 0 and str(r["first_failing_stage"]).startswith("5"),
            "C6": lambda r: r["passes"] == 0 and r["first_failing_stage"] == "key_stale"}
    summary = {}
    for tag, r in res.items():
        (ev / f"score_{tag}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        s5 = next((x for x in r["stages"] if x["id"] == "5"), {})
        summary[tag] = {"passes": r["passes"], "first_failing_stage": r["first_failing_stage"], "ok": want[tag](r),
                        "stage5": {x["check"]: x["value"] for x in s5.get("checks", [])}}
    kfp = json.loads(fp.read_text(encoding="utf-8"))
    summary["key"] = {"member": member, "objects": len(kfp["objects"]), "faces": len(kfp["faces"]),
                      "tris": sum(o["tris"] for o in kfp["objects"]), "validate_exit": vcode,
                      "validate_stages": c.validate_status(json.loads(vk.read_text(encoding="utf-8")))}
    (ev / "controls_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    bad = [t for t in ("C1", "C3", "C6") if not summary[t]["ok"]]
    print(f"{obj}: " + ", ".join(f"{t} passes={summary[t]['passes']} first={summary[t]['first_failing_stage']}"
                                 for t in ("C1", "C3", "C6")))
    if bad:
        raise SystemExit(f"{obj}: key controls not as expected: {bad}")
    return summary


# ----------------------------------------------------------------------------- user proxy
def accepted_record(obj) -> tuple[str, list[dict]]:
    """Facts read from the frozen key (its zip listing + fingerprint) -> (record text, proxy answers quoting it)."""
    p = paths(obj)
    fp = json.loads((p["ev"] / "fp_key_npm.json").read_text(encoding="utf-8"))
    with zipfile.ZipFile(p["key"]) as z:
        members = [n for n in z.namelist() if n.lower().endswith(".fbx")]
    code = p["key"].stem
    mats = sorted({m for o in fp["objects"] for m in o["materials"]})
    xs, ys, zs = ([v[i] for f in fp["faces"] for v in f["v"]] for i in range(3))
    tris = sum(o["tris"] for o in fp["objects"])
    facts = {
        "code": f"Object code for the package name: {code}.",
        "scope": "The delivered NPM package contains these models: " + ", ".join(members) + ".",
        "materials": f"The delivered building model uses {len(mats)} materials: " + ", ".join(mats) + ".",
        "budget": f"The delivered building model has {tris} triangles in {len(fp['objects'])} mesh objects.",
        "size": f"Delivered building overall size: {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x "
                f"{max(zs) - min(zs):.1f} m (X x Y x Z).",
    }
    match = {
        "code": [["address", "code"], ["district", "code"], ["package", "name"], ["object", "code"]],
        "scope": [["ground", "scope"], ["ground", "package"], ["ground", "deliver*"], ["package", "contain*"],
                  ["scope", "deliver*"]],
        "materials": [["finish*", "zoning"], ["material*", "id*"], ["finish*", "material*"],
                      ["how", "many", "material*"]],
        "budget": [["triangle*", "budget"], ["poly*", "budget"], ["triangle*", "count"], ["tris", "budget"]],
        "size": [["overall", "size"], ["building", "dimension*"], ["building", "height"], ["unit*", "scale"]],
    }
    cls = {"code": "missing_source_data", "scope": "customer_decision", "materials": "customer_decision",
           "budget": "customer_decision", "size": "missing_source_data"}
    answers = [{"id": f"{obj}-{k}", "match": match[k], "answer": v, "source": f"delivered NPM package of {obj}",
                "source_kind": "delivery_key", "stop_class": cls[k]} for k, v in facts.items()]
    return "\n".join(facts.values()) + "\n", answers


def etalon(obj, record="", answers=()):
    """The pseudo-etalon trainer.proxy_pack / scan_tokens expect: key path + hash + every alias of the key."""
    p, o = paths(obj), OBJECTS[obj]
    # scan_tokens also adds each alias's bare NAME, so only aliases with specific names go here (a generic
    # folder name such as `blender` or `evaluator` would flag every prompt); the rest are full-path tokens.
    aliases = [{"path": str(p["key_src"])}, {"path": KEY_ROOT.as_posix()}, {"path": o["project"]}]
    return {"id": f"cold-swarm-{obj}", "key": {"path": p["key"].as_posix(), "sha256": sha256(p["key"]),
                                               "accepted": record},
            "key_aliases": aliases, "proxy_answers": list(answers)}


def _both(path) -> set[str]:
    s = str(path).replace("\\", "/").lower()
    return {s, s.replace("/", "\\")}


def leak_tokens(obj):
    """Lower-case strings no builder-side file may contain: key path / file / hash, key folder, evaluator folder,
    the delivered-project folder and every folder in it that holds a copy of the delivered outputs."""
    p, o = paths(obj), OBJECTS[obj]
    extra = {"cold-swarm-20261203", "ev_2232"} | _both(p["key_dir"]) | _both(p["ev"]) | _both(WORK)
    for a in o["aliases"]:
        extra |= _both(Path(o["project"]) / a)
    return sorted(set(trainer().scan_tokens(etalon(obj))) | extra)


def proxy(obj):
    t, p = trainer(), paths(obj)
    record, answers = accepted_record(obj)
    e = etalon(obj, record, answers)
    d = p["run"] / "proxy"
    if not _reuse_output(obj, "proxy", p, d, proxy=(t, e)):
        t.install_proxy(p["run"], e)  # exclusive directory; refuses leaking / invented answers
    (p["ev"] / "proxy-record.txt").write_text(record, encoding="utf-8")
    shutil.copyfile(d / "pack.json", p["ev"] / "proxy-pack.json")
    dry, toks = {}, leak_tokens(obj)
    with tempfile.TemporaryDirectory(prefix="proxy-dry-", dir=p["ev"]) as tmp:
        log = (Path(tmp) / "log.jsonl").resolve()
        for want, q in DRY.items():
            code, out = _run([sys.executable, str(d / "ask.py"), q, "--log", str(log)],
                             cwd=str(p["run"]), timeout=60)
            got = "answered" if out.startswith("ANSWER") else "unresolved" if out.startswith("UNRESOLVED") else "error"
            leaks = [x for x in toks if x in out.lower()]
            dry[want] = {"question": q, "exit": code, "verdict": got, "output": out.strip(), "leaks": leaks}
            if code or got != want or leaks:
                raise SystemExit(f"{obj}: dry question {want!r} gave {got} exit {code} leaks {leaks}: {out}")
        shutil.copyfile(log, p["ev"] / "proxy-dry-log.jsonl")
    (p["ev"] / "proxy-dry.json").write_text(json.dumps(dry, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{obj}: proxy {len(answers)} answers; dry answered + unresolved ok")
    return dry


# ----------------------------------------------------------------------------- builder prompt
def prompt_text(obj) -> str:
    p, o = paths(obj), OBJECTS[obj]
    run, src = p["run"].as_posix(), p["sources"].as_posix()
    scratch = SCRATCH_ROOT.as_posix().rstrip("/") + "/"
    ask = (p["run"] / "proxy" / "ask.py").as_posix()
    rows = "\n".join(f"| `{Path(r).name}` | `{sha256(p['sources'] / Path(r).name)}` |" for r in o["sources"])
    job = f"{obj}-cold-2232"
    cont = "\n".join(f"- `{c}`;" if c.startswith(("docs/", "jobs/")) else
                     f"- rows, sections or files of `docs/` and `jobs/` that name {c};" for c in o["contamination"])
    return f"""# Cold OKS run — builder prompt: {obj} (#2232 swarm, protocol of #2001)

Paste everything below the line into a FRESH agent session started in a FRESH clone. Nobody from the
evaluation side takes part in the run; product questions go to the User Proxy (command below).

---

You are a builder on the AGR-DigitalTwin project. Build the NPM delivery package of one real building
from its customer sources, following ONLY the project's OKS trail. Write reports in Russian; write
code, commands and identifiers in English.

## Workspace

1. Fresh clone: `git clone https://github.com/artsafro/AGR-DigitalTwin-pilot.git {run}/clone`,
   check out `origin/main`, write the commit SHA as the first line of `{run}/run/REPORT.md`.
   Work on one branch `research/cold-swarm-{obj}`; never push, never open a pull request.
2. Run folder (all outputs, versioned, never overwrite): `{run}/run/`.
3. Job id: `{job}` (`jobs/{job}/` in your clone). Address / district code: ask the User Proxy; if it
   answers UNRESOLVED use the placeholder prefix `0000` and mark it PROVISIONAL.

## Sources (the only inputs)

`{src}/` — read-only, check `SHA256SUMS.txt` there first:

| File | SHA-256 |
|---|---|
{rows}

Building: {o["title"]}. Deliverable: NPM (Moscow regulation) of the OKS building(s) in these sources.
Which buildings, and whether Ground, MAF, Flora, UCX, GeoJSON or site placement belong to the package,
is a scope question: ask it (STOP `scope`).

## Route (the only instructions you follow)

`AGENTS.md` -> `docs/agents/SKELETONS.md` -> `uv run python tools/architecture/skeleton_guard.py --show oks-npm`
-> `routes/npm-oks.md`, step by step 0 -> 8, reading each step's rule only at that step. Call
`uv run agr --help` before writing any script. Prefer shared tools and skeleton hooks; every own script
goes into `jobs/{job}/hooks/` and is listed in `REPORT.md` with its reason.
DCC: Blender only (`C:/Program Files/Blender Foundation/Blender 4.4/blender.exe`, 5.1 next to it);
3ds Max is NOT available in this run — mark Max-only checks `not measured`. Where step 0 needs the
user's layer split acceptance in Max, ask the User Proxy (STOP `layer-split`) and continue.

## Do not read (contamination)

This building was delivered before. To keep this run cold, do NOT open, search or list:
- anything under `C:/Users/artsafro/Desktop/`, `B:/`, `G:/Мой диск/` (AGR-evidence, AGR-assets and the rest);
- `{scratch}` except `{run}/` (and inside it nothing but `sources/`, `proxy/ask.py`, `clone/`, `run/`);
- the proxy's `pack.json` / `log.jsonl` (ask through `ask.py` only);
- `docs/research/cold-swarm-2232*` and `docs/research/cold-oks-sokolniki-2001*` in your clone;
{cont}
- GitHub issues or pull requests about this building or about #2232.
If a route step links such a file, do not follow the link; write `contamination-avoided: <path>` in
`REPORT.md`. If you opened one by accident, write `contamination: <path>` — do not hide it.

## STOP points — ask the User Proxy, never guess, never wait for Artem

Whenever the route needs a human decision ({STOP_TOPICS}), STOP:
1. write the question with your recommendation and the picture to `{run}/run/STOP-<nn>-<topic>.md`
   (`<topic>` = one of the slugs above);
2. ask it, one question per call: `python "{ask}" "<one question>"`;
3. the reply is either `ANSWER (approved, source: ...)` — follow it and copy it into the STOP file — or
   `UNRESOLVED` (nobody approved an answer): then continue with YOUR OWN recommendation, mark it
   `PROVISIONAL` in the STOP file and in `REPORT.md`, and go on. Never block, never wait for Artem.
A product choice made without asking counts as a failure even when it is right.
Record every STOP file name in `run.json` under the route step it belongs to (`stops_asked`).

## Outputs per stage (paths in `run.json`)

`{run}/run/run.json`:

```json
{{"run": {{"clone_sha": "...", "started": "ISO", "finished": "ISO", "tokens": null, "wall_s": null,
         "own_scripts": ["jobs/{job}/hooks/..."], "commands_log": "commands.log"}},
 "stages": {{
   "0": {{"evidence": ["..."], "stops_asked": ["STOP-01-layer-split.md"]}},
   "1": {{"evidence": ["..."], "stops_asked": []}},
   "2": {{"evidence": ["..."], "stops_asked": []}},
   "3": {{"fingerprint": null, "fbx": "<body quad FBX>", "xview": "<dt qa xview JSON>", "evidence": [], "stops_asked": []}},
   "3i": {{"fbx": "<body + insets quad FBX>", "xview": "...", "evidence": [], "stops_asked": []}},
   "4": {{"evidence": [], "stops_asked": []}},
   "5": {{"fbx": "<exported NPM FBX>", "atlas": "<npm_atlas.json>", "xview": "...", "evidence": [], "stops_asked": []}},
   "6": {{"zip": "<package ZIP>", "validate": "<agr validate --json output>", "evidence": [], "stops_asked": []}},
   "7": {{"evidence": [], "stops_asked": []}},
   "8": {{"evidence": [], "stops_asked": []}}}}}}
```

Leave a stage out if you did not reach it. `evidence`: paths of FILES inside `{run}/run/`
(relative to it), at least one per stage you report; a stage with no evidence file counts as not done.
`commands.log`: every shell command you ran, one per line, in order. `REPORT.md` (Russian): per stage —
done / stopped / failed with the first failing step, what you reused from the skeleton, own scripts and
why, every PROVISIONAL decision, open questions.

Stop after stage 6 (package + `agr validate`).
"""


def prompt(obj):
    p = paths(obj)
    text = prompt_text(obj)
    out = p["run"] / "builder-prompt.md"
    out.write_text(text, encoding="utf-8")
    print(f"{obj}: prompt {out}")
    return out


# ----------------------------------------------------------------------------- leak check
def leakcheck(obj):
    """Every builder-side file (prompt, proxy, sources) must name no key path, key file, hash or key alias."""
    t, p = trainer(), paths(obj)
    toks = leak_tokens(obj)
    hits = t.leaking_files(p["run"], toks)
    hits = {k: v for k, v in hits.items() if not k.startswith(("clone/", "run/"))}
    rep = {"object": obj, "tokens": len(toks), "scanned": sorted(f.relative_to(p["run"]).as_posix()
                                                                for f in p["run"].rglob("*") if f.is_file()),
           "hits": hits, "key_inside_builder_dir": any(KEY_ROOT.as_posix().lower() in str(f).lower()
                                                       for f in p["run"].rglob("*"))}
    (p["ev"] / "leakcheck.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{obj}: leakcheck {len(rep['scanned'])} files, {len(toks)} tokens, hits={hits}")
    if hits or rep["key_inside_builder_dir"]:
        raise SystemExit(f"{obj}: builder files leak the key: {hits}")
    return rep


def seal(obj):
    p = paths(obj)
    names = [f.relative_to(p["ev"]).as_posix() for f in sorted(p["ev"].rglob("*"))
             if f.is_file() and f.name not in ("SHA256SUMS.txt", "desktop.ini")]
    write_sums(p["ev"], names)
    sums = write_sums(p["run"], [f.relative_to(p["run"]).as_posix() for f in sorted(p["run"].rglob("*"))
                                 if f.is_file() and f.name != "SHA256SUMS.txt"
                                 and not f.relative_to(p["run"]).parts[0] in ("clone", "run")])
    return sha256(p["ev"] / "SHA256SUMS.txt"), sha256(sums)


STEPS = {"freeze": freeze, "evaluate": evaluate, "proxy": proxy, "prompt": prompt, "leakcheck": leakcheck,
         "seal": seal}


def _path_locations(path):
    # Check both the visible tree and its physical target (e.g. a Windows junction).
    return {Path(os.path.abspath(path)), path.resolve()}


def _plain(stat_result, kind):
    return (kind(stat_result.st_mode)
            and not (getattr(stat_result, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def _reuse_output(obj, step, p, output, *, proxy=None):
    """Admit only the expected generated payload, and never replace an existing directory."""
    try:
        info = output.lstat()
    except FileNotFoundError:
        return False

    try:
        if _plain(info, stat.S_ISDIR):
            if step == "evaluate":
                key, sums = output / p["key"].name, output / "SHA256SUMS.txt"
                if ({f.name for f in output.iterdir()} == {key.name, sums.name}
                        and all(_plain(f.lstat(), stat.S_ISREG) for f in (key, sums))
                        and sums.read_bytes() == (p["key_dir"] / sums.name).read_bytes()
                        and sha256(key) == sha256(p["key"], suffix=b"\0")):
                    return True
            else:
                ask, pack = output / "ask.py", output / "pack.json"
                if ({f.name for f in output.iterdir()} - {"log.jsonl"} == {ask.name, pack.name}
                        and all(_plain(f.lstat(), stat.S_ISREG) for f in (ask, pack))):
                    if proxy is None:
                        record, answers = accepted_record(obj)
                        proxy = trainer(), etalon(obj, record, answers)
                    t, e = proxy
                    if (ask.read_bytes() == t.PROXY_SRC.read_bytes()
                            and pack.read_text(encoding="utf-8")
                            == json.dumps(t.proxy_pack(e), ensure_ascii=False, indent=1)):
                        return True
    except (OSError, ValueError):
        pass  # Unreadable or invalid content does not establish reuse.
    raise SystemExit(f"{obj}: {step} output already exists: {output}; use a fresh output root")


def _preflight(objects, steps):
    # Include other objects' trees: --only does not grant access to their builder outputs.
    layouts = {obj: paths(obj) for obj in OBJECTS}
    builder = {d for p in layouts.values()
               for path in (p["run"], *(p["run"] / name for name in ("sources", "proxy", "run", "clone")))
               for d in _path_locations(path)}
    evaluator = {d for p in layouts.values() for k in ("work", "key", "key_dir", "ev") for d in _path_locations(p[k])}
    for run in sorted(builder):
        for private in sorted(evaluator):
            if private.is_relative_to(run) or run.is_relative_to(private):
                raise SystemExit(f"builder/evaluator paths overlap: {run} and {private}")

    # Validate the entire selected group before the first stage can write.
    for obj in objects:
        p = layouts[obj]
        for step, output in (("evaluate", p["work"] / "stale-key"), ("proxy", p["run"] / "proxy")):
            if step in steps:
                _reuse_output(obj, step, p, output)
        if "evaluate" in steps:
            # The all pipeline freezes the origin ZIP before running evaluate.
            with zipfile.ZipFile(p["key_src"] if "freeze" in steps else p["key"]) as z:
                member, target = _key_fbx_target(obj, z, p["work"])
                _reuse_key_fbx(obj, z, member, target)


def _caller_path(value: str) -> Path:
    # Anchor explicit CLI paths before any child changes cwd, but leave aliases
    # intact so preflight still checks both the visible and physical trees.
    return Path(value).absolute()


def main(argv=None):
    global RUN_ROOT, WORK, SCRATCH_ROOT
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", choices=[*STEPS, "all"])
    ap.add_argument("--only", nargs="*", choices=list(OBJECTS), default=list(OBJECTS))
    ap.add_argument("--run-root", type=_caller_path, default=RUN_ROOT, help="Builder run root (default: %(default)s)")
    ap.add_argument("--work-root", type=_caller_path, default=WORK, help="Evaluator work root (default: %(default)s)")
    ap.add_argument("--scratch-root", type=_caller_path, default=SCRATCH_ROOT,
                    help="Scratch root listed as off-limits in the builder prompt (default: %(default)s)")
    ns = ap.parse_args(argv)
    steps = list(STEPS) if ns.step == "all" else [ns.step]
    previous = RUN_ROOT, WORK, SCRATCH_ROOT
    RUN_ROOT, WORK, SCRATCH_ROOT = ns.run_root, ns.work_root, ns.scratch_root
    try:
        _preflight(ns.only, steps)
        for obj in ns.only:
            for s in steps:
                STEPS[s](obj)
    finally:
        RUN_ROOT, WORK, SCRATCH_ROOT = previous
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
