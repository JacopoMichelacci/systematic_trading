# Changelog

Versions follow MAJOR.MINOR.PATCH. The bot that ran on Dec 3, 2026 is 1.0.0.

## Unreleased

## 1.1.2 (2026-12-12)

Documentation only; the bot is the same as in 1.1.1.

- Postmortem: adds the earlier price study and ranks the reduce-only fix first.
- Restores that study's script, `scripts/w9_model.py`.
- Demo script matching the final video, and the git flow evidence for HW 9.

## 1.1.1 (2026-12-12)

- Fix: the bot remembered headlines across sessions, so one left running ignored a
  headline that came back in a later session.

## 1.1.0 (2026-12-12)

- Kill switch at the top of `on_tick`: position cap, gross cap, and a daily-loss
  stop that flattens and stays fired until the next session (`team/risk_guard.py`).
- `BCP_SESSION_CAPS` (off by default): the finale caps limit what this session adds
  and ignore stock the seat already held.
- `BCP_TELL_MODEL` (off by default): trade the house desk's tells with the table in
  `team/tells.py` in place of the depth-imbalance rule.
- CI runs the suite with a 70% coverage floor on `team/`, the offline smoke
  session and our integrated run.

## 1.0.0 (2026-12-03)

- The finale bot: news lexicon and depth-imbalance signals on the house venue.
