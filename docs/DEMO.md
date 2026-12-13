# Demo recording: shot list (8 to 10 minutes)

Screen-share a terminal and an editor. Everyone presents the part they built.
Rehearse once: `PYTHONPATH=engine:. python scripts/demo_local.py` takes about
two minutes and needs no network.

| Time | Who | Show | Say |
|---|---|---|---|
| 0:00 | Saatvik | `phase0/ALLOCATION.md`, then `docs/uml/class_diagram.png` | Who we are, what we bought, and why the idle broker desk was a mistake |
| 1:30 | Giandomenico | Start `scripts/demo_local.py` and leave it running | The bot starts, connects and syncs its positions. Point at a `SEED BUY`, its `Fill:` and the net worth line |
| 2:30 | Giandomenico | The same run, after "injecting a flash crash" | `KILL SWITCH: down $…`, one `FLATTEN` per position, then net worth stops moving. Open `RiskGuard.step` and explain the latch |
| 4:30 | Jacopo | `team/finale.py`, then `phase5/logs/butter_chicken_pasta_trader_1.log` | How a headline becomes a decision. Show `FINALE NEWS GOOGL sell` at 14:10:16, and that no `ORDER` line follows |
| 6:00 | Jacopo | `FinaleStrategy._order` and `tests/test_session_caps.py` | Why the cap refused everything, and the flag that fixes it |
| 7:00 | Yixiao | `team/week08.py`, then `phase5/REPLAY.md` and `phase5/ml/results.md` | The lead-lag router. Then the desk's tells: size and repeated side predict its next order 84.5% of the time, where our live rule was a coin flip |
| 8:30 | Anyone | `phase5/EVIDENCE.md` and the latest green CI run | Where the 3.2% came from, and what we would change first |

Before recording:

- Close anything that shows `.env` or the team token.
- Check that `make test` passes on the machine you record on.
- Upload as unlisted, then open the link in a private window to check that the
  instructor can view it.
