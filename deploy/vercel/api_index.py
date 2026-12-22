import os, sys
from urllib.parse import parse_qsl, urlencode
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))
from app import app as _fastapi  # noqa: E402


async def app(scope, receive, send):
    """Vercel rewrites /api/<path> to this function as /api/index?p=<path>; restore the real path for FastAPI."""
    if scope["type"] == "http":
        q = parse_qsl(scope.get("query_string", b"").decode(), keep_blank_values=True)
        p = next((v for k, v in q if k == "p"), None)
        if p is not None:
            rest = [(k, v) for k, v in q if k != "p"]
            scope = dict(scope, path="/api/" + p.lstrip("/"), raw_path=("/api/" + p.lstrip("/")).encode(), query_string=urlencode(rest).encode())
    await _fastapi(scope, receive, send)
