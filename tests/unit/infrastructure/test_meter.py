import json
import os
from datetime import datetime

from workkit_app.infrastructure.meter import Meter


def usage(value, output=2):
    return (
        json.dumps(
            dict(
                timestamp=datetime.now().astimezone().replace(microsecond=0).isoformat(),
                type="event_msg",
                payload=dict(
                    type="token_count",
                    info=dict(
                        total_token_usage=dict(total_tokens=value),
                        last_token_usage=dict(input_tokens=value, output_tokens=output),
                    ),
                ),
            )
        )
        + "\n"
    )


def scan(meter):
    assert meter.lock.acquire(False)
    meter.scan()
    assert "error" not in meter.report
    return meter.report


def test_meter_project_totals_and_incomplete_writes(workspace):
    meter = Meter(workspace)
    meter.started = True
    folder = workspace / "sessions/2026/12/27"
    folder.mkdir(parents=True)
    header = (
        json.dumps(dict(type="session_meta", payload=dict(cwd=str(workspace / "private-name"))))
        + "\n"
    )
    first = folder / "first.jsonl"
    first.write_bytes(
        (header + usage(20, "bad") + usage(20) + usage(20) + usage(30).rstrip()).encode()
    )
    (folder / "other.jsonl").write_bytes((header + usage(50)).encode())
    result = scan(meter)
    assert result["invalid"] == 1
    assert result["days"][-1]["input"] == 70
    assert len(result["projects"]) == 1
    assert "private-name" not in str(result)
    with first.open("ab") as stream:
        stream.write(b"\n")
    for _ in range(2):
        data = scan(meter)
        assert data["days"][-1]["input"] == 100
        assert data["projects"][0]["days"][0]["input"] == 100
        assert data["days"][-1]["calls"] == 3
    before = first.stat()
    first.write_bytes(first.read_bytes().replace(b"30,", b"40,"))
    os.utime(first, ns=(before.st_atime_ns, before.st_mtime_ns + 1000000000))
    assert scan(meter)["days"][-1]["input"] == 110
