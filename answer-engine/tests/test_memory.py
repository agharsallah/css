from answer_engine.memory import CitedSource, InMemoryStore, SessionState, SQLiteStore, Turn


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_in_memory_roundtrip_and_ttl():
    clock = Clock()
    store = InMemoryStore(ttl_seconds=60, clock=clock)
    state = store.load("s1")
    state.turns.append(Turn(user="Frage", answer="Antwort"))
    state.merge_slots({"bill": 1000, "franchise": None})
    store.save(state)
    assert store.load("s1").slots == {"bill": 1000}
    clock.now += 61
    assert store.load("s1").turns == []


def test_in_memory_evicts_oldest_beyond_max_sessions():
    store = InMemoryStore(max_sessions=2)
    for sid in ("a", "b", "c"):
        store.save(SessionState(session_id=sid, summary=sid))
    assert len(store) == 2 and store.load("a").summary == "" and store.load("c").summary == "c"


def test_delete():
    store = InMemoryStore()
    store.save(SessionState(session_id="x"))
    assert store.delete("x") and not store.delete("x")


def test_sqlite_roundtrip_ttl_and_delete(tmp_path):
    clock = Clock()
    store = SQLiteStore(tmp_path / "s.sqlite3", ttl_seconds=60, clock=clock)
    state = SessionState(session_id="s1", summary="Kunde fragte nach der Franchise.")
    state.merge_slots({"franchise": 300})
    store.save(state)
    again = SQLiteStore(tmp_path / "s.sqlite3", ttl_seconds=60, clock=clock)  # survives a restart
    assert again.load("s1").slots == {"franchise": 300}
    clock.now += 61
    assert again.load("s1").summary == ""
    store.save(state)
    assert store.delete("s1") and not store.delete("s1")


def test_slot_merge_keeps_old_values_and_applies_corrections():
    state = SessionState(session_id="s")
    state.merge_slots({"bill": 1000, "franchise": 300})
    state.merge_slots({"franchise": 500, "bill": None})
    assert state.slots == {"bill": 1000, "franchise": 500}


def test_remember_sources_dedupes_and_caps():
    state = SessionState(session_id="s")
    state.remember_sources([CitedSource(id=str(i)) for i in range(5)], limit=3)
    state.remember_sources([CitedSource(id="4"), CitedSource(id="9")], limit=3)
    assert [c.id for c in state.cited] == ["3", "4", "9"]


def test_sqlite_counts_live_sessions_and_hides_expired_ones_before_the_sweep(tmp_path):
    clock = Clock()
    store = SQLiteStore(tmp_path / "s.sqlite3", ttl_seconds=60, clock=clock, sweep_seconds=3600)
    for sid in ("a", "b"):
        store.save(SessionState(session_id=sid, slots={"bill": 1000}))
    assert len(store) == 2
    clock.now += 61  # expired, not yet swept: never served
    assert store.load("a").slots == {} and len(store) == 0
    store.close()


def test_sqlite_uses_wal_so_readers_do_not_wait(tmp_path):
    store = SQLiteStore(tmp_path / "s.sqlite3")
    assert store._db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_template_turns_are_not_facts():
    turn = Turn(user="Kopfweh, was nehmen?", answer="Im Notfall rufen Sie die 144 an.", template="MEDICAL_REFER")
    assert turn.facts == "" and "144" not in turn.as_text() and "MEDICAL_REFER" in turn.as_text()
    plain = Turn(user="Franchise?", answer="CHF 300 [1].")
    assert plain.facts == "CHF 300 [1]." and plain.as_text() == "Customer: Franchise?\nAssistant: CHF 300 [1]."
