"""MEALTH as a local MCP server (stdio), so a chat in Claude Desktop or Claude Code can log to it.

    python3 -m mealth mcp          (started by the chat app, never by hand)

Tools: log_food, log_weight, log_measurement, add_journal_mark, get_today_summary. Every write goes through the same
code as the page (food_log, inbox.weight_rows, body.entries, journal.mark), with the source «chat». Nothing listens on
a port: the chat app starts this process and talks to it over stdin and stdout. Logs go to stderr only.

Add it to Claude Desktop (claude_desktop_config.json) or Claude Code (`claude mcp add`), see SKILL.md.

A ChatGPT connector is for later: ChatGPT reaches only remote MCP servers over HTTPS, so it would need an endpoint
reachable from the internet with sign-in in front of it. MEALTH keeps everything on this Mac, so it is not built.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from . import __version__, body, food_log, inbox, journal
from .config import Config
from .metrics import MEASUREMENTS
from .store import Store

PROTOCOL = "2025-06-18"
SOURCE = "chat"

TOOLS = [
    {"name": "log_food", "description": "Log what was eaten on a day: calories and optionally protein, fat, fiber and a target. "
     "Day is YYYY-MM-DD, at most 14 days back; omit for today. Mark final when the day's eating is complete.",
     "inputSchema": {"type": "object", "properties": {
         "kcal": {"type": "number"}, "protein": {"type": "number"}, "fat": {"type": "number"}, "fiber": {"type": "number"},
         "target": {"type": "number"}, "day": {"type": "string"}, "final": {"type": "boolean"}}, "required": ["kcal"]}},
    {"name": "log_weight", "description": "Log body weight in kilograms for a day (YYYY-MM-DD, at most 14 days back; omit for today).",
     "inputSchema": {"type": "object", "properties": {"kg": {"type": "number"}, "day": {"type": "string"}}, "required": ["kg"]}},
    {"name": "log_measurement", "description": "Log tape measurements in centimetres: " + ", ".join(MEASUREMENTS) + ". Day YYYY-MM-DD; omit for today.",
     "inputSchema": {"type": "object", "properties": {"values": {"type": "object", "additionalProperties": {"type": "number"}},
                                                      "day": {"type": "string"}}, "required": ["values"]}},
    {"name": "add_journal_mark", "description": "Mark a habit on a day in the day journal: " + ", ".join(journal.HABITS)
     + ". value false clears it. Day YYYY-MM-DD; omit for today.",
     "inputSchema": {"type": "object", "properties": {"habit": {"type": "string", "enum": list(journal.HABITS)},
                                                      "value": {"type": "boolean"}, "day": {"type": "string"}}, "required": ["habit"]}},
    {"name": "get_today_summary", "description": "Today's numbers as MEALTH has them: steps, sleep, resting pulse, weight, "
     "calories eaten, journal marks. Read only.", "inputSchema": {"type": "object", "properties": {}}},
]
SUMMARY = ("steps", "sleep_minutes", "resting_hr", "hrv", "weight", "body_fat", "eaten_kcal", "active_kcal")


class ToolError(ValueError):
    pass


def _today(config) -> str:
    return datetime.now(config.tz).date().isoformat()


def call(name: str, args: dict, store: Store, config) -> dict:
    """One tool call. Returns what was saved; ToolError when the input cannot be used."""
    if not isinstance(args, dict):
        raise ToolError("arguments must be an object")
    day = args.get("day") or _today(config)
    try:
        if name == "log_food":
            values = {key: args[key] for key in ("kcal", "protein", "fat", "fiber", "target") if args.get(key) is not None}
            rows = food_log.entries(day, values, SOURCE, config.tz, final=bool(args.get("final")), via="chat")
        elif name == "log_weight":
            rows = inbox.weight_rows(day, args.get("kg"), SOURCE, config.tz)
            rows = [{key: value for key, value in row.items() if value is not None} for row in rows]
        elif name == "log_measurement":
            values = args.get("values")
            if not isinstance(values, dict) or set(values) - set(MEASUREMENTS):
                raise ToolError("values: " + ", ".join(MEASUREMENTS))
            rows = body.entries(day, values, SOURCE, config.tz)
        elif name == "add_journal_mark":
            entry = journal.mark(journal.path_for(config), config.tz, day, args.get("habit"), args.get("value", True))
            return {"day": day, "marks": entry.get("marks", [])}
        elif name == "get_today_summary":
            return summary(store, config)
        else:
            raise ToolError("unknown tool")
    except ToolError:
        raise
    except (ValueError, TypeError) as error:
        raise ToolError(str(error) or "invalid input") from None
    rows = [row for row in rows if row["metric"] not in config.skipped()]
    store.add(rows)
    return {"saved": {row["metric"]: row["value"] for row in rows}, "day": day, "source": SOURCE}


def summary(store: Store, config) -> dict:
    today = _today(config)
    out = {"day": today, "numbers": {}}
    for row in store.latest(config.prefer, config.highest):
        if row["metric"] in SUMMARY:
            out["numbers"][row["metric"]] = {"value": row["value"], "unit": row.get("unit"), "day": row["day"], "source": row["source"]}
    marks = journal.journal(journal.path_for(config)).get(today) or {}
    out["journal"] = marks.get("marks", [])
    return out


def handle(message: dict, store: Store, config) -> dict | None:
    """One JSON-RPC message in, one reply out (None for a notification)."""
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "mealth", "version": __version__}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = message.get("params") or {}
        try:
            outcome = call(params.get("name"), params.get("arguments") or {}, store, config)
            result = {"content": [{"type": "text", "text": json.dumps(outcome, ensure_ascii=False)}], "isError": False}
        except ToolError as error:
            result = {"content": [{"type": "text", "text": "Not saved: " + str(error)}], "isError": True}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "Method not found"}}
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def serve(config: Config | None = None, stdin=sys.stdin, stdout=sys.stdout) -> None:
    config = config or Config()
    store = Store(config.store_path, skip=config.skipped())
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            config.refresh()
            reply = handle(message, store, config) if isinstance(message, dict) else None
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()


def snippet(config, python: str = sys.executable) -> dict:
    """The block the person pastes into claude_desktop_config.json (Claude Code: `claude mcp add mealth -- …`)."""
    return {"mcpServers": {"mealth": {"command": python, "args": ["-m", "mealth", "mcp"],
                                      "env": {"MEALTH_HOME": str(config.root), "PYTHONPATH": str(Path(__file__).resolve().parent.parent)}}}}
