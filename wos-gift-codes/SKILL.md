---
name: wos-gift-codes
description: Auto-redeem Whiteout Survival gift codes on a quiet cron.
version: 0.2.0
author: lelek1612, Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [Games, Automation, Cron, Whiteout-Survival]
    related_skills: []
---

# Whiteout Survival Gift Codes

Redeems active gift codes for one or more Whiteout Survival accounts through the
publisher's public gift-code endpoint. Needs only the in-game **Player ID** and
**State** number: no password, no login, no browser. Pure Python stdlib. The
recurring job runs with `no_agent`, so it costs zero LLM tokens and messages you
only when something was redeemed or needs attention.

## When to Use

- User wants new Whiteout Survival gift codes redeemed, once or automatically.
- User asks whether a specific code works or why a code was missed.
- User wants the hourly or daily redeem job set up, checked, or repaired.

Don't use for: redeeming on accounts the user does not own, or any account that
needs a login.

## Prerequisites

- Python 3.10+ on the host.
- Player ID (digits under the nickname) and State number (the user's server).
- Network access to `whiteoutsurvival.dev` (code list) and
  `wos-giftcode-api.centurygame.com` (redeem endpoint).

## Setup

1. Ask the user for Player ID and State. Do not echo them back in chat.
2. `terminal`: create the config and lock it down.
   `mkdir -p ~/.config/wos-gift-redeemer && printf '{"playerId":"<ID>","state":"<STATE>"}' > ~/.config/wos-gift-redeemer/config.json && chmod 600 ~/.config/wos-gift-redeemer/config.json`
3. `terminal`: dry run, redeems nothing.
   `python3 <skill-dir>/scripts/redeemer.py --config ~/.config/wos-gift-redeemer/config.json --dry-run`
   Done when it prints the candidate code count, with no `wrong state` error.
4. Tell the user about the risk (see Risks) before the first real run.

## Multiple Accounts

Add a `players` list to the config. A player without its own `state` inherits the top-level one; `name` is optional
and only labels reports (without it the report shows `...` + the last 4 digits). The legacy `playerId` stays valid
and is processed first.

```json
{"state": "<STATE>", "playerId": "<MAIN_ID>", "players": ["<ID2>", {"playerId": "<ID3>", "name": "Nick"}]}
```

- Codes are fetched once per run, then redeemed player by player (`--delay` between codes, `--player-delay`, 3 s,
  between players). Each player has its own state file `state-<playerId>.json`; a code found dead (expired, claim
  limit) for one player is skipped for the rest of the run.
- A player that answers `wrong state` / `no such player` is abandoned for that run (the other players continue); a
  network failure aborts the run. The cron report names the player in brackets once there is more than one.
- `--json` output is `{"players": [{playerId, label, state, checked, redeemed, alreadyClaimed, failed}, ...]}`.
- First run for a new player tries every code on the list; most answer `already claimed`, so it takes a minute.
- Only add accounts the user owns or whose owners agreed: the risk under Risks multiplies per account.

## Run Once

`terminal`: `python3 <skill-dir>/scripts/redeemer.py --config ~/.config/wos-gift-redeemer/config.json --json`

- Extra code from the user: put it in a file, one per line, and add
  `--codes-file <file>`.
- `--retry-dead` retries codes earlier marked expired or exhausted.
- State (claimed and dead codes) lives in `~/.local/state/wos-gift-redeemer/`.

## Check One Code the User Gives You

0. If the user only asks "was code X activated?", answer read-only first: `grep -i X` the state file
   (`~/.local/state/wos-gift-redeemer/state-<playerId>.json`, `claimed` / `dead`) and the newest files in
   `$HERMES_HOME/cron/output/<job_id>/`. Report the result, then ask before redeeming; a question is not a go-ahead.
1. `terminal`: write the code to a scratch file (under `$TMPDIR`), one per line, and run
   `python3 <skill-dir>/scripts/redeemer.py --config ~/.config/wos-gift-redeemer/config.json --codes-file <file> --json`.
   There is no test-only mode: a valid code is redeemed on the user's account, so say so first.
2. Report the status from the JSON (`redeemed`, `alreadyClaimed`, or the `failed` reason).
   If the user did not paste the code, ask for it; do not guess. Codes are case-sensitive: pass them exactly as
   given. A code on the wosrewards page but absent from the state file means the scraper dropped it (see Pitfalls).

## Diagnose "the cron missed a code"

1. `cronjob` `action="list"`: note `last_run_at` of the redeem job.
2. `terminal`: `curl -s -A wos-gift-redeemer https://whiteoutsurvival.dev/api/gift-codes` and read the code's
   `dateAdded` (UTC; Poland is UTC+1 in winter).
3. `dateAdded` later than `last_run_at` means the source lagged or the job ran too early: not a bug.
   Shorten the schedule instead. The code absent from the API means the source never had it.
4. API empty (`"codes":[]`) or timing out: the job runs on the fallback scraper only. Check the code with
   `curl -s -A "Mozilla/5.0" https://www.wosrewards.com | grep -io '>CODE<'`, and read the state file
   (`~/.local/state/wos-gift-redeemer/state-<playerId>.json`: `claimed` / `dead`) to see whether it was ever tried.

## Recurring Job (no LLM)

1. `terminal`: copy the wrapper into the profile scripts dir.
   `mkdir -p "$HERMES_HOME/scripts" && cp <skill-dir>/scripts/cron_report.py "$HERMES_HOME/scripts/wos-gift-hourly.py"`
2. `cronjob`: `action="create"`, `name="WoS gift codes"`, `schedule="every 1h"`,
   `script="wos-gift-hourly.py"`, `no_agent=True`, `deliver="origin"`,
   `prompt="redeem WoS gift codes"` (ignored in `no_agent` mode, but required).
3. `cronjob` `action="list"`: confirm `no_agent: true` and a `next_run_at`.

To answer "is the cron working?": `cronjob` `action="list"` (`enabled`, `last_status`, `last_run_at`,
`next_run_at`) plus the newest file in `$HERMES_HOME/cron/output/<job_id>/`. A "silent (empty output)" run is the
normal result when nothing new was redeemed, so the user receives no message that day. After changing the schedule or
the wrapper name, `cronjob` `action="update"` (`schedule`, `script`) and re-list; do not recreate the job.

The wrapper prints nothing unless a code was redeemed or something needs
attention, and it does not repeat the same alert every run.

## Pitfalls

- `wrong state for this player ID` (API: `USER INFO ERROR`) means a wrong State,
  not a wrong code. Fix `state` in the config; do not retry the code.
- `claim limit reached` (`USED`) and `expired` mean the code is dead for
  everyone. They are stored as dead and skipped.
- `rate limited` (`TOO FREQUENT`): the script waits 60 s on its own. Keep
  `--delay` at 1 s or more.
- Code lists lag the game: a code can appear in the list hours after players
  see it. Hourly polling shortens the wait; it cannot remove it.
- The fallback scraper (`wosrewards.com`) keeps every 6-20 character alphanumeric token on the page, so a few
  non-code words (Kingshot, YouTube, Optional...) are tried once, answered `code not found`, and stored as dead.
  Letter-only codes such as WORKERSTHANKS are found (until v0.1.1 it required a digit and missed them). The main
  API (`whiteoutsurvival.dev`) is still the first source, but it sometimes returns `codes: []` or times out.
- Never put the config in a git repo. `config.json` is in `.gitignore` here.
- `redeemer.py` logs to stderr; stdout carries only `--json` or `--dry-run` output. The wrapper parses stdout as JSON,
  so a log line printed to stdout breaks the cron report.
- Three copies exist: the repo `/home/dev/projects/wos-gift-redeemer` (publishes to
  github.com/lelek1612/wos-gift-redeemer), the skill under the profile's skills dir (the cron wrapper
  `wos-gift-hourly.py` finds `redeemer.py` here), and the wrapper in `$HERMES_HOME/scripts/`. After editing the
  repo, `diff` before copying (a skill's SKILL.md can be ahead of the repo's and a blind `cp` overwrites it), then
  copy the changed files and re-run the wrapper once (empty output = healthy).
