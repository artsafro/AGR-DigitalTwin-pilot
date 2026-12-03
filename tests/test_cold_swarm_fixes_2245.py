"""#2245 cold-swarm fixes 2 and 3: Russian-aware User Proxy, closed stage-3 outer contour.

Pattern: n/a | new-case: regression tests of the cold-swarm (#2241) proxy replay and the stage-3 outer-contour core.

Fixtures are the real cold-swarm inputs (#2232 runs, workstation `cold-swarm/<obj>/` inputs): the 71 logged builder questions
and the 5 served proxy packs; Butovskaya's measured band contours (body only: 15 wall pieces in band 0, and with
the facade panels) and an Olimp section cut from its Revit FBX (tools/methods/body/source_sections_blender.py).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from shapely.geometry import LineString, Polygon, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/trainer"))
sys.path.insert(0, str(ROOT / "tools/methods/body"))
import user_proxy as U  # noqa: E402

FX = ROOT / "tests/fixtures"
OBJS = ("butovskaya", "cod22", "ogorodniy", "olimp", "skolkovo")
RU_KEY_QUESTIONS = {  # the 8 Russian questions whose answer the key holds (#2241 score, proxy table row "yes")
    ("butovskaya", "code"), ("butovskaya", "scope"), ("cod22", "code"), ("cod22", "scope"),
    ("ogorodniy", "code"), ("ogorodniy", "scope"), ("olimp", "code"), ("skolkovo", "code")}


def _pack(o):
    return json.loads((FX / "proxy_replay_2245" / f"{o}_pack.json").read_text(encoding="utf-8"))


def _questions(o):
    return json.loads((FX / "proxy_replay_2245" / f"{o}_questions.json").read_text(encoding="utf-8"))


def _key_numbers(pack):
    """Every number of the key's scored answers (tris, bbox) - must never reach a builder."""
    nums = set()
    for a in pack["answers"]:
        if U.SCORED.search(a["answer"]):
            nums |= {n for n in re.findall(r"\d+(?:\.\d+)?", a["answer"]) if len(n.replace(".", "")) >= 2}
    return nums


def replay():
    rows = []
    for o in OBJS:
        served = _pack(o)
        pack, dropped = U.without_scored(served)
        assert not U.pack_problems(pack), U.pack_problems(pack)
        nums = _key_numbers(served)
        for q in _questions(o):
            rec = U.answer(pack, q["question"])
            leak = sorted(n for n in nums if rec["answer"] and re.search(r"(?<![\d.])" + re.escape(n) + r"(?![\d])",
                                                                       rec["answer"]))
            rows.append({"obj": o, "q": q["question"], "logged": q["logged"], "verdict": rec["verdict"],
                         "answer_id": rec["answer_id"], "leak": leak, "dropped": dropped})
    return rows


# ---------------------------------------------------------------- fix 1: completeness bar on the trail

def test_route_states_the_completeness_bar_and_the_outer_contour_step():
    text = (ROOT / "routes/npm-oks.md").read_text(encoding="utf-8")
    sec = text.split("### Unanswered STOP: build the whole building (#2245)", 1)[1].split("\n### ", 1)[0]
    for must in ("BUILD THE WHOLE BUILDING", "Omission is not a recommendation", "openings absent from the",
                 "do not finish before the whole envelope", "outer_contour.py", "source_sections_blender.py"):
        assert must in sec, must


# ---------------------------------------------------------------- fix 2: User Proxy

def test_served_packs_are_refused_for_scored_key_measurements():
    """#2238: the served packs carried tris and bbox answers; pack_problems now refuses them by name."""
    for o in OBJS:
        probs = U.pack_problems(_pack(o))
        assert any(f"{o}-budget" in p and "scored key measurement" in p for p in probs), probs
        assert any(f"{o}-size" in p and "scored key measurement" in p for p in probs), probs
        clean, dropped = U.without_scored(_pack(o))
        assert sorted(dropped) == sorted([f"{o}-budget", f"{o}-size"])
        assert not U.pack_problems(clean)


def test_replay_71_questions_answers_at_least_14_and_leaks_no_key_number():
    rows = replay()
    assert len(rows) == 71
    answered = [r for r in rows if r["verdict"] == "answered"]
    assert len(answered) >= 14, [(r["obj"], r["q"][:60]) for r in answered]
    assert [r for r in rows if r["leak"]] == []
    assert not [r for r in answered if r["answer_id"].endswith(("-budget", "-size"))]


