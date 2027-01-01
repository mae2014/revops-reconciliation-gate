# Threat model

Method: STRIDE per component (Spoofing, Tampering, Repudiation, Information disclosure, Denial of
service, Elevation of privilege). Every control names the automated test that proves it; a test in
`tests/test_repository.py` fails if any referenced test disappears.

Last reviewed: 2027-01-01, version on `main`.

## 1. System and trust boundaries

```
 Operator's machine (trusted)                         Public internet (untrusted)
 ┌──────────────────────────────────────────────┐     ┌──────────────────────────────┐
 │ 5 CSV inputs ──► engine (stdlib Python) ──►  │     │  Browser ──► Vercel CDN       │
 │   [B1]            run.json + .sha256 [B2]    │     │   [B4]       static ui/ only  │
 │                   findings.csv export [B3]   │     └──────────────▲───────────────┘
 └──────────────────────────────────────────────┘                    │ deploys [B5]
          ▲ code                                      GitHub (main, CI) ─┘
          └──────────────── git clone ─────────────── [B6] supply chain
```

| Boundary | Crossing | Why it matters |
| --- | --- | --- |
| B1 | Untrusted files enter the engine | CSV exports may be malformed or crafted |
| B2 | A report leaves the engine | Reports are shared and must be provably unaltered |
| B3 | A CSV export is opened in a spreadsheet | Spreadsheets execute formulas |
| B4 | Anyone loads the public demo | Hostile pages, framing, injected content |
| B5 | GitHub content is deployed to Vercel | A compromised account changes what visitors see |
| B6 | Third-party code enters the project | Actions, tools and their updates |

## 2. Assets

| Asset | Why it is valuable |
| --- | --- |
| Input data | On real data: customer names, contract terms, payments (personal and commercial data) |
| Report integrity | Findings drive decisions about money; an altered report misleads |
| PII salt | Whoever holds it can test guesses against pseudonyms |
| Public demo | Its integrity is the author's professional reputation |
| Source and release artifacts | Everything else is built from them |

## 3. Threats, controls and evidence