- "Is it on GitHub?" is not answered by `git status` alone: edits made to the installed skill copy never reach the
  repo. Check three things in `/home/dev/projects/wos-gift-redeemer`: `git status -sb` (clean, `main...origin/main`),
  `git rev-parse HEAD` equals `git ls-remote origin main`, and `diff -rq <installed-skill-dir> wos-gift-codes`
  (ignore `__pycache__`; `diff` on `SKILL.md` shows what is unpublished). Report the difference, then ask before
  copying, committing and pushing (bump `version:` in the frontmatter; push with
  `git -c credential.helper='!gh auth git-credential' push`). After the push, copy the repo's `SKILL.md` back over
  the installed one so both carry the same `version:`, then verify with `git ls-remote origin main` = `git rev-parse HEAD`
  and `diff -q` of the two SKILL.md files.

## Risks

Gray area of the publisher's Terms of Service: the endpoint is public and used
by the official site, but automated use is not supported. Say this before the
first run and never promise that a ban is impossible. Do not use it to redeem
on other people's accounts.

## Verification

- `python3 tests/test_redeemer.py` passes (offline, in the repo).
- A real run prints `redeemed`, `already claimed`, or a dead-code reason for
  every candidate code.
- `cronjob` `action="list"` shows `last_status: ok` after the first scheduled
  run.

## Credits

Code list: whiteoutsurvival.dev (credit required for public use). Protocol
knowledge: justncodes/wos-giftcode and makorus/pyWoSRedemptionTool. Code
written from scratch.
