"""Citations as the MCP client gets them: renumbered, linked, deep-linked only where the heading is on the page."""

from css_mcp.citations import build, section_link
from css_mcp.server import to_answer

BAG_DE = "https://www.bag.admin.ch/de/praemien"
BAG_EN = "https://www.bag.admin.ch/en/premiums"
CSS_DE = "https://www.css.ch/de/kostenbeteiligung.html"


def cite(n, url, section="", passage_url=None, content_id="page:1", title="Prämien"):
    return {"n": n, "title": title, "url": url, "publisher": "BAG", "section": section, "id": f"c{n}",
            "content_id": content_id, "passage_url": url if passage_url is None else passage_url}


def test_sources_are_renumbered_in_reading_order_and_markers_link_to_them():
    out = build("Die Franchise beträgt CHF 300 [4]. Der Selbstbehalt ist 10 % [2, 4].",
                [cite(2, CSS_DE), cite(4, BAG_DE)])
    assert out.text == "Die Franchise beträgt CHF 300 [1]. Der Selbstbehalt ist 10 % [2, 1]."
    assert [(s.n, s.url) for s in out.sources] == [(1, BAG_DE), (2, CSS_DE)]
    assert f"CHF 300 [[1]]({BAG_DE})." in out.markdown
    assert f"[[2]]({CSS_DE})[[1]]({BAG_DE})" in out.markdown
    assert out.markdown.endswith(f"[1] [Prämien]({BAG_DE}) (BAG)\n[2] [Prämien]({CSS_DE}) (BAG)")
    assert out.issues == []


def test_a_marker_without_a_source_is_removed_and_reported():
    out = build("Satz eins [1]. Satz zwei [7].", [cite(1, BAG_DE)])
    assert out.text == "Satz eins [1]. Satz zwei."
    assert out.issues == ["marker [7] points at no source: removed"]


def test_an_unmarked_source_is_still_listed_and_reported():
    out = build("Satz [1].", [cite(1, BAG_DE), cite(3, CSS_DE)])
    assert [s.url for s in out.sources] == [BAG_DE, CSS_DE]
    assert "not marked" in out.issues[0]


def test_deep_link_points_at_the_cited_heading_on_the_passage_page():
    link = section_link(BAG_DE, "Prämien", "Prämien > FAQ > Wie hoch ist die Franchise - minimal?", BAG_DE)
    assert link == f"{BAG_DE}#:~:text=Wie%20hoch%20ist%20die%20Franchise%20%2D%20minimal%3F"


def test_no_deep_link_on_a_translated_page_or_without_a_heading():
    section = "Prämien > FAQ > Wie hoch ist die Franchise?"
    assert section_link(BAG_EN, "Prämien", section, passage_url=BAG_DE) == BAG_EN  # German heading, English page
    assert section_link(BAG_DE, "Prämien", section, passage_url="") == BAG_DE  # origin unknown
    assert section_link(BAG_DE, "Prämien", "Prämien", BAG_DE) == BAG_DE  # the page itself
    assert section_link(f"{BAG_DE}#faq", "Prämien", section, f"{BAG_DE}#faq") == f"{BAG_DE}#faq"


def test_translated_source_keeps_its_page_url_and_label():
    out = build("Answer [1].", [cite(1, BAG_EN, "Prämien > FAQ > Franchise?", passage_url=BAG_DE)])
    assert out.sources[0].link == BAG_EN
    assert out.markdown.endswith(f"[1] [Prämien, Franchise?]({BAG_EN}) (BAG)")


def test_fact_sheet_sources_are_marked():
    out = build("Antwort [1].", [cite(1, BAG_EN, "Cost sharing", content_id="static:bag_premiums_copay")])
    assert out.sources[0].kind == "fact_sheet"


def test_brackets_in_titles_do_not_break_markdown_links():
    out = build("A [1].", [cite(1, BAG_DE, title="Franchise [KVG]")])
    assert "[Franchise (KVG)]" in out.markdown


def turn(**over):
    base = {"display_text": "Antwort [3].", "citations": [cite(3, BAG_DE)], "guard": {"verdict": "PASS"},
            "fallback": False, "language": "de", "locale": "de-CH", "session_id": "s", "trace_id": "t"}
    return {**base, **over}


def test_grounded_only_for_a_sourced_pass_answer():
    assert to_answer(turn()).grounded
    assert to_answer(turn()).answer == "Antwort [1]."
    assert not to_answer(turn(citations=[], display_text="Antwort.")).grounded
    assert not to_answer(turn(guard={"verdict": "REDIRECT"})).grounded
    assert not to_answer(turn(fallback=True)).grounded
