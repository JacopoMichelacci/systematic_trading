# Phase 4 evidence

| Deliverable | Evidence |
| --- | --- |
| Profiling method and before/after table | [OPS.md](OPS.md) and [profile script](../scripts/profile_phase4.py) |
| Machine-readable decision log | [Offline exchange integration sample](offline_decision_sample.jsonl). Historical Week 7 logs predate this instrumentation. |
| Monitoring | [Live supervisor](../team/run_block.py) prints each seat's connection state, orders, flash counts, rejections and restarts. The archived seat logs preserve the historical inputs to that view. |
| Session 7 | [Live seat logs and count breakdown](session_w7_logs/README.md). All 20 seat connections came up before the graded open and there were no reconnects in the archived interval. All 304 observed seat-level flash events had an order acknowledgement. The bot sent no cancels. |
| Session 8 | [Held-out lead–lag evaluation](week08_report.md) and [routing and LUNA tests](../tests/test_week08_routing.py). Live cross-venue acceptance, scored direction and lag, uptime and LUNA participation remain unverified. |
| CI | [GitHub Actions workflow runs](https://github.com/JacopoMichelacci/systematic_trading/actions/workflows/checks.yml). Select the green run attached to the submitted commit. |

## Official Session 7 and 8 recordings

The checked-in evidence includes local Session 7 logs, with no exchange recording for either session. The hosted Replay tab requires teacher access. Ask the instructor for the two recordings or replay exports for **November 13** and **November 20, 2026**. A seat log or the Week 8 offline replay cannot establish the official Part A score.

With an official recording available, start the local replay server from the repo root:

```sh
uv run --no-sync python scripts/replay_session.py /path/to/session_recording.jsonl --speed 5
```

For Session 7, capture the flash and order timestamps, venue, quota rejections, connection interval and cancellation fees. For Session 8, capture router decisions and order acknowledgements on both venues, the number and direction of scored follower orders, the LUNA subscribe result and allocation, and the connection interval.

## Reproduce the local checks

```sh
PYTHONPATH=engine:. uv run --no-sync python scripts/profile_phase4.py --profile
uv run --no-sync make test
uv run --no-sync make sim
PYTHONPATH=engine:. uv run --no-sync python -c 'import arena, team.trader, team.broker, exchange.server'
```
