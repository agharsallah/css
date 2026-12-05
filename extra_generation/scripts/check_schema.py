"""Check examples/*.json (or the files given) against schema/visual.schema.json (JSON Schema Draft 2020-12).

    uv run --no-project --with jsonschema python scripts/check_schema.py [file.json ...]

The TypeScript validator (web/src/validate.ts) applies the same rules: web's `pnpm check:examples` checks that side.
"""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent


def main(paths: list[str]) -> int:
    schema = json.loads((ROOT / "schema" / "visual.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    files = [Path(p) for p in paths] or sorted((ROOT / "examples").glob("*.json"))
    bad = 0
    for f in files:
        errors = list(validator.iter_errors(json.loads(f.read_text(encoding="utf-8"))))
        print(f"{'ok  ' if not errors else 'FAIL'} {f.name}")
        for e in errors[:5]:
            print(f"     {e.json_path}: {e.message[:160]}")
        bad += bool(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
