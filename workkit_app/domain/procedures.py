"""Validation and allowed transitions for serial procedures."""

import re
from typing import TypedDict


class Step(TypedDict):
    id: str
    text: str
    needs: list[str]


def check_text(value: object, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Expected nonempty text up to {limit} characters")
    return value


def validate(spec: object) -> list[Step]:
    if not isinstance(spec, dict) or set(spec) - {"name", "rules", "steps"}:
        raise ValueError("Expected name, optional rules and steps")
    check_text(spec.get("name"), 100)
    if "rules" in spec:
        check_text(spec["rules"], 2000)
    steps = spec.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 100:
        raise ValueError("Expected 1 to 100 steps")
    seen = set()
    parsed: list[Step] = []
    for number, raw in enumerate(steps, 1):
        if isinstance(raw, str):
            raw = dict(id=f"step-{number}", text=raw)
        if not isinstance(raw, dict) or set(raw) - {"id", "text", "needs"}:
            raise ValueError(f"Invalid step {number}")
        key = check_text(raw.get("id"), 40)
        if not re.fullmatch("[a-z][a-z0-9_-]*", key) or key in seen:
            raise ValueError(f"Invalid or duplicate step id at {number}")
        text = check_text(raw.get("text"), 500)
        needs = raw.get("needs", [])
        if (
            not isinstance(needs, list)
            or any(not isinstance(n, str) or n not in seen for n in needs)
            or len(set(needs)) != len(needs)
        ):
            raise ValueError(f"Expected distinct earlier step ids at {number}")
        seen.add(key)
        parsed.append(Step(id=key, text=text, needs=needs))
    return parsed


TRANSITIONS = {
    "active": {"done": "active", "wait": "waiting", "fail": "waiting", "cancel": "cancelled"},
    "waiting": {"resume": "active", "cancel": "cancelled"},
}
