# Error codes

Generated from `engine/errors.py` by `python -m engine.errors > docs/error-codes.md`; a test fails if the two differ. Codes are stable and never reused.

Exit codes: `0` success, `1` blocked (inputs fail validation, or an integrity check fails), `2` usage error or unsafe path, `3` internal or configuration error.

| Code | Exit | Meaning | Cause | What to do |
| --- | --- | --- | --- | --- |
| `RRG-E001` | 2 | Invalid command-line argument | A required option is missing, an option is unknown, or a value has the wrong format (for example a date that is not YYYY-MM-DD). | Run the command with --help and correct the argument. |
| `RRG-E002` | 2 | PII salt missing or too short | --redact-pii was given without a salt of at least 16 bytes in --pii-salt-file or $REVOPS_PII_SALT. | Generate a random salt (for example `openssl rand -hex 32`), keep it outside the repository and pass it again. Use the same salt to obtain the same pseudonyms across runs. |
| `RRG-E011` | 2 | Path contains '..' | A path option tries to leave its folder through a parent reference. | Pass a path inside the working directory, without '..'. |
| `RRG-E012` | 2 | Path is a symbolic link | The path given is itself a symbolic link; a link could redirect reads or writes elsewhere. | Pass the real file or folder instead of the link. |
| `RRG-E013` | 2 | Path outside the working directory | An absolute path, or a path that resolves outside the folder the command runs from, was given. | Run the command from the project folder and pass relative paths. |
| `RRG-E014` | 2 | Path does not exist | The input folder or salt file is missing. | Check the spelling and the folder the command runs from. |
| `RRG-E015` | 2 | Wrong file extension | An output path does not end with the required extension (.json for --out, .csv for --export-csv). | Use the expected extension. |
| `RRG-E016` | 2 | Output would overwrite inputs | --out, its .sha256 file or --export-csv points inside the --data folder, contracts/ or engine/. Writing there could replace an input file or the engine's own configuration. | Write reports to a separate folder, for example output/. |
| `RRG-E100` | 1 | Inputs blocked by validation | At least one input file breaks its data contract (missing column, bad type, unknown key, missing FX rate...). No rule was run and no finding was produced: the engine fails closed. | Read data_checks.anomalies in the report: each anomaly names the file, row, column and what was expected. Fix the source export and run again; never edit the contract to make data pass. |
| `RRG-E200` | 3 | Data contract unreadable or invalid | A file in contracts/ is missing, is not valid JSON, or declares a rule or type the engine does not implement. Contracts are part of the release and should never change at run time. | Restore contracts/ from the release (`git checkout -- contracts/`) and compare its SHA-256 with audit_trail.contracts of a known good report. |
| `RRG-E300` | 3 | File could not be read or written | The salt file could not be read, or the report or CSV could not be written (disk full, read-only folder, permission denied). Only the error class is logged, never the OS path. | Free space or choose a writable output folder inside the working directory, then run again. |
| `RRG-E400` | 1 | Report does not match its checksum file | The SHA-256 of a report differs from its .sha256 sidecar: the file was modified or truncated after it was written. | Treat the report as untrusted. Regenerate it from the inputs (`make ui-sync` for the demo). |
| `RRG-E401` | 1 | Report seal broken | The report body no longer matches audit_trail.report_body_sha256: a field was edited after sealing. | Treat the report as untrusted and regenerate it from the inputs. |
| `RRG-E402` | 1 | Demo files drifted from the engine | Regenerating the demo report or a benchmark from the committed data gives different bytes than the files in ui/: the engine, the contracts or the data changed without `make ui-sync`. | Run `make ui-sync`, review the diff, and commit it through a pull request. |
| `RRG-E403` | 1 | Live demo serves different files | A file downloaded from the deployed demo differs from the same file in the repository: the deployment is stale, or was altered outside the pipeline. | Redeploy from main. If main is already deployed, follow the 'compromised deployment' procedure in docs/runbook.md. |
| `RRG-E404` | 1 | Live security headers drifted | A response from the deployed demo lacks a security header declared in ui/vercel.json, or carries a different value. | Check the Vercel project settings (root directory ui) and redeploy; see docs/runbook.md. |
| `RRG-E405` | 1 | Live demo unreachable | The deployed demo did not answer with HTTP 200 within the time limit, or redirected elsewhere. | Check the Vercel status page and the project's latest deployment; see docs/runbook.md. |
| `RRG-E900` | 3 | Unexpected internal error | A defect in the engine. Only the error class is logged, never the data being processed. | Rerun with REVOPS_DEBUG=1 to print the traceback locally, then open a private security advisory or an issue without attaching real data. |
