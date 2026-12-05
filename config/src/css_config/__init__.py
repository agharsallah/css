"""Configuration shared by every module of the voicebot.

  css_config.locales    language and dialect codes (locales.yaml): resolve("innerschweiz") -> "gsw-LU"
  css_config.glossary   insurance vocabulary (glossary.yaml): domain terms, places, read-back labels, STT prompts
  css_config.responses  reviewed messages for blocked and failed turns (responses.yaml): text, tone, avatar style

The YAML files are the source of truth; this package only reads and validates them. See config/README.md.
"""

from css_config import glossary, locales, responses

__all__ = ["glossary", "locales", "responses"]
