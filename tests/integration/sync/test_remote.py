import pytest
from cryptography.fernet import Fernet

from workkit_app.application import sessions, sync


class OfflineStore:
    id = "test"

    def __init__(self, box):
        self.blob = sync.encode([], box, self.id)
        self.attempts = 0

    def read(self):
        return "revision", self.blob

    def put(self, sha, blob):
        self.attempts += 1
        if self.attempts == 1:
            raise ConnectionError
        if self.attempts == 2:
            raise FileExistsError
        self.blob = blob


def test_retry_and_replay(db, monkeypatch):
    monkeypatch.setattr(sync.time, "sleep", lambda _: None)
    box = Fernet(Fernet.generate_key())
    store = OfflineStore(box)
    with db:
        sync.setcfg(db, "rid", store.id)
        uid = sessions.enqueue(db, "demo", "共享交接", "demo")
    with pytest.raises(ConnectionError):
        sync.sync(db, store, box)
    assert db.execute("select sent from sync_events").fetchone() == (0,)
    sync.sync(db, store, box)
    sync.sync(db, store, box)
    assert store.attempts == 3
    assert list(sync.decode(store.blob, box, store.id)) == [uid]
    assert db.execute("select sent from sync_events").fetchall() == [(1,)]
