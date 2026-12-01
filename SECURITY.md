# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| `main` and the latest release | Yes |
| Older releases | No — please reproduce on `main` first |

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Report it privately through GitHub: **Security → Report a vulnerability** on this repository
(GitHub private vulnerability reporting). The report stays visible only to the maintainer
until a fix is published.

Include, if you can: the affected file or command, the input that triggers the problem (with
synthetic data only — never send real customer data), the observed and expected behaviour, and
the impact you believe it has.

| Step | Target |
| --- | --- |
| Acknowledgement | within 5 business days |
| First assessment (valid, severity, affected versions) | within 10 business days |
| Fix or mitigation for a confirmed high-severity issue | within 30 days, then coordinated disclosure |
| Public advisory | once a fix is available, crediting the reporter unless they prefer otherwise |

## Scope

In scope:

- the engine (`engine/`): input validation, rules, reports, audit trail, pseudonymization;
- the command line tools (`engine.cli`, `engine.benchmark`), including path handling;
- the static viewer (`ui/`) and its hosting configuration (`ui/vercel.json`);
- the data contracts (`contracts/`) and the CI workflows.

Out of scope:

- findings that require an attacker to already control the machine running the engine or the
  author's GitHub or Vercel account;
- the content of the synthetic datasets (they are fictitious by design);
- denial of service against third-party hosting (rate limiting of the static demo belongs to the
  host);
- reports produced by automated scanners without a demonstrated impact.

## Safe harbour

Good-faith research that respects this policy, uses only synthetic data, does not degrade the
public demo for others and gives reasonable time to fix before disclosure will not be pursued.

## How security is designed and verified

- Threat model, per component, with the control and the test that proves it:
  [`docs/threat-model.md`](docs/threat-model.md).
- Every control listed there is covered by an automated test in `tests/`
  (`test_security_and_ethics.py`, `test_security_headers.py`, `test_ui.py`, `test_schema.py`).
- Data protection and use limits: [`ETHICS.md`](ETHICS.md).
