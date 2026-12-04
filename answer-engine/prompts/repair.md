# Repair

Your previous JSON answer failed these automatic checks:
{% for c in failed %}
- {{ c.name }}: {{ c.detail }}
{% endfor %}

Write the whole JSON answer again and fix exactly these problems. For a number that is not in the SOURCES, the
CALCULATOR result or the user's words: remove it, or remove the whole example that uses it. Never replace it
with another number you computed or remembered. Keep what was correct. Use only numbers from the
SOURCES, the CALCULATOR result or the user; cite only existing source numbers; keep `speech_text` within the voice
rules and with the same numbers as `display_text`.
