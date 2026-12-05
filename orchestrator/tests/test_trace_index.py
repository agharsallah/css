"""GET /v1/traces?session_id= (the audit view's list), its in-memory index, and `orchestrator traces prune`."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from orchestrator import trace as trace_module
from orchestrator.api import create_app
from orchestrator.cli import main
from orchestrator.trace import TraceRecord
from orchestrator.trace_files import prune
from orchestrator.trace_index import PhaseSummary, TraceIndex

from fakes import answer_result, guard_emergency

FIELDS = {"trace_id", "started_at", "phase", "ok", "total_ms", "input_mode", "verdict", "label", "template"}
WEBM = b"\x1aE\xdf\xa3" + bytes(200)


@pytest.fixture
def api(settings, chain):
    with TestClient(create_app(settings, chain.transports())) as client:
        yield client


def listed(api: TestClient, session_id: str, **params) -> list[dict]:
    r = api.get("/v1/traces", params={"session_id": session_id, **params})
    assert r.status_code == 200 and r.json()["session_id"] == session_id
    return r.json()["traces"]


def test_lists_a_session_s_turns_newest_first_with_the_contract_fields(api, chain):
    for n in range(3):
        api.post("/v1/turn", json={"text": "Frage", "session_id": "conv-1", "trace_id": f"t{n}"})
    api.post("/v1/turn", json={"text": "Frage", "session_id": "conv-2", "trace_id": "other"})

    rows = listed(api, "conv-1")
    assert [r["trace_id"] for r in rows] == ["t2", "t1", "t0"]
    assert all(set(r) == FIELDS for r in rows)
    first = rows[0]
    assert (first["phase"], first["ok"], first["input_mode"], first["verdict"], first["label"], first["template"]) \
        == ("turn", True, "text", "PASS", "ANSWER", None)
    assert isinstance(first["total_ms"], int) and datetime.fromisoformat(first["started_at"]).tzinfo is not None
    assert [r["trace_id"] for r in listed(api, "conv-1", limit=2)] == ["t2", "t1"]
    assert listed(api, "conv-2")[0]["trace_id"] == "other"
    assert listed(api, "never-seen") == []


def test_template_is_the_responses_key_of_a_templated_result(api, chain):
    chain.guardrails = guard_emergency
    chain.answer = lambda body: answer_result(body, template_step=True)  # answer-engine names its template
    api.post("/v1/turn", json={"text": "Hilfe", "session_id": "conv-t", "trace_id": "t-emergency"})
    chain.down.add("answer")
    api.post("/v1/turn", json={"text": "Hilfe", "session_id": "conv-t", "trace_id": "t-local"})
    chain.guardrails = lambda body: {"verdict": "PASS", "rule": "apertus", "llm_checked": True}
    api.post("/v1/turn", json={"text": "Frage", "session_id": "conv-t", "trace_id": "t-down"})

    rows = {r["trace_id"]: r for r in listed(api, "conv-t")}
    assert (rows["t-emergency"]["template"], rows["t-emergency"]["verdict"]) == ("EMERGENCY", "EMERGENCY")
    assert rows["t-local"]["template"] == "EMERGENCY" and rows["t-local"]["ok"] is False  # built by policy.py
    assert rows["t-down"]["template"] == "service_unavailable" and rows["t-down"]["label"] == "HANDOVER"


def test_the_phases_of_one_spoken_turn_are_one_row(api):
    ids = {"trace_id": "t-voice", "session_id": "conv-v"}
    api.post("/v1/transcribe", files={"audio": ("rec.webm", WEBM, "audio/webm")}, data=ids)
    api.post("/v1/turn", json={"text": "Frage", "input_mode": "voice", **ids})
    api.post("/v1/speech", json={"text": "Antwort", "timed": True, "trace_id": "t-voice"})  # no session_id sent

    (row,) = listed(api, "conv-v")
    assert (row["phase"], row["input_mode"], row["ok"]) == ("speech_in+turn+tts", "voice", True)
    merged = api.get("/v1/traces/t-voice").json()
    assert row["total_ms"] == merged["total_ms"] and row["started_at"] == merged["started_at"]


def test_validation(api):
    assert api.get("/v1/traces").status_code == 422  # session_id is required
    assert api.get("/v1/traces", params={"session_id": "bad id"}).status_code == 422
    assert api.get("/v1/traces", params={"session_id": "s", "limit": 0}).status_code == 422
    assert api.get("/v1/traces", params={"session_id": "s", "limit": 201}).status_code == 422
    assert api.get("/v1/traces", params={"session_id": "s", "limit": 200}).status_code == 200


def test_a_restart_lists_the_files_once_then_only_memory(settings, chain, monkeypatch):
    with TestClient(create_app(settings, chain.transports())) as api:
        for n in range(2):
            api.post("/v1/turn", json={"text": "Frage", "session_id": "conv-r", "trace_id": f"old{n}"})

    reads = []
    real = trace_module.read_phases
    monkeypatch.setattr(trace_module, "read_phases", lambda *a: reads.append(a) or real(*a))
    with TestClient(create_app(settings, chain.transports())) as api:
        api.post("/v1/turn", json={"text": "Frage", "session_id": "conv-r", "trace_id": "new"})
        assert [r["trace_id"] for r in listed(api, "conv-r")] == ["new", "old1", "old0"]  # no duplicates
        assert [r["trace_id"] for r in listed(api, "conv-r")] == ["new", "old1", "old0"]
    assert len(reads) == 1  # read once, on the first list request; never on a later one


# ---------- the index: bounded ----------------------------------------------------------------------------------------
def phase(trace_id: str, session_id: str | None, second: int, name: str = "turn", **extra) -> PhaseSummary:
    started = (datetime(2026, 12, 5, 10, tzinfo=UTC) + timedelta(seconds=second)).isoformat(timespec="milliseconds")
    return PhaseSummary(trace_id=trace_id, session_id=session_id, phase=name, started_at=started, total_ms=100,
                        ok=True, **extra)


def test_index_is_bounded_and_files_never_push_out_newer_entries():
    index = TraceIndex(max_sessions=2, per_session=3)
    for n in range(5):
        index.add_phase(phase(f"a{n}", "A", n))
    assert [r.trace_id for r in index.recent("A", 10)] == ["a4", "a3", "a2"]  # the oldest went
    index.add_phase(phase("b0", "B", 10))
    index.add_phase(phase("c0", "C", 11))
    assert index.recent("A") == [] and index.recent("C")[0].trace_id == "c0"  # least recently active went

    index.add_older([phase("old", "D", -100), phase("b-old", "B", -100)])  # from files: older than all
    assert index.recent("D") == []  # no room: dropped, newer sessions stay
    assert [r.trace_id for r in index.recent("B")] == ["b0", "b-old"]


def test_index_dedupes_a_phase_seen_live_and_in_its_file_and_finds_the_session_of_a_late_phase():
    index = TraceIndex()
    index.add_phase(phase("t", "S", 0))
    index.add_older([phase("t", "S", 0)])
    index.add_phase(phase("t", None, 5, name="tts"))
    (row,) = index.recent("S")
    assert row.phase == "turn+tts" and row.total_ms == 5100


def test_index_reads_old_records_without_new_fields(settings):
    record = TraceRecord(trace_id="t", session_id="S", started_at="2026-12-05T10:00:00.000+00:00",
                         result={"verdict": "PASS", "label": "ANSWER"})
    settings.traces_dir.mkdir(parents=True)
    (settings.traces_dir / "2026-12-05.jsonl").write_text(record.model_dump_json() + "\n{broken\n")
    from orchestrator.trace_index import read_phases
    (only,) = read_phases(settings.traces_dir, 3)
    assert (only.template, only.input_mode, only.label) == (None, None, "ANSWER")


# ---------- prune -----------------------------------------------------------------------------------------------------
def day_files(directory, days: list[date]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for d in days:
        (directory / f"{d.isoformat()}.jsonl").write_text("{}\n")
    (directory / "notes.txt").write_text("not a trace file")


def test_prune_removes_only_day_files_older_than_n_days(tmp_path):
    today = date(2026, 12, 5)
    day_files(tmp_path, [today - timedelta(days=n) for n in (0, 1, 2, 3, 10)])

    dry = prune(tmp_path, 2, today=today, dry_run=True)
    assert [f.day.day for f in dry.removed] == [2, 25] and len(list(tmp_path.glob("*.jsonl"))) == 5
    done = prune(tmp_path, 2, today=today)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-12-03.jsonl", "2026-12-04.jsonl",
                                                         "2026-12-05.jsonl", "notes.txt"]
    assert done.bytes_removed == 6 and len(done.kept) == 3


def test_prune_cli(tmp_path, capsys):
    today = datetime.now(UTC).date()
    day_files(tmp_path, [today, today - timedelta(days=40)])

    main(["traces", "prune", "--days", "30", "--dir", str(tmp_path), "--dry-run"])
    out = capsys.readouterr().out
    assert "would remove" in out and (today - timedelta(days=40)).isoformat() in out
    assert len(list(tmp_path.glob("*.jsonl"))) == 2

    main(["traces", "prune", "--days", "30", "--dir", str(tmp_path)])
    assert "removed 1 file(s)" in capsys.readouterr().out
    assert [p.name for p in tmp_path.glob("*.jsonl")] == [f"{today.isoformat()}.jsonl"]
    with pytest.raises(SystemExit):
        main(["traces", "prune", "--days", "-1", "--dir", str(tmp_path)])
