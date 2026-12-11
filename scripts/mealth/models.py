"""The model the person chose for the agent's parts: one interface for four kinds of model.

    claude_code — the Claude Code subscription, headless: `claude -p` (prompt on stdin, JSON out)
    codex       — the Codex subscription: `codex exec` (prompt on stdin, the last message to a file)
    api         — the person's own key for Anthropic or OpenAI, kept in the macOS Keychain («MEALTH Model»)
    ollama      — a model running on this Mac (http://127.0.0.1:11434)

Every adapter takes a task (instructions and the facts, as text) and gives back the same shape:

    {"ok": True, "text": "…", "data": {…} or None, "model": "…", "seconds": 1.2,
     "tokens": {"in": 120, "out": 40} or None, "cost_usd": 0.0031 or None}

`data` is the reply's JSON when the task asked for JSON and the reply holds it. Tokens and cost appear only when the
provider reports them; MEALTH never guesses a price. With no model set, nothing here is called, and the parts that need
a model say so on the page. The key itself never goes into mealth.json, a log, the page or a reply: only «saved».
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import USER_AGENT, keychain

KINDS = ("claude_code", "codex", "api", "ollama")
VENDORS = ("anthropic", "openai")
KEY_SERVICE = keychain.service_name("Model")
OLLAMA = "http://127.0.0.1:11434"
TIMEOUT = 180
HELLO = "Reply with the single word: hello"


class ModelError(RuntimeError):
    """`reason` is a short key the page and the setup turn into words: missing, not_installed, no_key, timeout,
    refused, network, bad_reply."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}".strip(": "))
        self.reason = reason


def choice(config) -> dict | None:
    """The chosen model from mealth.json ({kind, vendor?, name?}), or None. Never holds a key."""
    value = config.data.get("model")
    if not isinstance(value, dict) or value.get("kind") not in KINDS:
        return None
    return {key: value[key] for key in ("kind", "vendor", "name", "demo") if value.get(key) is not None}


def choose(config, kind: str, vendor: str | None = None, name: str | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError("kind")
    if kind == "api" and vendor not in VENDORS:
        raise ValueError("vendor")
    if name is not None and (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,80}", name)):
        raise ValueError("name")
    config.data["model"] = {key: value for key, value in {"kind": kind, "vendor": vendor if kind == "api" else None,
                                                           "name": name}.items() if value}
    config.save()
    return choice(config)


def forget(config) -> None:
    config.data.pop("model", None)
    config.save()


# ——— The key, in the Keychain only ———

def save_key(vendor: str, key: str, run=subprocess.run) -> None:
    if vendor not in VENDORS:
        raise ValueError("vendor")
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_\-]{20,200}", key.strip()):
        raise ValueError("key")
    keychain.save(KEY_SERVICE, vendor, {"key": key.strip()}, run=run)


def has_key(vendor: str, run=subprocess.run) -> bool:
    try:
        return keychain.exists(KEY_SERVICE, vendor, run=run)
    except keychain.KeychainError:
        return False


def delete_key(vendor: str, run=subprocess.run) -> bool:
    return keychain.delete(KEY_SERVICE, vendor, run=run)


def _key(vendor: str, run=subprocess.run) -> str:
    try:
        stored = keychain.load(KEY_SERVICE, vendor, run=run)
    except keychain.KeychainError as error:
        raise ModelError("no_key", str(error)) from None
    if not stored or not stored.get("key"):
        raise ModelError("no_key")
    return stored["key"]


# ——— Small helpers ———

