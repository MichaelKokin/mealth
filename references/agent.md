# The agent: setup, model, storage, daily run, chat connector

Everything here is on the **Agent** tab of the page, and in Terminal. Every step can be skipped and changed later.

## Setup

```
python3 -m mealth setup              # all eight steps, one question at a time
python3 -m mealth setup --step model # one step
```

Steps: language and name · devices · questionnaire · storage and backup · model · daily run · Mac app · summary.
Enter keeps a value, «-» skips a step. The page runs the same steps in a dialog («Start setup» on the Agent tab).
The state is in `mealth.json` under `setup`; nothing secret is ever written there.

## Where the data lives

- A new person: `~/Library/Application Support/MEALTH` (setup creates it, 0700).
- An existing project keeps working where it is: the current folder wins when it has a `mealth.json`.
- `MEALTH_HOME=/some/folder` overrides both.

## Model

| Choice | How it is called | Secret |
|---|---|---|
| Claude Code | `claude -p --output-format json`, the task on stdin | none (the person's own sign-in to Claude Code) |
| Codex | `codex exec --skip-git-repo-check --output-last-message FILE -` | none (the person's own sign-in to Codex) |
| Own API key | Anthropic `/v1/messages` or OpenAI `/v1/chat/completions` | the key, in the Keychain only |
| Ollama | `http://127.0.0.1:11434/api/generate` | none; nothing leaves the Mac |

One interface for all four (`models.ask`): a task (file, text, or steps plus facts) in; `{ok, text, data, model,
seconds, tokens, cost_usd}` out; a timeout; tokens and cost only where the provider reports them (Claude Code gives
its own cost estimate; Ollama is 0; the APIs give tokens, and MEALTH does not invent a price).

```
python3 -m mealth model status       # the choice, the last test, whether a key is saved (never the key)
python3 -m mealth model test         # a tiny «hello» call
python3 -m mealth model available    # claude / codex installed, Ollama models, saved keys
```

Without a model, everything works: the page, sync, backup, the daily run. Only the overview text and reading new
documents say «no model chosen».

## Encrypted backup to iCloud Drive

- Off until the person turns it on. Then a random recovery key is made and kept in the Keychain.
- `python3 -m mealth backup key` shows it, in Terminal only, once the person wants to write it down.
- Each copy: `mealth.json`, `data/` and `records/` are packed **on the Mac**, encrypted with `/usr/bin/openssl`
  (AES-256-CBC, PBKDF2 200 000 rounds) and sealed with HMAC-SHA256; only the sealed file goes to
  `iCloud Drive/MEALTH Backup/`. The last 14 copies are kept. Nothing unencrypted is ever written to iCloud.
- Restore: `python3 -m mealth backup restore [name] [--to folder]` opens into a **new, empty** folder and never
  overwrites. A wrong key or a damaged file is refused.

## The daily run

`python3 -m mealth daily` runs, in this order, and logs each task as ok / skipped / error with a short reason in
`data/runs.json` (last 60 runs): device sync · chat inbox (`records/inbox.txt`: lines like «weight 81.4» or a food
line) · new lab files · new medical documents · follow-up dates reached · the overview (the model is called only when
something changed) · backup. `daily --check` is the older cheap check alone.

The Agent tab shows today's run, the last 14 days and the next run, with «Run now».

Scheduling it is the person's choice in setup («Run it every day»). Only after that yes:

```
python3 -m mealth services print     # shows local.mealth.daily with the chosen time
python3 -m mealth services install --yes
```

The job it writes (`~/Library/LaunchAgents/local.mealth.daily.plist`):

```xml
<plist version="1.0"><dict>
  <key>Label</key><string>local.mealth.daily</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>-m</string><string>mealth</string><string>daily</string>
  </array>
  <key>EnvironmentVariables</key><dict>
    <key>MEALTH_HOME</key><string>(the data folder)</string>
    <key>PYTHONPATH</key><string>(the scripts folder)</string>
  </dict>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>7</integer><key>Minute</key><integer>30</integer></dict>
</dict></plist>
```

Undo: `python3 -m mealth services uninstall`.

## Chat connector (MCP, stdio)

A local server the chat app starts; nothing listens on a port. Tools: `log_food`, `log_weight`, `log_measurement`,
`add_journal_mark`, `get_today_summary`. Writes go through the same code as the page, with the source «chat».

```
python3 -m mealth mcp --snippet      # prints the block below with this Mac's paths
```

Claude Desktop → Settings → Developer → Edit Config (`claude_desktop_config.json`), then restart it:

```json
{"mcpServers": {"mealth": {"command": "/usr/bin/python3", "args": ["-m", "mealth", "mcp"],
  "env": {"MEALTH_HOME": "(the data folder)", "PYTHONPATH": "(the scripts folder)"}}}}
```

Claude Code: `claude mcp add mealth -e MEALTH_HOME=… -e PYTHONPATH=… -- /usr/bin/python3 -m mealth mcp`.

**ChatGPT: later.** ChatGPT connects only to remote MCP servers over HTTPS. That needs an endpoint reachable from the
internet with sign-in (OAuth) in front of it, which goes against «everything stays on this Mac». Not built.

## What leaves this Mac

Nothing by default. Only: calls to the model the person chose (what a task needs, when something changed), the
encrypted backup if on, and device syncs that ask the person's own Oura / WHOOP / Withings / Garmin accounts.

## Remove everything

Agent tab → «Remove all MEALTH data» (a tick and the button), or `backup.remove_everything(config, "REMOVE")`:
deletes `data/`, `records/`, `mealth.json` and MEALTH's Keychain items. Encrypted copies in iCloud Drive stay until
the person deletes them in Finder.
