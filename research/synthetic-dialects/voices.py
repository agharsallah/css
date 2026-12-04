"""Find voices for each dialect in the ElevenLabs Voice Library and add them to your account.

    uv run python voices.py search                      # Swiss German voices (language de, "swiss" in the search)
    uv run python voices.py search --query bern         # free-text search, e.g. a dialect or region
    uv run python voices.py search --lang fr --query suisse
    uv run python voices.py mine                        # voices already in your account
    uv run python voices.py add <public_owner_id> <voice_id> "<name>"

Copy a voice_id into voices.json under the dialect. Listen to the preview URL first:
a voice tagged "swiss" can still have any accent.
"""

import argparse

import httpx

from common import ELEVEN_API, need


def client() -> httpx.Client:
    return httpx.Client(base_url=ELEVEN_API, headers={"xi-api-key": need("ELEVENLABS_API_KEY")}, timeout=60)


def search(args):
    params = {"page_size": args.n, "language": args.lang}
    if args.query:
        params["search"] = args.query
    if args.accent:
        params["accent"] = args.accent
    r = client().get("/shared-voices", params=params)
    r.raise_for_status()
    voices = r.json().get("voices", [])
    if not voices:
        print("No voices found. Try another --query or drop --accent.")
    for v in voices:
        print(f"{v.get('voice_id')}  owner={v.get('public_owner_id')}  {v.get('name')!r}")
        print(f"    accent={v.get('accent')} gender={v.get('gender')} age={v.get('age')} use_case={v.get('use_case')}")
        desc = (v.get("description") or "").replace("\n", " ")
        if desc:
            print(f"    {desc[:160]}")
        if v.get("preview_url"):
            print(f"    preview: {v['preview_url']}")


def mine(_args):
    r = client().get("/voices")
    r.raise_for_status()
    for v in r.json().get("voices", []):
        labels = v.get("labels") or {}
        print(f"{v['voice_id']}  {v['name']!r}  {labels.get('accent', '')} {labels.get('language', '')}".rstrip())


def add(args):
    r = client().post(f"/voices/add/{args.owner}/{args.voice_id}", json={"new_name": args.name})
    r.raise_for_status()
    print(f"added: {r.json()}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--query", default="swiss")
    s.add_argument("--lang", default="de")
    s.add_argument("--accent", default="")
    s.add_argument("-n", type=int, default=30)
    s.set_defaults(fn=search)
    sub.add_parser("mine").set_defaults(fn=mine)
    a = sub.add_parser("add")
    a.add_argument("owner")
    a.add_argument("voice_id")
    a.add_argument("name")
    a.set_defaults(fn=add)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
