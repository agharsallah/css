"""Command line.

    uv run privacy-filter "Mein Name ist Lea Brunner ..."          # filter one text, print the JSON result
    uv run privacy-filter "..." --lang fr --no-llm                  # regex layer only
    uv run privacy-filter serve [--port 8010]                       # the HTTP API
"""

import argparse
import logging
import sys


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        parser = argparse.ArgumentParser(prog="privacy-filter serve")
        parser.add_argument("serve")
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=8010)
        args = parser.parse_args()
        import uvicorn

        uvicorn.run("privacy_filter.api:app", host=args.host, port=args.port)
        return

    parser = argparse.ArgumentParser(prog="privacy-filter", description="Remove personal data from a text.")
    parser.add_argument("text", help="the transcript to filter ('-' reads stdin)")
    parser.add_argument("--lang", default="de")
    parser.add_argument("--no-llm", action="store_true", help="regex layer only, no Apertus call")
    args = parser.parse_args()

    from .anonymize import filter_text

    text = sys.stdin.read() if args.text == "-" else args.text
    print(filter_text(text, args.lang, use_llm=not args.no_llm).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
