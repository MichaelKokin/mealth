# Medical record, Overview and the daily check

Everything here stays on the Mac: `data/medical.json`, `data/overview.json`, `data/daily.json` (mode 0600), never in
git. MEALTH quotes documents as written and adds no interpretation. It is not a medical opinion.

## The questionnaire

Asked at setup (SKILL.md, Step 1, question 7). Every field is optional. Store the answers as JSON:

```bash
python3 -m mealth medical profile --set - <<'EOF'
{"conditions": [{"name": "Hay fever", "since": "2012"}],
 "surgeries": [{"name": "Appendectomy", "date": "2008"}],
 "allergies": [{"name": "Grass pollen", "reaction": "sneezing"}],
 "medicines": [{"name": "Vitamin D3", "dose": "1000 IU", "schedule": "daily"}],
 "family": [{"relative": "Father", "condition": "High blood pressure"}],
 "vaccinations": [{"name": "Influenza", "date": "2026-10"}],
 "doctors": [{"name": "Dr. …", "specialty": "Family doctor", "clinic": "…"}],
 "goals": [{"text": "Sleep 7.5 hours"}]}
EOF
```

Unknown sections and fields are dropped, and so are empty items. The person can edit the answers under «Your answers»
on «Medical record».

## Documents

Discharge summaries, specialist reports, imaging and endoscopy reports, prescriptions and vaccination records go in
`records/medical` (PDF, JPG, PNG, HEIC). Lab results go in `records/labs` (`labs.md`).

1. `python3 -m mealth medical scan` reads new and changed files. It uses the lab reader: PDFKit for text PDFs and
   Vision for scans and photos. It needs the Command Line Tools.
2. `python3 -m mealth medical text FILE` prints the text, page by page.
3. For each document or visit, propose one entry:

```bash
python3 -m mealth medical propose visit.pdf --page 1 --json - <<'EOF'
{"date": "2026-07-24", "type": "visit", "title": "Check-up with the family doctor",
 "specialty": "Family medicine", "clinic": "…", "doctor": "…",
 "findings": ["Blood pressure 128/82 mmHg."],
 "conclusions": ["Routine check-up."],
 "instructions": ["Repeat fasting glucose and liver panel in 3 months."],
 "conditions": [], "medicines": [{"name": "…", "dose": "…"}], "vaccinations": [{"name": "…"}],
 "followups": [{"what": "Control visit", "due": "2027-03-15"}]}
EOF
```

- `type` is one of: `visit`, `specialist`, `discharge`, `imaging`, `endoscopy`, `prescription`, `vaccination`, `other`.
- `topic` (optional) files the entry under a body system: `liver`, `lipids`, `sugar`, `heart`, `vitamins`, `thyroid`,
  `stomach`, `bowel`, `gallbladder`, `kidney`, `allergy`, `lungs`, `joints`, `skin`, `medicines`, `vaccines`, `other`.
- `event` (optional) is `finding`, `treatment`, `exam` or `resolved`.
- Without `topic` and `event`, the rules in `topics.py` decide from the entry's own words.
- Copy `findings`, `conclusions`, `instructions`, `conditions`, the follow-up lines and the medicine names word for
  word from the document. Each line is checked against the file's text. A line that is not there is marked «a line is
  not in the file's text».
- Never turn a doctor's words into a diagnosis, never add a cause, and never give advice.

The entry waits in «To check» on «Medical record». Only the person confirms it, fixes it, or skips it. Until then it
appears nowhere else: not in the timeline, the lists, the dates, or «Overview».

**Dates the documents name.** Follow-ups come from the entry's `followups` and from instruction lines that name a
date. A date can be written out («by 15.03.2027») or given as an interval from the document's date. Intervals are
read in English, Russian and Spanish: «in 3 months», «через полгода», «en 6 meses». Dates that have passed are marked.

## Topics and «What matters now»

«Medical record» groups the confirmed entries and the lab tests by topic. Each topic shows a status, a strip of years
and the document's latest conclusion, quoted.

| Status | When the rules give it |
| --- | --- |
| `open` | a question from the labs, a date that passed with no later document or test, or a visit not booked in time |
| `watch` | a date within a year, or a finding or treatment in the last two years |
| `calm` | everything else |
| `past` | the topic ended with a `resolved` entry, or nothing happened in it for three years |

