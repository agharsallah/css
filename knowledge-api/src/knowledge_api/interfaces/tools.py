"""OpenAI-format tool schemas for the LLM (``GET /v1/tools``). The descriptions are written for the model: when to
call, how to phrase the query, what comes back and how to cite it."""

from __future__ import annotations

SEARCH_DESCRIPTION = """\
Search the official knowledge base for Swiss basic health insurance (KVG/LAMal): the pages of the Federal Office of \
Public Health (BAG/OFSP/UFSP, bag.admin.ch) and of the insurer CSS (css.ch). Returns short, citable passages with \
their title, section, URL and publisher.

When to call: before answering ANY question about health insurance facts (deductible/Franchise, co-payment/\
Selbstbehalt, premiums, premium subsidies, what basic insurance covers, insurance models, switching insurer, \
accidents, abroad, CSS products and services). Do not answer such facts from memory. Not needed for greetings, \
small talk or when you only ask the user a clarifying question.

How to write `query`:
- Short and keyword-rich, one topic per call: "Franchise Selbstbehalt Unterschied", "Physiotherapie \
Grundversicherung Kostenübernahme", "Franchise wechseln Frist".
- Standard German works best (most passages are German); French, Italian and English queries also work. Keep \
domain words (Franchise, Selbstbehalt, Prämienverbilligung, LAMal…) and exact references ("Art. 64a KVG", \
"CHF 2500") as they are.
- Two topics in one question = two calls. Rephrase and call again if the passages do not answer the question.
- Never put personal data (names, insurance numbers, addresses) in the query.

Results: `results[]` best first, each with `text` (Markdown), `title`, `section`, `url_in_lang` (the page in the \
answer language: cite this URL), `publisher` (BAG = official federal information, CSS = the insurer's own pages), \
`content_id` and `id`. An empty list means nothing relevant was found: say you do not know and point to \
bag.admin.ch or the CSS customer service; never invent. To read more of a page, call `read_document` with its \
`content_id` (and `section`)."""

READ_DESCRIPTION = """\
Read more of one page found by `search`: the whole page or one section of it, as Markdown, in the answer language \
when a translation exists. Use it when a passage is cut off, refers to a table or list you need, or you need the \
surrounding rules (conditions, exceptions, amounts). Pass the `content_id` of a search result, optionally its \
`section` (the heading path, e.g. "Kostenbeteiligung > Franchise"). The response lists the page's `sections` so \
you can read another one. Cite the returned `url`."""


def tool_schemas() -> list[dict]:
    """The two tools, in the OpenAI ``tools=[...]`` format. ``search`` maps to ``POST /v1/search``,
    ``read_document`` to ``GET /v1/documents/{content_id}``."""
    return [
        {
            "type": "function",
            "function": {
                "name": "search",
                "description": SEARCH_DESCRIPTION,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string", "minLength": 1, "maxLength": 500,
                            "description": "Short, keyword-rich search phrase for ONE topic, preferably Standard "
                                           "German, e.g. 'Franchise wechseln Frist' or 'Art. 64a KVG'.",
                        },
                        "lang": {
                            "type": "string", "enum": ["de", "fr", "it", "en"],
                            "description": "Language your answer will be written in (results in it are preferred "
                                           "and url_in_lang points to that translation).",
                        },
                        "top_k": {"type": "integer", "minimum": 1, "maximum": 15, "default": 5,
                                  "description": "Number of passages (5 is usually right; up to 8 for broad "
                                                 "questions)."},
                        "sites": {
                            "type": "array", "items": {"type": "string", "enum": ["css.ch", "bag.admin.ch"]},
                            "description": "Only these sources. Omit for both. Use ['css.ch'] for CSS products, "
                                           "services and contact; ['bag.admin.ch'] for the legal rules.",
                        },
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_document",
                "description": READ_DESCRIPTION,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "content_id": {"type": "string",
                                       "description": "The content_id of a search result, e.g. 'page:ld_10585'."},
                        "section": {"type": "string",
                                    "description": "Optional heading path to read only that part, as given in a "
                                                   "result's `section` or the document's `sections`."},
                        "lang": {"type": "string", "enum": ["de", "fr", "it", "en"],
                                 "description": "Read the page's translation in this language if it exists."},
                        "max_chars": {"type": "integer", "minimum": 500, "maximum": 20000, "default": 6000,
                                      "description": "Maximum characters of text to return."},
                    },
                    "required": ["content_id"],
                    "additionalProperties": False,
                },
            },
        },
    ]