def test_the_8_russian_key_questions_are_answered_with_the_right_answer():
    rows = replay()
    got = {}
    for r in rows:
        if r["verdict"] == "answered" and re.search(r"[а-яА-Я]", r["q"]):
            topic = r["answer_id"].rsplit("-", 1)[-1]
            if topic in ("code", "scope") and (r["obj"], topic) in RU_KEY_QUESTIONS:
                got.setdefault((r["obj"], topic), r["q"])
    assert set(got) == RU_KEY_QUESTIONS, sorted(RU_KEY_QUESTIONS - set(got))


def test_contacts_question_never_gets_the_scope_answer():
    """#2241: skolkovo `delivery-contacts` got the scope answer (false match on Ground)."""
    q = next(x["question"] for x in _questions("skolkovo") if x["question"].startswith("delivery-contacts"))
    rec = U.answer(U.without_scored(_pack("skolkovo"))[0], q)
    assert rec["verdict"] == "unresolved", rec


@pytest.mark.parametrize("q,expect", [
    ("Какой код района?", "x-code"), ("what is the district code?", "x-code"),
    ("Кто контактное лицо?", None), ("", "error"), ("код", None)])
def test_russian_gloss_probe(q, expect):
    pack = {"schema": "user-proxy-pack/1", "task": "x", "answers": [
        {"id": "x-code", "match": [["district", "code"]], "answer": "Code 0000.", "source": "s",
         "source_kind": "delivery_key", "stop_class": "missing_source_data"}]}
    if expect == "error":
        with pytest.raises(U.ProxyError):
            U.answer(pack, q)
        return
    assert U.answer(pack, q)["answer_id"] == expect


@pytest.mark.parametrize("text", ["The model has 134834 triangles.", "Overall size: 89.0 x 33.8 x 39.0 m",
                                  "56,2 х 61,0 m (cyrillic x)", "12 tris", "bbox is known"])
def test_scored_measurement_probe_refused(text):
    pack = {"schema": "user-proxy-pack/1", "task": "x", "answers": [
        {"id": "x-a", "match": [["a", "b"]], "answer": text, "source": "s", "source_kind": "delivery_key",
         "stop_class": "customer_decision"}]}
    assert any("scored key measurement" in p for p in U.pack_problems(pack))


# ---------------------------------------------------------------- fix 3: stage-3 outer contour

def _contours(name):
    return json.loads((FX / "outer_contour_2245" / name).read_text(encoding="utf-8"))


def test_adapter_refuses_the_15_piece_band_as_the_swarm_saw_it():
    import plan_adapter_dwg as A
    cfg = json.loads((FX / "outer_contour_2245/butovskaya_body_config.json").read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="15 polygons"):
        A.adapt(_contours("butovskaya_body_contours.json"), cfg)


def test_butovskaya_outer_contour_closes_every_band_and_the_adapter_accepts_it():
    import outer_contour as O
    import plan_adapter_dwg as A
    res = O.from_contours(_contours("butovskaya_panel_contours.json"))
    assert len(res["bands"]) == 9 and all(len(b["polygons"]) == 1 for b in res["bands"])
    main = res["bands"][0]["outer_contour"]
    assert main["area_m2"] > 5000 and main["dropped"] and all(d["why"] for d in main["dropped"])
    cfg = json.loads((FX / "outer_contour_2245/butovskaya_body_config.json").read_text(encoding="utf-8"))
    plans, _ = A.adapt(res, cfg)
    assert len(plans) == 9


def test_body_only_band_of_loose_walls_is_refused_not_closed_to_a_fragment():
    import outer_contour as O
    with pytest.raises(ValueError, match=r"band 0 .*open chain"):
        O.from_contours(_contours("butovskaya_body_contours.json"))


def test_olimp_sections_from_the_source_close_one_ring():
    import outer_contour as O
    sec = _contours("olimp_sections.json")
    lv = sec["levels_for_test"]
    res = O.from_sections(sec, lv)
    assert len(res["bands"]) == len(lv) - 1
    for b in res["bands"]:
        assert len(b["polygons"]) == 1 and b["outer_contour"]["area_m2"] > 500


