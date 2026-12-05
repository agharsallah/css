from orchestrator.sessions import SessionHistory


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_keeps_the_last_messages_oldest_first():
    h = SessionHistory(max_messages=2)
    for text in ("a", "b", "c"):
        h.push("s1", text)
    assert h.get("s1") == ["b", "c"] and h.get("other") == []


def test_sessions_are_separate_and_bounded():
    h = SessionHistory(max_messages=3, max_sessions=2)
    h.push("s1", "one")
    h.push("s2", "two")
    h.push("s3", "three")  # s1 is the least recently used: dropped
    assert h.get("s1") == [] and h.get("s2") == ["two"] and h.get("s3") == ["three"] and len(h) == 2


def test_idle_sessions_expire():
    clock = Clock()
    h = SessionHistory(ttl_seconds=10, clock=clock)
    h.push("s1", "old")
    clock.now = 11
    assert h.get("s1") == []
    h.push("s1", "new")
    assert h.get("s1") == ["new"]


def test_forget():
    h = SessionHistory()
    h.push("s1", "x")
    assert h.forget("s1") and not h.forget("s1") and h.get("s1") == []


def test_zero_messages_keeps_nothing():
    h = SessionHistory(max_messages=0)
    h.push("s1", "x")
    assert h.get("s1") == []
