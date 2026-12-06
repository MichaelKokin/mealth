"""OAuth 2.0 authorization code flow on this Mac, for Oura, WHOOP and Withings.

The person registers their own developer app with the vendor, with the redirect address
http://localhost:8781/callback, and runs `python3 -m mealth connect <source>` in their own Terminal. The Client ID
and Client Secret are typed there (the secret is hidden), the browser opens the vendor's consent page, and the
tokens go straight into the Keychain. The agent never sees them.

All three vendors rotate the refresh token: each refresh returns a new one and the old one stops working. So a
refresh is done under a file lock, and the new token is saved before anything else happens. A Mac in a short
"dark wake" may lose the reply, so a background refresh waits for a full wake.
"""
from __future__ import annotations

import base64
import fcntl
import getpass
import hashlib
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from . import keychain
from .http import ApiError, request

ACCOUNT = "oauth"
CALLBACK_PATH = "/callback"
WAIT_SECONDS = 600


class NeedsAuthorization(RuntimeError):
    """No saved tokens, or the vendor refused the saved refresh token: run `connect` again."""


class RefreshDeferred(RuntimeError):
    """The Mac is in a dark wake; try again later rather than risk losing a rotated token."""


def redirect_uri(port: int) -> str:
    return f"http://localhost:{port}{CALLBACK_PATH}"


def pkce_pair() -> tuple:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def authorize_url(provider: dict, client_id: str, redirect: str, state: str, challenge: str | None) -> str:
    params = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect,
              "scope": provider["scopes"], "state": state}
    if challenge and provider.get("pkce"):
        params.update(code_challenge=challenge, code_challenge_method="S256")
    return provider["authorize_url"] + "?" + urlencode(params)


def _tokens(provider: dict, reply) -> dict:
    body = reply
    if provider.get("style") == "withings":
        if not isinstance(reply, dict) or reply.get("status") != 0:
            raise ApiError(400, "withings_status_%s" % (reply.get("status") if isinstance(reply, dict) else "?"))
        body = reply.get("body") or {}
    if not body.get("access_token") or not body.get("refresh_token"):
        raise ApiError(400, "incomplete_token_response")
    return {"access_token": body["access_token"], "refresh_token": body["refresh_token"],
            "expires_at": int(time.time()) + int(body.get("expires_in") or 3600)}


def exchange_code(provider: dict, client: dict, code: str, redirect: str, verifier: str | None, post=request):
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect,
            "client_id": client["client_id"], "client_secret": client["client_secret"]}
    if provider.get("style") == "withings":
        form["action"] = "requesttoken"
    if verifier and provider.get("pkce"):
        form["code_verifier"] = verifier
    return _tokens(provider, post(provider["token_url"], form=form, timeout=60))


def refresh(provider: dict, credentials: dict, post=request) -> dict:
    form = {"grant_type": "refresh_token", "refresh_token": credentials["refresh_token"],
            "client_id": credentials["client_id"], "client_secret": credentials["client_secret"]}
    form.update(provider.get("refresh_extra", {}))
    if provider.get("style") == "withings":
        form["action"] = "requesttoken"
    return _tokens(provider, post(provider["token_url"], form=form, timeout=60))