The person's choice on the page wins, then the agent's, then the rules.

The cards «What matters now»:

- `book`: a visit a document names;
- `recheck`: a repeat or a control, or a test outside the range with no later result;
- `ask`: the labs' topics for the doctor;
- `missing`: a date passed a month ago and nothing came after it.

The agent may write its own cards and topic summaries with the overview (below). Each one needs its sources, and none
may give advice or a diagnosis. Without them the page builds the cards from the rules.

## Overview

`python3 -m mealth overview facts` prints what the page computes without a model:

- recent lab dates and new entries;
- device weeks that moved by 5 % or more;
- due follow-ups;
- tests outside the lab's range with no later result;
- the labs' own topics for the doctor;
- what is missing.

Write the overview in the page's language. Use four sections, with at most 8 sentences per section and 400
characters per sentence. Every sentence names at least one source:

```bash
python3 -m mealth overview save - --model "<model name>" <<'EOF'
{"language": "en", "sections": {
  "changed": [{"text": "…", "refs": ["labday:2026-11-16", "lab:<result id>"]}],
  "due": [{"text": "The plan says «Repeat … in 3 months.»", "refs": ["entry:<entry id>"]}],
  "topics": [{"text": "…", "refs": ["lab:<result id>"]}],
  "missing": [{"text": "…", "refs": ["folder:medical"]}]},
 "topics": {"liver": {"status": "watch", "summary": "…", "refs": ["entry:<entry id>", "lab:<result id>"]}},
 "actions": [{"kind": "recheck", "topic": "liver", "text": "…", "refs": ["entry:<entry id>"], "lab": "<result id>"}]}
EOF
```

`topics` and `actions` are optional. The page draws the years on its own, without a model (`history.py`):

- weight, body fat, the key tests and the night pulse, each with the change from its first value to its last;
- one row per topic, with its events and lab results;
- the monthly weight, with the record's findings and treatment marked;
- the key tests over the years, with the lab's range;
- a year of pulse, HRV, sleep and steps;
- a list by year.

**Sources** are `entry:ID`, `lab:ID`, `labday:YYYY-MM-DD`, `file:medical/NAME`, `file:labs/NAME`, `device:SOURCE`,
`metric:KEY`, `profile:SECTION|all`, `folder:medical|labs` and `page:agent|charts|body`. An unknown source is refused.

**Wording.** The agent's own words may not give advice or a diagnosis, in any of the three languages (`wording.py`).
A document's words may be quoted in «…» and are not checked. A kept overview is copied to `data/overview-history/`,
where the last 30 are kept.

## The daily check

`python3 -m mealth daily` takes a fingerprint of:

- the files in both records folders (size and time);
- the last day of each device route;
- the questionnaire;
- the follow-up dates already reached.

**Nothing new.** It prints `quiet day, model not called`, exits 0, and does not touch the overview.

**Something new.** It reads the new files on the Mac, without a model, and writes `data/daily-task.json` with what is
new and the steps for the agent. It then exits 10, or with `--agent "COMMAND"` it runs COMMAND with the task file's
path. `overview save` marks the task done. Until then the task stays, and later checks add to it.

**Scheduling.** Schedule the check only after the person says yes. Write
`~/Library/LaunchAgents/com.mealth.daily.plist` from this template: replace PROJECT, PYTHON and the agent command
with real values.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.mealth.daily</string>
  <key>WorkingDirectory</key><string>PROJECT</string>
  <key>ProgramArguments</key><array>
    <string>PYTHON</string><string>-m</string><string>mealth</string><string>daily</string>
    <string>--agent</string><string>AGENT COMMAND THAT READS THE TASK FILE</string>
  </array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>7</integer><key>Minute</key><integer>30</integer></dict>
  <key>StandardOutPath</key><string>PROJECT/data/daily.log</string>
  <key>StandardErrorPath</key><string>PROJECT/data/daily.log</string>
</dict></plist>
```

- Load it with `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.mealth.daily.plist`.
- Undo it with `launchctl bootout gui/$(id -u)/com.mealth.daily` and delete the file.
- Without `--agent` the job only checks and writes the task. The person or the agent picks it up later.
