import pytest

from workkit_app.diagnostics import ValidationError
from workkit_app.interfaces.http_routes import decode_request


@pytest.mark.parametrize(
    "raw", [b"[]", b"{}", b'{"op":[]}', b'{"op":"memory","body":123}', b"\xff", b"{"]
)
def test_invalid_requests(raw):
    with pytest.raises(ValidationError):
        decode_request(raw)


def test_allowed_envelope():
    assert decode_request(b'{"op":"state"}') == {"op": "state"}
