# Working on this repository

This file briefs a coding agent (Claude Code or another) before it touches the repository. The same
rules apply to human contributors.

## What this is

A deterministic control engine that compares what was signed (CRM), billed and collected (bank) and
prices every difference with its evidence. Start with:

- `README.md`: what it does, the results and the benchmark;
- `contracts/README.md`: **the specification**, which the rules implement exactly;
- `docs/architecture.md`: the 13 engineering dimensions and decisions ADR-001 to ADR-013;
- `docs/threat-model.md`: every threat tied to the test that proves its control.

## Commands

```bash
python -m pip install -r requirements-dev.txt   # dev tools only; the engine itself is stdlib-only
make verify        # lint, mypy --strict, all tests, both benchmarks, determinism, demo integrity
make ui-sync       # regenerate ui/ demo files after any change to engine, contracts or data
python tools/readme_figures.py   # regenerate README figures after ui-sync
make help          # every other target
```

`make verify` must pass before any commit is proposed.

## Rules of work (non-negotiable)

1. **Specification first.** A change in behaviour starts in `contracts/README.md`, then the code, then
   tests. The code never does something the spec does not say.
2. **No vibe coding.** Every change states which of the 13 dimensions it touches (front-end; API and
   back-end logic; database and storage; authentication and permissions; hosting and deployment;
   cloud and compute; CI/CD and version control; security and RLS; rate limiting; caching and CDN;
   load balancing and scaling; error tracking and logs; availability and recovery) and at what stage.
3. **Every fix gets a regression test that fails on the old code.** Check it on a worktree of `main`.
   Every new guarantee gets a mutation check: break it on purpose and watch a test fail.
4. **Never weaken a gate to make it pass:** no lowered coverage threshold, no skipped test, no edited
   contract to let bad data through, no relaxed path guard.
5. **One branch and one pull request per change, merged only with green CI.** `main` is protected; never
   force-push.
6. **The blind benchmark is sacred.** `tools/generate_blind_test.py` and `blind_test_data/` are kept
   byte for byte as committed in `9a6444f` (a test enforces it, and lint excludes the generator). If the
   rules change, a *new* blind set is written by an author who sees only the specification, committed
   before the engine runs on it, scored once, and the old score is retired in the README, never
   re-labelled.
7. **Every public claim is true and checked.** README figures are generated (`tools/readme_figures.py`)
   and tested. Never write "S-tier", "production-ready" or similar without the criteria met and what
   remains unverified.
8. **Money is `Decimal`, never `float`.** Output is deterministic: no timestamps, sorted, LF endings.
9. **No secrets, salts, real customer data or absolute paths in the repository, logs or reports.**
10. Commits are authored `Mae Mpah <mae2014@users.noreply.github.com>`.

## Where things stand (v1.1.0)

- Engine, 9 rules, exposures, point-in-time cut, structured logs, error codes, integrity check: done.
- Viewer in the CIO Control grammar (`docs/design-system.md`); release notes carry only the tagged version.
- CI on Python 3.11 to 3.13, Windows and macOS; CodeQL and Scorecard run since the repository is public.
- Open follow-ups, in order:
  1. Branch protection on `main`, private vulnerability reporting, secret scanning and push protection
     (repository settings).
  2. Read the Security tab (CodeQL, Scorecard) and fix what it reports.
  3. Demo live at https://revops-reconciliation-gate-ui.vercel.app (Vercel, root directory `ui`); the live
     integrity check passes. Still to do: repository variable `DEMO_URL` so the daily run covers it, and
     the first rollback drill, recorded in `docs/runbook.md`.
  4. Hash-locked development dependencies (`--require-hashes`).
  5. Known limits listed in `contracts/README.md`, if a real pilot shows they matter.
