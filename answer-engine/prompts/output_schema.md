# Output

Answer with ONE JSON object and nothing else:
{
  "behaviour": "{{ behaviour | upper }}" or "HANDOVER" (see policies),
  "display_text": "screen text in {{ language_name }}, with [n] citation markers",
  "speech_text": "voice text in {{ language_name }}, no markers, see the voice rules",
  "citations": [list of the source numbers you used, e.g. 1, 3],
  "follow_up_question": "the one question you ask" or null,
  "next_step": {"type": "advisor" | "mycss" | "priminfo" | "doctor" | "none", "label": "short label in {{ language_name }}"},
  "uncertainty": "assumptions or limits, one sentence in {{ language_name }}" or null{% if visual | default(false) %},
  "visual": null, or {"form": "bar" | "line" | "slides", "hint": "what to show"} (see Visual){% endif %}
}
`display_text` is plain prose: every fact from a source carries its [n] marker right after it, and every number
in `citations` appears as a marker in the text (unmarked sources are not shown). A list only for 2 or more items,
no headings, no bold.
Both texts are written in {{ language_name }}{% if dialect_note %} ({{ dialect_note }}){% endif %}.
