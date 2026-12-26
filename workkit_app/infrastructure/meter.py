"""Local Codex usage index. Never persist transcript text or send it to a model."""

import collections
import json
import os
import threading
import time
from datetime import date, datetime, timedelta

from workkit_app.paths import ROOT


class Meter:
    def __init__(self, home):
        self.home = home
        self.lock = threading.Lock()
        self.files = {}
        self.report = {"days": [], "ready": False, "files": 0}
        self.last = 0
        self.encoder = None
        self.started = False

    def refresh(self):
        if time.monotonic() - self.last > 45 and self.lock.acquire(False):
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
            today = date.today()
            days = {
                str(today - timedelta(days=i)): collections.Counter() for i in reversed(range(30))
            }
            found = set()
            errors = 0
            for f in self.home.glob("sessions/*/*/*/*.jsonl"):
                try:
                    if f.is_symlink():
                        continue
                    st = f.stat()
                    if st.st_mtime < time.time() - 32 * 86400:
                        continue
                    found.add(f)
                    entry = self.files.get(f)
                    if not entry or st.st_size < entry["offset"] or st.st_ino != entry["ino"]:
                        entry = {
                            "offset": 0,
                            "last": None,
                            "ino": st.st_ino,
                            "days": collections.defaultdict(collections.Counter),
                        }
                        self.files[f] = entry
                    if st.st_size != entry["offset"]:
                        with f.open("rb") as fh:
                            fh.seek(entry["offset"])
                            for raw in fh:
                                if not raw.endswith(b"\n"):
                                    break
                                entry["offset"] += len(raw)
                                if b'"token_count"' not in raw and b'"developer"' not in raw:
                                    continue
                                try:
                                    row = json.loads(raw)
                                    key = str(
                                        datetime.fromisoformat(row["timestamp"]).astimezone().date()
                                    )
                                    self.account(entry, key, row)
                                except (TypeError, ValueError, KeyError, AttributeError):
                                    continue
                    for k, c in entry["days"].items():
                        if k in days:
                            days[k].update(c)
                            if c["calls"]:
                                days[k]["sessions"] += 1
                except OSError:
                    errors += 1
            self.files = {k: v for k, v in self.files.items() if k in found}
            self.report = dict(
                days=[dict(day=d, **v) for d, v in days.items()],
                files=len(found),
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
            entry["last"] = total
            for name, src in [
                ("input", "input_tokens"),
                ("output", "output_tokens"),
                ("cached", "cached_input_tokens"),
                ("reason", "reasoning_output_tokens"),
            ]:
                c[name] += int(last.get(src) or 0)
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