| ID | STRIDE | Threat | Control | Evidence (test) | Residual risk |
| --- | --- | --- | --- | --- | --- |
| T1 | Tampering | Malformed or crafted CSV changes results silently | Strict contracts; unknown columns, bad types, scales, keys and rules rejected; fail-closed | `test_schema.py::test_every_anomaly_is_reported_not_only_the_first`, `test_schema.py::test_blocked_run_executes_no_rule` | Low |
| T2 | Tampering | Float rounding or `NaN` corrupts amounts | `Decimal` only; `1e3`, `NaN`, `Infinity` rejected on read and impossible on write | `test_schema.py::test_invalid_decimal`, `test_security_and_ethics.py::test_report_cannot_contain_nan` | Low |
| T3 | Tampering | Formula injection reaches a spreadsheet (`=CMD\|…`) | Formula-leading text rejected at input; neutralized again on CSV export | `test_security_and_ethics.py::test_formula_injection_rejected_at_input`, `test_security_and_ethics.py::test_export_neutralizes_formulas_even_if_they_reach_the_report` | Low |
| T4 | Tampering | Report edited after it was produced | SHA-256 of inputs, contracts and engine source; sealed report body; `.sha256` sidecar | `test_security_and_ethics.py::test_sha256_fingerprints_and_sealed_report`, `test_security_and_ethics.py::test_tampering_breaks_the_seal` | Medium: the seal is an unkeyed hash, so it catches accidents, not a deliberate edit followed by resealing (`test_review_fixes.py::test_the_seal_detects_accidents_not_forgery`). Proof of authenticity is a rerun on the hashed inputs; signed release artifacts are planned |
| T5 | Repudiation | Nobody can tell which data and code produced a report | Input, contract and engine hashes in every report; byte-identical reruns | `test_integration.py::test_run_is_byte_identical_across_runs` | Low |
| T6 | Information disclosure | Names leak in a shared report | `--redact-pii` with a run-time salt of at least 16 bytes, never written out; covers findings and, in a blocked run, every anomaly value | `test_security_and_ethics.py::test_redact_pii_removes_names_and_is_deterministic_per_salt`, `test_security_and_ethics.py::test_redact_pii_requires_a_strong_salt`, `test_review_fixes.py::test_redacted_blocked_report_never_contains_the_offending_value` | Medium on real data: a weak or leaked salt allows dictionary guesses |
| T7 | Information disclosure | Absolute paths or environment details leak in errors | Base file names only; CLI echoes arguments as typed | `test_security_and_ethics.py::test_errors_never_expose_absolute_paths` | Low |
| T8 | Information disclosure | Engine sends data over the network | No network module imported; demo CSP `connect-src 'self'` | `test_security_and_ethics.py::test_engine_makes_no_network_import`, `test_ui.py::test_content_security_policy_is_strict` | Low |
| T9 | Elevation of privilege | Path traversal writes or reads outside the project | Paths confined to the working directory; `..` and symlinks refused, including the `.sha256` file written next to the report | `test_security_and_ethics.py::test_cli_refuses_unsafe_paths`, `test_security_and_ethics.py::test_cli_refuses_symlinked_data_folder`, `test_review_fixes.py::test_symlinked_checksum_file_is_refused` | Low |
| T10 | Elevation of privilege | Symlinked input reads an arbitrary file | Symbolic links in place of inputs rejected | `test_security_and_ethics.py::test_symlinked_input_file_is_rejected` | Low |
| T11 | Denial of service | Huge or endless files exhaust memory, or crafted values (a close date in year 1) make the rules loop for hours | 50 MB and 250,000 rows per file, checked before parsing; billing periods counted arithmetically, so rule cost grows with rows, never with the dates in them | `test_security_and_ethics.py::test_oversized_file_is_rejected_before_parsing`, `test_security_and_ethics.py::test_too_many_rows_is_rejected`, `test_review2_fixes.py::test_an_ancient_close_date_cannot_slow_a_run` | Low |
| T12 | Tampering | Input files modified by the run | Read-only opens; data folder unchanged after a run; outputs refused inside the data folder, `contracts/` or `engine/` (`RRG-E016`) | `test_security_and_ethics.py::test_inputs_opened_read_only_and_data_folder_untouched`, `test_review_fixes.py::test_outputs_may_not_overwrite_inputs` | Low |
| T13 | Information disclosure / tampering | XSS in the viewer through report content | Values rendered with `textContent` and DOM APIs only; no HTML sinks; CSP `script-src 'self'` | `test_ui.py::test_no_html_injection_sinks_or_persistent_storage`, `test_security_headers.py::test_header_csp_is_strict_and_forbids_framing` | Low |
| T14 | Spoofing / tampering | Demo framed by a hostile page (clickjacking) | `frame-ancestors 'none'`, `X-Frame-Options: DENY` | `test_security_headers.py::test_header_csp_is_strict_and_forbids_framing` | Low |
| T15 | Information disclosure | Report loaded in the viewer persists on a shared computer | Memory only; no `localStorage`; Clear session button | `test_ui.py::test_no_html_injection_sinks_or_persistent_storage` | Low |
| T16 | Spoofing | Downgrade to HTTP or MIME sniffing on the demo | HSTS two years; `nosniff` | `test_security_headers.py::test_every_response_carries_the_security_headers`, `test_security_headers.py::test_hsts_lasts_at_least_one_year` | Low |
| T17 | Tampering | Stale or substituted demo data served from cache | `no-cache` on HTML, JSON and checksum files | `test_security_headers.py::test_cache_rules_never_serve_stale_reports` | Low |
| T18 | Tampering | Benchmark labels leak into the engine (self-graded results) | Only `engine/benchmark.py` reads labels | `test_integration.py::test_engine_source_never_uses_float_and_only_benchmark_reads_labels` | Medium: rules and datasets come from the same project (see `ETHICS.md`) |
| T19 | Tampering | Hand-edited dataset or label | Committed datasets must equal generator output byte for byte | `test_generators.py::test_generator_reproduces_committed_dataset_byte_for_byte` | Low |
| T20 | Spoofing / tampering | Compromised GitHub or Vercel account changes code or the demo | Account two-factor authentication; least-privilege app access (Claude app limited to this repository); CI gates on `main` | Operational — see section 4 | Medium until branch protection and deployment checks are on |
| T21 | Tampering | Malicious or updated third-party Action in CI | Every Action pinned to a full commit SHA (resolved from the source repository) with its version; read-only default permissions; no `pull_request_target`; checkout without persisted credentials; no `${{ }}` expression inside shell scripts; Dependabot updates | `test_workflows.py::test_every_action_is_pinned_to_a_full_commit_sha`, `test_workflows.py::test_no_untrusted_expression_inside_shell_scripts`, `test_workflows.py::test_default_permissions_are_read_only` | Low |
| T22 | Information disclosure | Personal data, the salt or local paths leak through logs shipped to a collector | Allow-listed log fields; anomalies logged by location without value; OS errors and crashes logged by class only | `test_operations.py::test_logs_never_contain_personal_data_salt_or_absolute_paths`, `test_operations.py::test_blocked_run_logs_where_the_anomaly_is_but_not_its_value`, `test_operations.py::test_unexpected_error_logs_its_class_only`, `test_operations.py::test_event_log_refuses_fields_outside_the_allow_list` | Low |
| T23 | Tampering | Demo files altered after merge, or the live site serving something other than `main` | Daily integrity check: checksum, seal, regeneration, live content and headers; failure opens an issue | `test_operations.py::test_integrity_detects_an_edited_report`, `test_operations.py::test_integrity_detects_a_tampered_deployed_file`, `test_operations.py::test_integrity_detects_missing_security_headers` | Low once `DEMO_URL` is set at deployment |
| T24 | Elevation of privilege | The integrity check is abused to reach other hosts or write files (SSRF, redirect) | HTTPS origins only, no credentials or query in the URL, redirects refused, body capped, read-only; the alert job alone can write issues and runs no third-party code | `test_operations.py::test_integrity_only_accepts_plain_https_origins`, `test_operations.py::test_integrity_refuses_redirects_and_reports_unreachable_demo`, `test_operations.py::test_integrity_check_never_writes_files`, `test_operations.py::test_only_the_alert_job_can_write_and_only_on_failure` | Low |
| T25 | Information disclosure / spoofing | A hostile site, or another program, reads or drives the installed application through the browser (CSRF, DNS rebinding) | Listens on `127.0.0.1`; random key per start, sent in a header and never in a request address; exact `Host` and `Origin` required; no CORS header | `test_local_app.py::test_no_data_without_the_key`, `test_local_app.py::test_no_action_without_the_key_or_from_another_page`, `test_local_app.py::test_another_name_for_this_computer_is_refused`, `test_local_app.py::test_it_listens_on_this_computer_only` | Low; a program already running under the same account can read what that account can read |
| T26 | Information disclosure | Customers or amounts stay on the disk after use | Settings hold choices only, readable by their owner; results in memory; responses `no-store`; stops when nobody looks | `test_local_app.py::test_the_settings_hold_choices_and_no_finding`, `test_local_app.py::test_every_answer_has_the_safety_headers`, `test_local_app.py::test_it_stops_when_nobody_looks_any_more` | Low; the list a person saves is theirs to protect |
| T27 | Tampering / elevation of privilege | Text in a client's file runs in the page, in a spreadsheet or in a command | DOM text only, strict CSP; formulas neutralised in the saved list; fixed commands, paths passed outside them | `test_local_app.py::test_the_page_never_writes_html`, `test_local_app.py::test_the_list_never_runs_a_formula`, `test_local_app.py::test_installing_on_windows` | Low |
| T28 | Denial of service | A crafted workbook (archive bomb, XML entities) or an oversized request exhausts the computer | Size limits before and after decompression, document types refused, request bodies bounded, 200 tables per folder | `test_excel.py::test_limits_of_a_workbook`, `test_excel.py::test_a_damaged_workbook_is_one_clear_message`, `test_local_app.py::test_a_wrong_request_is_refused_and_the_server_goes_on`, `test_local_app.py::test_a_folder_with_everything_in_it_is_refused` | Low |

## 4. Operational controls (outside the code)

| Control | Owner | Status |
| --- | --- | --- |
| Two-factor authentication on GitHub and Vercel | Author | To confirm |
| Claude GitHub app limited to this repository | Author | Done |
| GitHub private vulnerability reporting enabled | Author | To enable at publication |
| Branch protection on `main` (CI required, no force-push) | Author | At publication: GitHub Free offers it on public repositories only (CI is green; pull requests used meanwhile) |
| Secret scanning and push protection | Author | To enable at publication |
| Vercel production deploys from `main` only; preview deployments protected | Author | At deployment |
| Repository variable `DEMO_URL` set so the daily check covers the live site | Author | At deployment |

## 5. Out of scope for v1

- **Authentication and multi-tenant isolation (row-level security):** v1 is a local tool and a
  public static demo with synthetic data; there are no user accounts to protect. They become
  mandatory with a hosted multi-user version (see the architecture decisions).
- **Digital signatures on reports:** the seal proves integrity, not identity. Signing (for example
  Sigstore) is planned for release artifacts, not for individual reports.
- **Rate limiting:** the demo serves static files from a CDN; abusive traffic is the host's
  concern. Rate limits apply to the future hosted API.
