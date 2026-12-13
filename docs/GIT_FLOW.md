# Git flow evidence

Recorded on Dec 12, 2026, from a fresh clone after release 1.1.1.

| Step | Evidence |
|---|---|
| Feature pull request into `develop` | [#10](https://github.com/JacopoMichelacci/systematic_trading/pull/10), reviewed in a comment and merged by Jacopo |
| Its red run (tests only) | [Run 48990282739](https://github.com/JacopoMichelacci/systematic_trading/actions/runs/48990282739) |
| Its green run (with the flag) | [Run 48990390046](https://github.com/JacopoMichelacci/systematic_trading/actions/runs/48990390046) |
| Release 1.1.0 into `main` | [#13](https://github.com/JacopoMichelacci/systematic_trading/pull/13) |
| Hotfix 1.1.1 off `main` | [#14](https://github.com/JacopoMichelacci/systematic_trading/pull/14) |
| Hotfix merged back into `develop` | [#15](https://github.com/JacopoMichelacci/systematic_trading/pull/15) |
| Green run on `main` at v1.1.1 | [Run 49057437850](https://github.com/JacopoMichelacci/systematic_trading/actions/runs/49057437850) |

## `git tag -n1`

```text
season-finale   Phase 5 season submission package
session9-live-reference Repository reference for the Session 9 bot and seat logs
v1.1.0          Release 1.1.0: kill switch, tests, flags
v1.1.1          Hotfix 1.1.1: forget seen headlines in a new session
```

## `git log --graph --oneline --decorate --all`

```text
*   13e627b (origin/develop) Merge pull request #15 from JacopoMichelacci/hotfix/repeated-headline
|\
| | *   3ca3515 (HEAD, tag: v1.1.1, origin/main, origin/HEAD) Merge pull request #14 from JacopoMichelacci/hotfix/repeated-headline
| | |\
| | |/
| |/|
| * | 7611b93 (origin/hotfix/repeated-headline) Hotfix 1.1.1: forget seen headlines when a new session starts
| |/
| *   1ca3c4a (tag: v1.1.0) Merge pull request #13 from JacopoMichelacci/develop
| |\
| |/
|/|
* |   0b062d4 Merge pull request #12 from JacopoMichelacci/docs/phase5-postmortem
|\ \
| * | 3c10ef4 (origin/docs/phase5-postmortem) Demo script: fill the waits so the video reaches 8 minutes
| * | 01de6eb One Phase 5 package: final postmortem, three-person demo script, position viewer
| * | fe86bda Merge main: Jacopo's Phase 5 package
| |\|
| | *   fce25c7 Merge pull request #11 from JacopoMichelacci/phase5-finale
| | |\
| | | * 47fee00 (origin/phase5-finale) Assign Phase 5 demo segments and contributions
| | | * aaf318e (tag: season-finale) Package Phase 5 postmortem and demo handoff
| * | |   6c3444a Merge remote-tracking branch 'origin/develop' into docs/phase5-postmortem
| |\ \ \
| |/ / /
|/| | |
* | | |   b9c340b Merge pull request #10 from JacopoMichelacci/feature/session-caps
|\ \ \ \
| |_|_|/
|/| | |
| | * | e94f495 Learn the desk's tells from the week 9 history and replay the finale with them
| | * | ec82b32 Postmortem rebuilt on the venue's recording, with a replay of our own bot
| | * | 6ade40d Season postmortem, HW 9 report and demo shot list
| |/ /
| * | 4f40905 (origin/feature/session-caps) Kill switch: default position cap of 250 shares, room for a carried book
| * | 4478955 Add BCP_SESSION_CAPS, off by default
| * | 9444507 Tests for BCP_SESSION_CAPS: cap what this session adds, not what it inherited
|/ /
* | 1e0e5a9 Phase 5 evidence rebuilt from the seat logs, and the week 9 model study
* | 0fcd1cc Local demo: real exchange, live bot, kill switch firing
* | 5d3a6dd CI: coverage floor on team/, smoke session, integrated run
* | 6fd30de Integrated offline run with a risk-adjusted table
* | 8a7fd6e Run-book for disconnects and dead books, each with a regression test
* | 7f45b01 Kill switch: position, gross and daily-loss limits ahead of the strategy
|/
*   0359b42 Merge pull request #9 from JacopoMichelacci/phase4-operations
|\
| * 8fd057b (origin/phase4-operations) phase4 deliverables
|/
* a00dc63 (tag: session9-live-reference) phase5 bot updates and logs inside phase5 folder
* 8ab39c8 Add Week 8 lead-lag trading and multi-venue routing
* d748d6a Phase 4 / W7: live-block logs for all four seats on all five venues
* bd67ebd (origin/w7-team-venues) W7: run every seat on all five venues, flash-only
* eb9cbab (origin/w7-fast-market) W7: answer flashes from the event handler, no taking at 200 bp, O(1) hot path
* c4ac24f Engine update from the course template (week 7 fast market)
* 028dc17 run_block: --start-at / --stop-at for unattended blocks, Windows-safe stop
* d513d99 (origin/w6-risk) W5/W6: risk-first trader, halt handling, block supervisor, passive broker
* fd55ba7 Add hw4 and update dependencies
* d12931e Phase 1 / W4: add live-block trader logs for all three seats
* fd7dbbd W4: wait up to 5 min for a fillable ask after an earnings print
* 9ba97c0 W4 hotfix: time the post-cross buy on on_tick calls, not history length
*   96c5f3e (origin/w4_ipo) W4: merge main — combine both week-4 trader implementations
|\
| * ef47b6e Implement Week 4 IPO and short trading
* | cd5dd78 W4: ORCA IPO bid, post-cross order, no close-time rejects
|/
* 78a5a9d Fix Week 3 long-only trading
*   344e609 Merge pull request #8 from JacopoMichelacci/fix-w3-tests
|\
| * 83ea35b (origin/fix-w3-tests) Remove obsolete W1 trader tests
|/
*   eada5ad Merge pull request #7 from JacopoMichelacci/mm
|\
| * 49e8a51 (origin/mm) trivial mm bot
* |   ae73690 Merge pull request #6 from JacopoMichelacci/w3
|\ \
| |/
|/|
| * 4a42070 (origin/w3) W3: implement shock response and momentum strategy
|/
*   25fe27b Merge pull request #5 from phase0-logs
|\
| * 66bc108 (origin/phase0-logs) Phase 0: add full Session 2 logs for all three trader seats
|/
*   dc2d12c Merge pull request #4 from JacopoMichelacci/phase0-deliverables
|\
| * 4bea978 (origin/phase0-deliverables) phase 0: allocation, report with session 2 log evidence, make test screenshots
| * 1257baf HW1: write-up and README for the UML mapping
| * 1832993 W1: fix UML diagrams
|/
*   3c48af6 Merge pull request #3 from JacopoMichelacci/w1-uml
|\
| * 808cbf7 W1: UML class diagram and message-flow diagram
|/
*   cc99c05 Merge pull request #2 from JacopoMichelacci/w1-level1-trader
|\
| * a74160c (origin/w1-level1-trader) W1: Level 1 trader — one marketable buy, fill/event logging
|/
*   e3b5234 Merge pull request #1 from w0
|\
| * 6a2c1b1 (origin/w0) W0: register team butter_chicken_pasta, add starter package
* | dd65570 setup uv
* | c3193bf added personal folder to gitingore
|/
* 3a566ff Initial commit
```
