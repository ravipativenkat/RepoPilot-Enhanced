"""Local-only request protection.

- Host header must be localhost / 127.0.0.1 / ::1 (blocks DNS-rebinding).
- State-changing requests must carry ``X-RepoPilot-Client: web`` and, when an
  Origin header is present, come from an allowed frontend origin.
- If ``REPOPILOT_API_TOKEN`` is configured, every request must also send it.
"""

import hmac
import time
from collections import deque
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings

CLIENT_HEADER = "X-RepoPilot-Client"
API_TOKEN_HEADER = "X-API-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}
MAX_DECLARED_BODY_BYTES = 5 * 1024 * 1024
MUTATION_WINDOW_SECONDS = 60
MAX_MUTATIONS_PER_WINDOW = 120
_mutation_times: dict[str, deque[float]] = {}
_mutation_lock = Lock()


def _hostname(host_header: str) -> str:
    host = host_header.strip().lower()
    if host.startswith("["):
        return host[1:].split("]", 1)[0]
    return host.rsplit(":", 1)[0] if ":" in host else host


class LocalRequestGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        settings = get_settings()

        def guarded_response(response: JSONResponse) -> JSONResponse:
            _add_security_headers(response)
            return response

        if _hostname(request.headers.get("host", "")) not in LOCAL_HOSTNAMES:
            return guarded_response(JSONResponse({"detail": "RepoPilot only accepts local requests."}, status_code=403))

        if request.method not in SAFE_METHODS:
            if request.headers.get(CLIENT_HEADER) != "web":
                return guarded_response(JSONResponse(
                    {"detail": f"Missing required header {CLIENT_HEADER}."}, status_code=403
                ))
            origin = request.headers.get("origin")
            if origin and origin.rstrip("/") not in settings.allowed_origin_list:
                return guarded_response(JSONResponse({"detail": "Origin is not allowed."}, status_code=403))
            declared_length = request.headers.get("content-length")
            if declared_length:
                try:
                    if int(declared_length) > MAX_DECLARED_BODY_BYTES:
                        return guarded_response(JSONResponse({"detail": "Request body is larger than the 5 MiB limit."}, status_code=413))
                except ValueError:
                    return guarded_response(JSONResponse({"detail": "Invalid Content-Length header."}, status_code=400))
            now = time.monotonic()
            client_key = request.client.host if request.client else "unknown"
            with _mutation_lock:
                history = _mutation_times.setdefault(client_key, deque())
                while history and now - history[0] >= MUTATION_WINDOW_SECONDS:
                    history.popleft()
                if len(history) >= MAX_MUTATIONS_PER_WINDOW:
                    response = guarded_response(JSONResponse({"detail": "Too many state-changing requests. Wait a minute and try again."}, status_code=429))
                    response.headers["Retry-After"] = str(max(1, int(MUTATION_WINDOW_SECONDS - (now - history[0]))))
                    return response
                history.append(now)

        if settings.api_token:
            supplied = request.headers.get(API_TOKEN_HEADER, "")
            if not hmac.compare_digest(supplied, settings.api_token):
                return guarded_response(JSONResponse({"detail": "Invalid or missing API token."}, status_code=401))

        response = await call_next(request)
        _add_security_headers(response)
        return response


def _add_security_headers(response) -> None:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cache-Control"] = "no-store"
