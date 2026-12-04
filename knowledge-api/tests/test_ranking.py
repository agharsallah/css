"""Fusion, domain prior, diversity, packing, page windows."""

from __future__ import annotations

from knowledge_api.domain.models import Candidate
from knowledge_api.domain.packing import allocate, diversify, pack
from knowledge_api.domain.scoring import apply_prior, domain_boost, rrf_fuse
from knowledge_api.domain.text import score_window, stem_key, trim, windows
from knowledge_api.settings import Rule


def cand(key: str, **kw) -> Candidate:
    return Candidate(key=key, content_id=kw.pop("content_id", f"page:{key}"), **kw)


# ---------------------------------------------------------------- fusion


def test_rrf_rewards_agreement_and_records_ranks():
    sem = [cand("a"), cand("b"), cand("c")]
    kw = [cand("b"), cand("d")]
    fused = rrf_fuse({"semantic": sem, "keyword": kw}, {"semantic": 1.0, "keyword": 1.0}, k=60)
    assert fused[0].key == "b"  # in both lists
    b = fused[0]
    assert (b.semantic_rank, b.keyword_rank) == (2, 1)
    assert abs(b.fused - (1 / 62 + 1 / 61)) < 1e-12
    assert {c.key for c in fused} == {"a", "b", "c", "d"}


def test_rrf_weights_and_limit():
    fused = rrf_fuse({"semantic": [cand("a")], "keyword": [cand("b")]}, {"semantic": 1.0, "keyword": 2.0}, k=60,
                     limit=1)
    assert [c.key for c in fused] == ["b"]


def test_rrf_fills_missing_text_from_later_list():
    fused = rrf_fuse({"semantic": [cand("a")], "keyword": [cand("a", text="body", title="T")]}, {}, k=60)
    assert fused[0].text == "body" and fused[0].title == "T"


# ---------------------------------------------------------------- domain prior

RULES = [
    Rule(name="bag", factor=1.35, sites=["bag.admin.ch"], keywords=["krankenversicherung", "health-insurance"]),
    Rule(name="css", factor=1.25, sites=["css.ch"], content_types=["insurance", "service"]),
    Rule(name="mag", factor=0.55, sites=["css.ch"], content_types=["health"], unless_query=["magazin"]),
    Rule(name="err", factor=0.1, content_types=["error"]),
]


def test_domain_boosts_insurance_and_demotes_magazine():
    bag = cand("x", site="bag.admin.ch", url="https://www.bag.admin.ch/de/krankenversicherung-praemien")
    css = cand("y", site="css.ch", content_type="insurance")
    mag = cand("z", site="css.ch", content_type="health")
    err = cand("e", site="bag.admin.ch", content_type="error")
    other = cand("o", site="bag.admin.ch", url="https://www.bag.admin.ch/de/tabak")
    assert domain_boost(bag, RULES, "franchise") == 1.35
    assert domain_boost(css, RULES, "franchise") == 1.25
    assert domain_boost(mag, RULES, "franchise") == 0.55
    assert domain_boost(err, RULES, "franchise", lo=0.2) == 0.2  # clamped
    assert domain_boost(other, RULES, "franchise") == 1.0


def test_unless_query_lifts_the_demotion():
    mag = cand("z", site="css.ch", content_type="health")
    assert domain_boost(mag, RULES, "gesundheitsmagazin tipps") == 1.0


def test_breadcrumb_counts_as_page_keyword():
    c = cand("x", site="bag.admin.ch", url="https://www.bag.admin.ch/de/x", breadcrumb=["Krankenversicherung"])
    assert domain_boost(c, RULES, "q") == 1.35


def test_apply_prior_focus_off_is_neutral():
    a = cand("a", site="css.ch", content_type="health", lang="de")
    a.fused = 0.01
    apply_prior([a], rules=RULES, query="q", lang="fr", insurance_focus=False, lang_match_boost=1.1,
                recency_weight=0.0, half_life_days=365, lo=0.1, hi=2.0, ideal=0.02)
    assert a.domain_boost == 1.0 and a.final == 0.5 and not a.lang_match


