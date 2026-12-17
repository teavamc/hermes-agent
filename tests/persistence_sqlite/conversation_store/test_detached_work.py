"""A detached result must not make every writer wait for unrelated transcripts."""

import pytest

from persistence.sqlite.conversation._store.detached_results import append_completion_note, append_delegation_delivery
from persistence.sqlite.conversation._store.sessions import create_session


@pytest.mark.parametrize("delivery", [False, True])
def test_detached_replay_work_is_independent_of_ordinary_history(backend, scope_a, delivery):
    holder = backend.open(scope_a).holder()
    conn = holder._conn
    for sid in ("target", "other"):
        create_session(holder, sid, "cli")

    def append(key):
        if delivery:
            return append_delegation_delivery(holder, "target", "done", {"delegation_id": key})
        return append_completion_note(holder, "target", key, "done", "completion_note", {})

    def measured(key):
        ticks = 0

        def tick():
            nonlocal ticks
            ticks += 1
            return 0

        conn.set_progress_handler(tick, 100)
        try:
            row = append(key)
        finally:
            conn.set_progress_handler(None, 0)
        assert append(key) == row
        return ticks

    small = measured("before")
    conn.executemany("INSERT INTO messages(session_id, role, content, timestamp) VALUES (?, 'user', 'ordinary', ?)",
                     ((sid, i) for sid in ("target", "other") for i in range(4096)))
    conn.execute("ANALYZE messages")
    large = measured("after")
    # Count SQLite VM work, allowing 5,000 instructions for plan and trigger variation.
    assert large <= small + 50, (small, large)
