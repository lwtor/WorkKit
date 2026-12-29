"""Transport-only request parsing and loopback HTTP handlers."""

import json
import secrets
import sqlite3
from http.server import BaseHTTPRequestHandler

from workkit_app.diagnostics import ValidationError, report


def decode_request(raw: bytes) -> dict[str, object]:
    try:
        request = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValidationError("请求格式错误") from None
    if not isinstance(request, dict) or not isinstance(request.get("op"), str):
        raise ValidationError("需要指定操作")
    if not isinstance(request.get("body", ""), str):
        raise ValidationError("正文必须是文本")
    return request


def make_handler(token, local_only, page, dispatch):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def allowed(self):
            return self.headers.get("Host") == self.server.authority

        def respond(self, status, data, mime="application/json"):
            data = (
                data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            )
            self.send_response(status)
            self.send_header("X-WorkKit-Mode", "local" if local_only else "full")
            for k, v in {
                "Content-Type": mime + "; charset=utf-8",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-"
                + token
                + "'; connect-src 'self'; img-src data:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
            }.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if (
                self.allowed()
                and self.path == "/workkit-ready"
                and hasattr(self.server, "instance")
            ):
                return self.respond(200, self.server.instance, "text/plain")
            if (
                not self.allowed()
                or self.path != "/"
                or self.headers.get("Sec-Fetch-Site") == "cross-site"
            ):
                return self.respond(404, {})
            self.respond(200, page(), "text/html")

        def do_POST(self):
            if (
                not self.allowed()
                or self.path != "/api"
                or self.headers.get("Origin") != "http://" + self.server.authority
                or not secrets.compare_digest(self.headers.get("X-WorkKit", ""), token)
            ):
                return self.respond(403, {"error": "刷新页面后重试"})
            try:
                n = int(self.headers.get("Content-Length", 0))
                if not 0 < n < 300000:
                    raise ValidationError("请求长度超限")
                request = decode_request(self.rfile.read(n))
                result = dispatch(request)
                self.respond(200, result)
            except (KeyError, sqlite3.IntegrityError):
                self.respond(400, {"error": "请求字段缺失或记录冲突"})
            except ValueError as exc:
                self.respond(400, {"error": str(exc)[:140]})
            except Exception as exc:
                report("dashboard", exc)
                self.respond(500, {"error": "操作未完成，请检查本机配置或刷新重试"})

    return Handler
