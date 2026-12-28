"""Local Codex usage index. Never persist transcript text or send it to a model."""

import collections
import json
import os
import threading
import time
from datetime import date, datetime, timedelta

from workkit_app.infrastructure.files import linked_path
from workkit_app.infrastructure.transcripts import read_header
from workkit_app.paths import ROOT


class Meter:
    def __init__(self, home):
        self.home = home
        self.lock = threading.Lock()
        self.files = {}
        self.report = {"days": [], "ready": False, "files": 0}
        self.groups = {}
        self.last = 0
        self.encoder = None
        self.started = False

    def refresh(self, *, rebuild=False, sessions=None):
        if sessions is not None:
            current = {s["key"]: s["group"] for s in sessions}
            if current != self.groups:
                self.groups = current
                self.last = 0
        if (rebuild or time.monotonic() - self.last > 45) and self.lock.acquire(False):
            if rebuild:
                self.files.clear()
            threading.Thread(target=self.scan, daemon=True).start()
        return self.report

    def scan(self):
        try:
            if not self.started:
                self.started = True
                try:
                    cache = ROOT / ".tokens"
                    if cache.is_dir():
                        os.environ["TIKTOKEN_CACHE_DIR"] = str(cache)
                    import tiktoken

                    self.encoder = tiktoken.get_encoding("o200k_base")
                except Exception:
                    self.encoder = None
            groups = self.groups
            today = date.today()
            days = {
                str(today - timedelta(days=i)): collections.Counter() for i in reversed(range(30))
            }
            by_group = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
            found = set()
            errors = 0
            for f in self.home.glob("sessions/*/*/*/*.jsonl"):
                try:
                    if linked_path(self.home, f.relative_to(self.home)) or not f.is_file():
                        continue
                    st = f.stat()
                    if st.st_mtime < time.time() - 32 * 86400:
                        continue
                    found.add(f)
                    entry = self.files.get(f)
                    if (
                        not entry
                        or st.st_size < entry["size"]
                        or st.st_ino != entry["ino"]
                        or (st.st_size == entry["size"] and st.st_mtime_ns != entry["mtime"])
                    ):
                        header = read_header(self.home, f)
                        entry = {
                            "offset": 0,
                            "key": header[0]["key"] if header else None,
                            "group": header[0]["group"] if header else "unknown",
                            "invalid": 0,
                            "last": None,
                            "ino": st.st_ino,
                            "days": collections.defaultdict(collections.Counter),
                        }
                        self.files[f] = entry
                    entry.update(size=st.st_size, mtime=st.st_mtime_ns)
                    if st.st_size != entry["offset"]:
                        with f.open("rb") as fh:
                            fh.seek(entry["offset"])
                            while raw := fh.readline(1048577):
                                if not raw.endswith(b"\n"):
                                    if len(raw) < 1048577:
                                        break
                                    while raw and not raw.endswith(b"\n"):
                                        raw = fh.readline(1048576)
                                    if not raw:
                                        break
                                    entry["offset"] = fh.tell()
                                    continue
                                entry["offset"] = fh.tell()
                                if b'"token_count"' not in raw and b'"developer"' not in raw:
                                    continue
                                try:
                                    row = json.loads(raw)
                                    key = str(
                                        datetime.fromisoformat(row["timestamp"]).astimezone().date()
                                    )
                                    self.account(entry, key, row)
                                except (
                                    TypeError,
                                    ValueError,
                                    KeyError,
                                    AttributeError,
                                    RecursionError,
                                    OverflowError,
                                ):
                                    entry["invalid"] += 1
                                    continue
                    for k, c in entry["days"].items():
                        if k in days:
                            days[k].update(c)
                            if c["calls"]:
                                days[k]["sessions"] += 1
                                group = by_group[groups.get(entry["key"], entry["group"])][k]
                                for field in ("input", "output", "cached", "calls"):
                                    group[field] += c[field]
                except OSError:
                    errors += 1
            self.files = {k: v for k, v in self.files.items() if k in found}
            self.report = dict(
                days=[dict(day=d, **v) for d, v in days.items()],
                files=len(found),
                invalid=sum(entry["invalid"] for entry in self.files.values()),
                projects=[
                    dict(group=group, days=[dict(day=k, **counts) for k, counts in daily.items()])
                    for group, daily in by_group.items()
                ],
                ready=True,
                exactEncoder=bool(self.encoder),
                errors=errors,
                updated=int(time.time()),
            )
        except Exception as exc:
            self.report["error"] = type(exc).__name__
        finally:
            self.last = time.monotonic()
            self.lock.release()

    def account(self, entry, key, row):
        x = row.get("payload", {})
        c = entry["days"][key]
        if row.get("type") == "event_msg" and x.get("type") == "token_count":
            info = x.get("info") or {}
            total = info.get("total_token_usage")
            last = info.get("last_token_usage")
            if not total or not last or total == entry["last"]:
                return
            if not isinstance(total, dict) or not isinstance(last, dict):
                raise ValueError("invalid token snapshot")
            sample = {}
            for name, src in [
                ("input", "input_tokens"),
                ("output", "output_tokens"),
                ("cached", "cached_input_tokens"),
                ("reason", "reasoning_output_tokens"),
            ]:
                value = last.get(src, 0)
                if type(value) is not int or value < 0:
                    raise ValueError("invalid token count")
                sample[name] = value
            if sample["cached"] > sample["input"] or sample["reason"] > sample["output"]:
                raise ValueError("invalid token breakdown")
            entry["last"] = total
            c.update(sample)
            c["calls"] += 1
        if row.get("type") == "response_item" and x.get("role") == "developer":
            for part in x.get("content", []):
                z = part.get("text", "")
                name = (
                    "hs"
                    if z.startswith("<hindsight_")
                    else "wk"
                    if z.startswith(("WorkKit 历史资料", "WorkKit 共享资料", "WorkKit 已登记"))
                    else None
                )
                if name:
                    c[name + "Bytes"] += len(z.encode())
                    if self.encoder:
                        c[name] += len(self.encoder.encode_ordinary(z))