def test_apply_prior_prefers_answer_language():
    de, fr = cand("de", lang="de"), cand("fr", lang="fr")
    de.fused = fr.fused = 0.01
    apply_prior([de, fr], rules=[], query="q", lang="fr", insurance_focus=True, lang_match_boost=1.1,
                recency_weight=0.0, half_life_days=365, lo=0.1, hi=2.0, ideal=0.02)
    assert fr.final > de.final


# ---------------------------------------------------------------- diversity


def _ranked(*cands: Candidate) -> list[Candidate]:
    for i, c in enumerate(cands):
        c.final = 1.0 - i * 0.01
    return list(cands)


def test_max_per_page_and_exclude():
    cs = _ranked(cand("1", content_id="p", text="alpha one"), cand("2", content_id="p", text="beta two"),
                 cand("3", content_id="p", text="gamma three"), cand("4", content_id="q", text="delta four"))
    out = diversify(cs, top_k=5, max_per_page=2, max_per_group=5, same_page_penalty=1.0, near_duplicate=0.9,
                    exclude={"2"})
    assert [c.key for c in out] == ["1", "3", "4"]


def test_same_page_penalty_lets_another_page_in_first():
    cs = _ranked(cand("1", content_id="p", text="a b c"), cand("2", content_id="p", text="d e f"),
                 cand("3", content_id="q", text="g h i"))
    out = diversify(cs, top_k=2, max_per_page=2, max_per_group=5, same_page_penalty=0.5, near_duplicate=0.9)
    assert [c.key for c in out] == ["1", "3"]


def test_near_duplicates_and_translation_group_cap():
    text = "Die Franchise ist ein fester Betrag pro Kalenderjahr und gilt für alle Rechnungen"
    cs = _ranked(cand("1", text=text, translation_group="g"), cand("2", text=text + ".", translation_group="h"),
                 cand("3", text="ganz anderer Text über Prämien", translation_group="g"),
                 cand("4", text="noch ein anderer Text", translation_group="k"))
    out = diversify(cs, top_k=5, max_per_page=2, max_per_group=1, same_page_penalty=1.0, near_duplicate=0.6)
    assert [c.key for c in out] == ["1", "4"]


# ---------------------------------------------------------------- packing


def test_allocate_water_filling():
    assert allocate([100, 1000, 1000], 1100) == [100, 500, 500]
    assert allocate([100, 200], 1000) == [100, 200]


def test_pack_respects_budget_and_keeps_order():
    cs = [cand(str(i), text=f"Satz Nummer {i} ist hier. " * 60) for i in range(5)]
    out = pack(cs, max_chars=2000, min_passage_chars=250)
    assert [c.key for c in out] == ["0", "1", "2", "3", "4"]
    assert sum(len(c.text) for c in out) <= 2000
    assert all(c.text.endswith("…") for c in out)


def test_pack_drops_lowest_instead_of_tiny_passages():
    cs = [cand(str(i), text="x " * 1000) for i in range(10)]
    out = pack(cs, max_chars=1000, min_passage_chars=250)
    assert len(out) == 4
    assert sum(len(c.text) for c in out) <= 1000


def test_trim_cuts_at_sentence():
    t = trim("Erster Satz ist lang genug. Zweiter Satz auch noch dabei. Dritter.", 40)
    assert t == "Erster Satz ist lang genug. …"


# ---------------------------------------------------------------- page windows


def test_windows_keep_heading_paths_and_best_window_wins():
    from conftest import PREMIUMS_MD

    ws = windows(PREMIUMS_MD, target_chars=120)
    paths = [" > ".join(w.path) for w in ws]
    assert any(p.endswith("Kostenbeteiligung > Selbstbehalt") for p in paths)
    terms = {stem_key("Selbstbehalt"): 1.0}
    best = max(ws, key=lambda w: score_window(w, terms))
    assert best.path[-1] == "Selbstbehalt"