def _json_in(text: str):
    """The first JSON object in a reply (bare, or in a ```json fence), or None."""
    if not isinstance(text, str):
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = [fenced.group(1)] if fenced else []
    start = text.find("{")
    if start >= 0:
        candidates.append(text[start:text.rfind("}") + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except ValueError:
            continue
    return None


def post_json(url: str, body: dict | None, headers: dict, timeout: float, method: str = "POST") -> dict:
    """JSON over HTTP. Errors say only the status: a reply body may echo the request, and so the key."""
    data = json.dumps(body).encode() if body is not None else None
    sent = {"Accept": "application/json", "User-Agent": USER_AGENT, **headers}
    if data is not None:
        sent["Content-Type"] = "application/json"
    try:
        with urlopen(Request(url, data=data, headers=sent, method=method), timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise ModelError("refused", f"HTTP {error.code}") from None
    except (URLError, TimeoutError, OSError) as error:
        reason = "timeout" if isinstance(error, TimeoutError) or "timed out" in str(error) else "network"
        raise ModelError(reason) from None
    except ValueError:
        raise ModelError("bad_reply") from None


def _result(text, model, started, tokens=None, cost=None, want_json=False) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise ModelError("bad_reply")
    return {"ok": True, "text": text.strip(), "data": _json_in(text) if want_json else None, "model": model,
            "seconds": round(time.monotonic() - started, 2), "tokens": tokens, "cost_usd": cost}


# ——— The four adapters ———

def _claude_code(prompt, chosen, timeout, run, want_json, **_):
    tool = shutil.which("claude")
    if not tool:
        raise ModelError("not_installed", "claude")
    command = [tool, "-p", "--output-format", "json"] + (["--model", chosen["name"]] if chosen.get("name") else [])
    started = time.monotonic()
    try:
        done = run(command, input=prompt.encode("utf-8"), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ModelError("timeout") from None
    except OSError:
        raise ModelError("not_installed", "claude") from None
    if done.returncode:
        raise ModelError("refused", f"exit {done.returncode}")
    try:
        reply = json.loads(done.stdout.decode("utf-8"))
    except ValueError:
        raise ModelError("bad_reply") from None
    if reply.get("is_error"):
        raise ModelError("refused", str(reply.get("subtype") or "error")[:40])
    usage = reply.get("usage") or {}
    tokens = {"in": usage.get("input_tokens"), "out": usage.get("output_tokens")} if usage else None
    return _result(reply.get("result"), chosen.get("name") or "Claude Code", started, tokens, reply.get("total_cost_usd"), want_json)


def _codex(prompt, chosen, timeout, run, want_json, **_):
    tool = shutil.which("codex")
    if not tool:
        raise ModelError("not_installed", "codex")
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as folder:
        last = Path(folder) / "last.txt"
        command = [tool, "exec", "--skip-git-repo-check", "--output-last-message", str(last)] + \
            (["--model", chosen["name"]] if chosen.get("name") else []) + ["-"]
        try:
            done = run(command, input=prompt.encode("utf-8"), capture_output=True, timeout=timeout, cwd=folder)
        except subprocess.TimeoutExpired:
            raise ModelError("timeout") from None
        except OSError:
            raise ModelError("not_installed", "codex") from None
        if done.returncode:
            raise ModelError("refused", f"exit {done.returncode}")
        text = last.read_text(encoding="utf-8") if last.is_file() else ""
    return _result(text, chosen.get("name") or "Codex", started, want_json=want_json)


def _api(prompt, chosen, timeout, run, want_json, http=post_json, **_):
    vendor, name = chosen.get("vendor"), chosen.get("name")
    if not name:
        raise ModelError("missing", "model name")
    key = _key(vendor, run)
    started = time.monotonic()
    if vendor == "anthropic":
        reply = http("https://api.anthropic.com/v1/messages", {"model": name, "max_tokens": 4096,
                                                               "messages": [{"role": "user", "content": prompt}]},
                     {"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout)
        text = "".join(part.get("text", "") for part in reply.get("content") or [] if isinstance(part, dict))
        usage = reply.get("usage") or {}
        tokens = {"in": usage.get("input_tokens"), "out": usage.get("output_tokens")} if usage else None
    else:
        reply = http("https://api.openai.com/v1/chat/completions", {"model": name, "messages": [{"role": "user", "content": prompt}]},
                     {"Authorization": "Bearer " + key}, timeout)
        choices = reply.get("choices") or [{}]
        text = ((choices[0] or {}).get("message") or {}).get("content")
        usage = reply.get("usage") or {}
        tokens = {"in": usage.get("prompt_tokens"), "out": usage.get("completion_tokens")} if usage else None
    return _result(text, name, started, tokens, None, want_json)


def _ollama(prompt, chosen, timeout, run, want_json, http=post_json, **_):
    name = chosen.get("name")
    if not name:
        raise ModelError("missing", "model name")
    started = time.monotonic()
    reply = http(OLLAMA + "/api/generate", {"model": name, "prompt": prompt, "stream": False,
                                           **({"format": "json"} if want_json else {})}, {}, timeout)
    tokens = {"in": reply.get("prompt_eval_count"), "out": reply.get("eval_count")} if "eval_count" in reply else None
    return _result(reply.get("response"), name, started, tokens, 0.0 if tokens else None, want_json)


ADAPTERS = {"claude_code": _claude_code, "codex": _codex, "api": _api, "ollama": _ollama}


def task_prompt(task) -> str:
    """A task file (data/daily-task.json and the like) or a dict becomes the prompt: its steps, then its facts."""
    if isinstance(task, (str, Path)) and Path(task).is_file():
        task = json.loads(Path(task).read_text(encoding="utf-8"))
    if isinstance(task, str):
        return task
    steps = "\n".join(f"{i}. {step}" for i, step in enumerate(task.get("steps") or [], 1))
    facts = {key: value for key, value in task.items() if key != "steps"}
    return (steps + "\n\n" if steps else "") + "Facts (JSON):\n" + json.dumps(facts, ensure_ascii=False, indent=1) + \
        "\n\nAnswer with one JSON object."


def ask(config, task, *, timeout: float = TIMEOUT, want_json: bool = True, run=subprocess.run, http=post_json) -> dict:
    """Runs the task on the chosen model. ModelError says why it could not."""
    chosen = choice(config)
    if not chosen:
        raise ModelError("missing")
    if chosen.get("demo"):
        raise ModelError("refused", "demo")  # the demo shows a model but never calls one
    return ADAPTERS[chosen["kind"]](task_prompt(task), chosen, timeout, run, want_json, http=http)


def hello(config, run=subprocess.run, http=post_json, timeout: float = 90) -> dict:
    """The setup's test: a tiny call that should answer «hello». The outcome goes to data/model.json (no secrets)."""
    from . import labs
    try:
        reply = ask(config, HELLO, timeout=timeout, want_json=False, run=run, http=http)
        outcome = {"ok": "hello" in reply["text"].lower(), "model": reply["model"], "seconds": reply["seconds"],
                   "tokens": reply["tokens"], "cost_usd": reply["cost_usd"]}
        if not outcome["ok"]:
            outcome["reason"] = "bad_reply"
    except ModelError as error:
        outcome = {"ok": False, "reason": error.reason}
    outcome["at"] = labs.now()
    labs.write_private(config.data_dir / "model.json", outcome)
    return outcome


def ollama_models(http=post_json) -> list:
    """The models already pulled into Ollama on this Mac, or [] when Ollama is not running."""
    try:
        reply = http(OLLAMA + "/api/tags", None, {}, 5, method="GET")
    except ModelError:
        return []
    return sorted(item["name"] for item in reply.get("models") or [] if isinstance(item, dict) and item.get("name"))


def api_models(vendor: str, run=subprocess.run, http=post_json) -> list:
    """The vendor's own list of models for this key, so the setup never guesses a name."""
    key = _key(vendor, run)
    if vendor == "anthropic":
        reply = http("https://api.anthropic.com/v1/models?limit=50", None, {"x-api-key": key, "anthropic-version": "2023-06-01"}, 20, method="GET")
    else:
        reply = http("https://api.openai.com/v1/models", None, {"Authorization": "Bearer " + key}, 20, method="GET")
    return sorted(item["id"] for item in reply.get("data") or [] if isinstance(item, dict) and item.get("id"))


def available(run=subprocess.run, http=post_json) -> dict:
    """What this Mac has: which command-line tools are installed and which Ollama models are pulled."""
    return {"claude_code": bool(shutil.which("claude")), "codex": bool(shutil.which("codex")),
            "ollama": ollama_models(http), "keys": {vendor: has_key(vendor, run) for vendor in VENDORS}}


def status(config, run=subprocess.run) -> dict:
    """For the Agent tab: the choice, the last test, and whether a key is saved (never the key)."""
    chosen = choice(config)
    try:
        test = json.loads((config.data_dir / "model.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        test = None
    key = None
    if chosen and chosen["kind"] == "api":
        key = True if chosen.get("demo") else has_key(chosen["vendor"], run)
    return {"choice": chosen, "test": test, "key_saved": key}
