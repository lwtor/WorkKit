import pytest

from workkit_app.domain.context import HEADER, render, size
from workkit_app.domain.procedures import validate


@pytest.mark.parametrize(
    "spec",
    [None, {}, {"name": "x", "steps": []}, {"name": "x", "rules": "", "steps": ["x"]}]
    + [
        {"name": "x", "steps": [step]}
        for step in [1, "", {"id": "1", "text": "x"}, {"id": "a", "text": "a", "needs": ["b"]}]
    ],
)
def test_invalid_spec(spec):
    with pytest.raises(ValueError):
        validate(spec)


def test_prior_step_only():
    steps = validate(
        {"name": "x", "rules": "r", "steps": ["a", {"id": "b", "text": "b", "needs": ["step-1"]}]}
    )
    assert steps[0]["id"] == steps[1]["needs"][0]


def test_context():
    assert not render([], 1000, None, 1)
    assert not render(["a" * 900], 500, None, 1)
    assert "甲" in render(["甲"], 500, None, 1)
    assert render(["甲"], 500, "a", 1).startswith(HEADER)
    lines = ["约束#1 " + "甲" * 500, "乙" * 70, "丙" * 70]
    first = render(lines, 650, "abc", 1)
    assert size(first) <= 650 and "下一页" in first
    assert "页码超出" in render(lines, 650, "abc", 100)
    assert "末页" in render(["a" * 170, "b" * 170], 600, "abc", 2)
