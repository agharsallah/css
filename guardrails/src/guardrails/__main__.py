"""Command line.

    uv run guardrails "Ich habe starke Schmerzen in der Brust"     # one message -> JSON verdict
    uv run guardrails "Bonjour" --lang fr
    uv run guardrails serve [--port 8020]                            # the HTTP API (docs: /docs)
"""

import argparse
import logging
import sys


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        parser = argparse.ArgumentParser(prog="guardrails serve")
        parser.add_argument("serve")
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=8020)
        args = parser.parse_args()
        import uvicorn

        uvicorn.run("guardrails.api:app", host=args.host, port=args.port)
        return

    parser = argparse.ArgumentParser(prog="guardrails", description="Check one (already masked) message.")
    parser.add_argument("text", help="the message ('-' reads stdin)")
    parser.add_argument("--lang", default="de")
    args = parser.parse_args()

    from .service import check

    text = sys.stdin.read() if args.text == "-" else args.text
    print(check({"text": text, "language": args.lang}).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
