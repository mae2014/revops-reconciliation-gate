# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `LICENSE` (PolyForm Noncommercial 1.0.0, verbatim) and `NOTICE`.
- `Makefile` with one target per verification gate and `make verify`.
- `CHANGELOG.md`, `.editorconfig`, complete `pyproject.toml` metadata.

- `ruff` (lint, security and format rules) and `mypy --strict` gates, both at zero findings.
- `tests/test_invariants.py`: row-order invariance, independence from unrelated deals, threshold
  monotonicity, positivity and conservation of totals.
- `tests/test_generators.py`: committed datasets must equal generator output byte for byte.

- `SECURITY.md`: private vulnerability reporting, response targets, scope, safe harbour.
- `docs/threat-model.md`: STRIDE threat model, 21 threats, each control tied to an existing test
  (enforced by `tests/test_repository.py`).
- `ui/vercel.json`: HTTP security headers for the hosted demo (CSP with `frame-ancestors 'none'`,
  HSTS, nosniff, referrer and permissions policies, cross-origin isolation, cache rules) and
  `tests/test_security_headers.py`.
- `tools/serve_ui.py` and `make serve`: local server applying the exact hosted headers; used to
  verify in Chrome that injected scripts, cross-origin requests and framing are blocked.

### Changed
- `.gitignore` now excludes tool caches, build output and secret files (salts, `.env`).
- Schema validation split into one parser per column type and a row checker (no behaviour change).
- Generators split into one scenario function per rule; output unchanged byte for byte.
- A too-short PII salt now raises a dedicated usage error instead of a path error (same exit code).

### Removed
- An identity conversion parameter in KPI presentation that had no effect.

## [0.3.0] - 2026-11-30

### Added
- Rules R6 (FX rate discrepancy), R7 (unapplied cash) and R8 (duplicate invoice).
- `fx_rates.csv` contract, EUR reporting amounts and consolidated KPIs.
- Independent blind validation set (`tools/generate_blind_test.py`) and `engine/benchmark.py`.
- Input hardening (size and row limits, symlinks, formula-safe text, FX coverage), SHA-256 audit
  trail with a sealed report, `--redact-pii`, formula-safe CSV export, CLI path guard.
- `ETHICS.md` and a static bilingual (EN/FR) viewer with a strict Content-Security-Policy.

## [0.2.0] - 2026-11-30

### Added
- Engine: blocking schema validation, rules R1 to R5, per-currency KPIs, deterministic `run.json`, CLI.

## [0.1.0] - 2026-11-30

### Added
- Repository structure, data contracts for the four inputs, deterministic synthetic sample with
  planted leaks and decoys.
