# Contributing to MEALTH

Ideas, bug reports and pull requests are welcome. MEALTH is a skill: your agent reads `SKILL.md` and builds a
dashboard on your own Mac, so a good contribution usually starts with a concrete situation — a device, a step of the
setup, a number on the page.

## Never attach personal health data

This is a public repository. Do **not** paste or attach:

- medical documents, lab results, health exports or numbers from your own body;
- screenshots of your own page (use the demo instead, see below);
- tokens, API keys, client secrets, OAuth codes, Keychain items, or `mealth.json` with real values;
- your name, email, home folder paths or account IDs.

Use the synthetic demo person instead. Everything in it is made up and labelled «demo»:

```bash
mkdir -p /tmp/mealth-demo && cp -R scripts/mealth /tmp/mealth-demo/
cd /tmp/mealth-demo && python3 -m mealth init && python3 -m mealth demo && python3 -m mealth serve --demo
```

If a problem only shows with your own data, describe its shape («a Withings row with no time», «a lab PDF in German
with a range like `< 5,2`») and make a small fake example. If you posted something private by mistake, delete the
comment or issue right away; edits stay in GitHub's history, so also rotate any token you posted.

## Suggest an improvement

Open a [feature request](https://github.com/MichaelKokin/mealth/issues/new?template=feature_request.yml). Say who it
is for, the situation, what you expect to see, and why the current page or setup does not cover it. One idea per issue.

## Report a bug

Open a [bug report](https://github.com/MichaelKokin/mealth/issues/new?template=bug_report.yml) with steps that
reproduce it on the demo, what you expected and what happened, the macOS and Python versions, and the agent you use
(Claude Code, Codex, other). Error text helps; remove paths and anything personal from it first.

## Pull requests

- Keep it small and about one thing. Python standard library only; no new dependencies.
- Every page word lives in `scripts/mealth/web/lang/en.json`, `ru.json` and `es.json`: add a key to all three.
- Wellness wording: MEALTH shows data and how it was calculated; it does not diagnose or advise treatment.
- Run the tests before you open the PR (no Keychain is touched):

  ```bash
  cd scripts && MEALTH_NO_KEYCHAIN=1 python3 -m unittest discover -s ../tests
  ```

- Screenshots in a PR: demo data only.

Changes are reviewed for what they do for a person using MEALTH; the maintainer decides what goes in. By
contributing you agree that your work is released under the [MIT License](LICENSE).
