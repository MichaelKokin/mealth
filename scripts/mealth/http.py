"""Small HTTPS helper on the standard library, so the dashboard needs nothing installed."""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import USER_AGENT


class ApiError(RuntimeError):
    def __init__(self, status: int, message: str = "", retry_after: int | None = None):
        super().__init__(f"HTTP {status} {message}".strip())
        self.status = status
        self.retry_after = retry_after


def request(url: str, *, method: str = "GET", form: dict | None = None, headers: dict | None = None,
            bearer: str | None = None, timeout: float = 30, as_text: bool = False):
    """GET or POST; JSON (or text) back. Errors become ApiError with the status and any Retry-After."""
    sent = {"Accept": "application/json", "User-Agent": USER_AGENT, **(headers or {})}
    data = None
    if bearer:
        sent["Authorization"] = "Bearer " + bearer
    if form is not None:
        data = urlencode(form).encode()
        sent["Content-Type"] = "application/x-www-form-urlencoded"
        method = "POST" if method == "GET" else method
    try:
        with urlopen(Request(url, data=data, headers=sent, method=method), timeout=timeout) as response:
            body = response.read()
    except HTTPError as error:
        retry = error.headers.get("Retry-After") if error.headers else None
        raise ApiError(error.code, _oauth_error(error),
                       int(retry) if retry and retry.isdigit() else None) from None
    except (URLError, TimeoutError) as error:
        raise ApiError(0, "network: " + str(getattr(error, "reason", error))) from None
    text = body.decode("utf-8")
    return text if as_text else json.loads(text)


def _oauth_error(error) -> str:
    """Only a short machine error name, never the response body (it may echo a token)."""
    try:
        name = json.loads(error.read()).get("error")
    except (OSError, ValueError, AttributeError):
        return ""
    return name if isinstance(name, str) and name.replace("_", "").isalnum() and len(name) < 40 else ""