def full_wake(run=subprocess.run) -> bool:
    """False during a dark wake (Power Nap): a refresh then could lose the rotated token."""
    try:
        state = run(["/usr/bin/pmset", "-g", "systemstate"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    for line in state.splitlines():
        if line.startswith("Current System Capabilities are:"):
            return "Graphics" in line.split(":", 1)[1].split()
    return True


def access_token(provider: dict, lock_dir: Path, *, store=keychain, post=request, wake=full_wake) -> str:
    """A valid access token, refreshing it when it expires within two minutes."""
    service = keychain.service_name(provider["label"])
    lock_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(lock_dir / f".{provider['name']}.lock", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(descriptor, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        credentials = store.load(service, ACCOUNT)
        if not credentials or not credentials.get("refresh_token"):
            raise NeedsAuthorization(provider["name"])
        if credentials.get("expires_at", 0) > time.time() + 120:
            return credentials["access_token"]
        if not wake():
            raise RefreshDeferred(provider["name"])
        try:
            fresh = refresh(provider, credentials, post=post)
        except ApiError as error:
            if error.status in (400, 401):
                raise NeedsAuthorization(provider["name"]) from None
            raise
        credentials.update(fresh)
        store.save(service, ACCOUNT, credentials)
        return credentials["access_token"]


class _Callback(HTTPServer):
    def __init__(self, port, state):
        super().__init__(("127.0.0.1", port), _Handler)
        self.expected_state = state
        self.port = port
        self.result = None
        self.done = threading.Event()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        route = urlsplit(self.path)
        hosts = {f"localhost:{self.server.port}", f"127.0.0.1:{self.server.port}"}
        if self.headers.get("Host") not in hosts or route.path != CALLBACK_PATH:
            self._reply(404, "Not found")
            return
        query = parse_qs(route.query)
        if query.get("state", [""])[0] != self.server.expected_state:
            self._reply(400, "This link does not belong to the current connection. Start again in Terminal.")
            return
        if "error" in query or not query.get("code", [""])[0]:
            self.server.result = ("error", query.get("error", ["denied"])[0][:40])
            self._reply(400, "Access was not granted. You can close this tab.")
        else:
            self.server.result = ("code", query["code"][0])
            self._reply(200, "Done. Return to Terminal; you can close this tab.")
        self.server.done.set()

    def _reply(self, status, text):
        body = ("<!doctype html><meta charset=utf-8><title>MEALTH</title>"
                f"<p style='font:18px system-ui;margin:3em'>{text}</p>").encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def parse_pasted(address: str, state: str) -> str:
    query = parse_qs(urlsplit(address.strip()).query)
    if query.get("state", [""])[0] != state:
        raise NeedsAuthorization("The pasted address is from another attempt")
    code = query.get("code", [""])[0]
    if not code:
        raise NeedsAuthorization("The pasted address has no code: " + query.get("error", ["no code"])[0][:40])
    return code


def connect(provider: dict, port: int, paste: bool = False, *, redirect: str | None = None, ask=input,
            ask_secret=getpass.getpass, store=keychain, post=request, opener=webbrowser.open) -> None:
    """Interactive: run in the person's own Terminal."""
    if not sys.stdin.isatty() and ask is input:
        raise SystemExit("Run this in your own Terminal: it asks for the Client Secret, which only you should type.")
    service = keychain.service_name(provider["label"])
    saved = store.load(service, ACCOUNT) or {}
    if redirect and not paste:
        raise SystemExit("A custom redirect address works only with --paste.")
    redirect = redirect or redirect_uri(port)
    print(f"Redirect URL registered in your {provider['label']} developer app must be exactly: {redirect}")
    if saved.get("client_id") and ask("Use the saved Client ID and Secret? [Y/n] ").strip().lower() in ("", "y", "yes"):
        client = {"client_id": saved["client_id"], "client_secret": saved["client_secret"]}
    else:
        client = {"client_id": ask("Client ID: ").strip(), "client_secret": ask_secret("Client Secret (hidden): ").strip()}
    if not client["client_id"] or not client["client_secret"]:
        raise SystemExit("Client ID and Client Secret are both needed.")
    state = secrets.token_urlsafe(24)
    verifier, challenge = pkce_pair()
    url = authorize_url(provider, client["client_id"], redirect, state, challenge)
    if paste:
        print("Open this address, allow access, then copy the whole address of the page you land on:\n" + url)
        code = parse_pasted(ask("Paste it here: "), state)
    else:
        try:
            server = _Callback(port, state)
        except OSError as error:
            if error.errno in (48, 98):
                raise SystemExit(f"Port {port} is already used by another program. Set \"callback_port\" in "
                                 "mealth.json to a free port and register that redirect address with the vendor, "
                                 "or use --paste.") from None
            raise
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print("Opening the consent page. If it does not open, visit:\n" + url)
        opener(url)
        if not server.done.wait(WAIT_SECONDS):
            server.shutdown()
            raise SystemExit("No answer within 10 minutes. Run connect again.")
        server.shutdown()
        kind, value = server.result
        if kind != "code":
            raise SystemExit(f"{provider['label']} did not grant access ({value}).")
        code = value
    tokens = exchange_code(provider, client, code, redirect, verifier, post=post)
    store.save(service, ACCOUNT, {**client, **tokens})
    print(f"Saved to the Keychain as «{service}». Next: python3 -m mealth sync {provider['name']}")