def test_closing_probes_fail_closed():
    import outer_contour as O
    square = [LineString([(0, 0), (40, 0)]), LineString([(40, 0), (40, 30)]), LineString([(40, 30), (0, 30)]),
              LineString([(0, 30), (0, 17)]), LineString([(0, 13), (0, 0)])]  # 4 m door gap
    ring, rep = O.close_band(square)
    assert abs(ring.area - 1200) < 5 and rep["closing_m"] <= 2.0
    with pytest.raises(ValueError, match="no section"):
        O.close_band([])
    with pytest.raises(ValueError, match="non-finite"):
        O.close_band([LineString([(0, 0), (float("nan"), 1)])])
    with pytest.raises(ValueError, match="no single outer ring"):  # gap 20 m > max gap 12 m
        O.close_band([LineString([(0, 0), (40, 0)]), LineString([(40, 0), (40, 30)]),
                      LineString([(40, 30), (20, 30)])])
    two = [box(0, 0, 30, 30), box(100, 0, 130, 30)]  # two equal wings 70 m apart: not one ring
    with pytest.raises(ValueError, match="no single outer ring"):
        O.close_band(two)
    for bad in (0, -1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            O.close_band(square, max_gap_m=bad)
    for bad in (0, 1, float("nan")):
        with pytest.raises(ValueError):
            O.close_band(square, min_share=bad)


def test_detached_piece_exactly_at_share_is_kept_and_refused_above():
    import outer_contour as O
    main = box(0, 0, 100, 10)  # 1000 m2
    ring, rep = O.close_band([main, box(200, 0, 210, 5)], min_share=0.05)  # 50 m2 == 5 %: dropped, listed
    assert rep["dropped"] and rep["dropped"][0]["area_m2"] == 50
    with pytest.raises(ValueError):
        O.close_band([main, box(200, 0, 210, 5.1)], min_share=0.05)


def test_cli_refuses_output_alias_and_writes_nothing(tmp_path):
    src = tmp_path / "c.json"
    src.write_text((FX / "outer_contour_2245/butovskaya_panel_contours.json").read_text(encoding="utf-8"),
                   encoding="utf-8")
    before = src.read_bytes()
    tool = ROOT / "tools/methods/body/outer_contour.py"
    r = subprocess.run([sys.executable, str(tool), "contours", str(src), str(src)], capture_output=True, text=True)
    assert r.returncode != 0 and src.read_bytes() == before
    out = tmp_path / "o.json"
    r = subprocess.run([sys.executable, str(tool), "contours", str(src), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert len(json.loads(out.read_text(encoding="utf-8"))["bands"]) == 9
    r = subprocess.run([sys.executable, str(tool), "sections", str(src), str(tmp_path / "p.json")],
                       capture_output=True, text=True)
    assert r.returncode == 2 and not (tmp_path / "p.json").exists()  # sections mode needs --levels


# ---------------------------------------------------------------- review r1 (#2247): P1-a, P1-b, P3-1

def _wall(a, b):
    return LineString([a, b])


U_PLAN_9M_GAP = [  # 40x30 U, courtyard notch 16..24 x 10..30, 9 m ground-floor passage in the bottom wall
    _wall((0, 0), (15.5, 0)), _wall((24.5, 0), (40, 0)), _wall((40, 0), (40, 30)), _wall((40, 30), (24, 30)),
    _wall((24, 30), (24, 10)), _wall((24, 10), (16, 10)), _wall((16, 10), (16, 30)), _wall((16, 30), (0, 30)),
    _wall((0, 30), (0, 0))]


def _covered_share(geoms, ring, r):
    """Independent of the module: share of input outline/segment length within ring + r + 0.5 m."""
    cover = ring.buffer(r + 0.5)
    edges = [g.exterior if g.geom_type == "Polygon" else g for g in geoms]
    return sum(e.intersection(cover).length for e in edges) / sum(e.length for e in edges)


def test_u_plan_with_a_9m_gap_is_refused_not_closed_to_the_courtyard():
    import outer_contour as O
    with pytest.raises(ValueError, match="no single outer ring") as exc:
        O.close_band(U_PLAN_9M_GAP)
    assert "not enclosed by the source" in str(exc.value)
    ring, rep = O.close_band(U_PLAN_9M_GAP[:1] + [_wall((15.5, 0), (24.5, 0))] + U_PLAN_9M_GAP[1:])  # gap walled
    assert abs(ring.area - 1040) < 1 and rep["added_area_m2"] == 0


@pytest.mark.parametrize("gap", [4, 8, 11])
@pytest.mark.parametrize("form", ["solid", "outline"])
def test_two_closed_buildings_are_never_bridged_into_one_ring(gap, form):
    import outer_contour as O
    a, b = box(0, 0, 30, 30), box(30 + gap, 0, 60 + gap, 30)
    geoms = [a, b] if form == "solid" else [a.exterior, b.exterior]
    with pytest.raises(ValueError, match="bridges 2 separate closed inputs"):
        O.close_band(geoms)


def test_olimp_z6_fragment_ring_is_refused():
    """Review r1: z=6 was accepted at r=6 as 1 676 m2 with only 72 % of the cut walls near the ring."""
    import outer_contour as O
    sec = _contours("olimp_section_z6.json")
    with pytest.raises(ValueError, match="band 0"):
        O.from_sections(sec, sec["levels_for_test"])


def _accepted_bands():
    import outer_contour as O
    for i, b in enumerate(_contours("butovskaya_panel_contours.json")["bands"]):
        geoms = [Polygon(p["exterior"], p.get("holes") or []) for p in b["polygons"]]
        yield "butovskaya %d" % i, geoms, O.close_band(geoms)
    sec = _contours("olimp_sections.json")
    segs = [LineString([(s[0], s[1]), (s[2], s[3])]) for s in sec["sections"]["25.0"] if (s[0], s[1]) != (s[2], s[3])]
    yield "olimp z25", segs, O.close_band(segs)
    door = [_wall((0, 0), (40, 0)), _wall((40, 0), (40, 30)), _wall((40, 30), (0, 30)), _wall((0, 30), (0, 17)),
            _wall((0, 13), (0, 0))]
    yield "door", door, O.close_band(door)


def test_every_accepted_band_covers_its_input_and_adds_no_area():
    seen = []
    for name, geoms, (ring, rep) in _accepted_bands():
        r = rep["closing_m"]
        polys = [g for g in geoms if g.geom_type == "Polygon"]
        uncovered = sum(p.area for p in polys if not p.within(ring.buffer(r + 0.5)))
        if rep["dropped"]:  # every input off the ring is a listed detached piece
            assert uncovered <= sum(d["area_m2"] for d in rep["dropped"]) + 1, name
        else:
            assert _covered_share(geoms, ring, r) >= 0.995, name
        assert rep["input_covered"] >= 0.995 and rep["added_area_m2"] <= 0.02 * ring.area, (name, rep)
        seen.append(name)
    assert len(seen) == 11


@pytest.mark.parametrize("q", ["Именно пакет NPM или VPM нужен?", "Какое имя у пакета Python для экспорта FBX?",
                               "Нужен ли кодекс или кодировка UTF-8?", "Что составляет пакет, включая скрипты?"])
def test_review_r1_questions_nobody_asked_stay_unresolved(q):
    pack = U.without_scored(_pack("cod22"))[0]
    rec = U.answer(pack, q)
    assert rec["verdict"] == "unresolved", (q, rec["candidates"])


@pytest.mark.parametrize("word", ["именно", "кодекс", "кодировка", "составить", "составляет", "включая"])
def test_gloss_is_whole_word_not_prefix(word):
    assert U._words(word) == [word]


@pytest.mark.parametrize("q,slug", [("PartsList: подтверждаете?", "parts-list"),
                                    ("parts-list Gate 1: Подтвердите", "parts-list"),
                                    ("scope — адрес и код:", "scope"), ("Delivery contacts / адрес", "delivery-contacts"),
                                    ("Scopes: x", None), ("Какой код?", None)])
def test_lead_slug_forms(q, slug):
    assert U.lead_slug(q) == slug


def test_parts_list_approvals_are_not_served_the_scope_answer():
    """Review r1 P3-1: cod22 'PartsList:' and skolkovo 'parts-list Gate 1:' got *-scope."""
    rows = [r for r in replay() if re.match(r"\s*parts[- ]?list", r["q"], re.I)]
    assert len(rows) >= 2 and all(r["verdict"] == "unresolved" for r in rows), rows
