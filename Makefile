# One command per check. `make verify` runs every gate a reviewer needs, in order.
PYTHON ?= python3
AS_OF  ?= 2026-11-30

.PHONY: help lint typecheck test benchmark determinism ui-sync ui-check integrity error-codes readme serve verify clean browser test-browser test-accessibility

help:
	@echo "make lint          ruff lint and format check (no changes made)"
	@echo "make typecheck     mypy --strict on the engine"
	@echo "make test          run the full pytest suite"
	@echo "make benchmark     score the engine on sample_data and on blind_test_data (fails below criteria)"
	@echo "make determinism   run the engine twice and require byte-identical reports"
	@echo "make ui-sync       regenerate the demo files served by ui/"
	@echo "make ui-check      fail if ui/ demo files are not in sync with the engine"
	@echo "make integrity     checksum, seal and drift of the demo files (add BASE_URL=https://... for the live site)"
	@echo "make error-codes   regenerate docs/error-codes.md from engine/errors.py"
	@echo "make readme        regenerate the figures in README.md from the data they describe"
	@echo "make serve         serve ui/ locally with the exact HTTP headers of ui/vercel.json"
	@echo "make verify        core checks without a browser"
	@echo "make browser       full Chromium and axe-core checks (docs/viewer-acceptance.md)"

lint:
	ruff check .
	ruff format --check .

typecheck:
	mypy

test:
	$(PYTHON) -m pytest -q

browser: test-browser test-accessibility

test-browser:
	RRG_BROWSER_REQUIRED=1 $(PYTHON) -m pytest -q --min-browser-passed=175 tests_browser

test-accessibility:
	RRG_BROWSER_REQUIRED=1 $(PYTHON) -m pytest -q --min-browser-passed=6 tests_browser/axe_checks.py

benchmark:
	$(PYTHON) -m engine.benchmark --data sample_data
	$(PYTHON) -m engine.benchmark --data blind_test_data

determinism:
	@mkdir -p output
	$(PYTHON) -m engine.cli --data sample_data --as-of $(AS_OF) --out output/determinism_a.json >/dev/null
	$(PYTHON) -m engine.cli --data sample_data --as-of $(AS_OF) --out output/determinism_b.json >/dev/null
	@cmp output/determinism_a.json output/determinism_b.json && echo "determinism: byte-identical reports"

ui-sync:
	$(PYTHON) -m engine.cli --data sample_data --as-of $(AS_OF) --out ui/sample_run.json
	$(PYTHON) -m engine.benchmark --data sample_data --out ui/benchmark_sample.json >/dev/null
	$(PYTHON) -m engine.benchmark --data blind_test_data --out ui/benchmark_blind.json >/dev/null

ui-check:
	$(PYTHON) -m pytest -q tests/test_ui.py

integrity:
	$(PYTHON) -m ops.integrity $(if $(BASE_URL),--base-url $(BASE_URL),)

error-codes:
	$(PYTHON) -m engine.errors > docs/error-codes.md

readme:
	$(PYTHON) tools/readme_figures.py

serve:
	$(PYTHON) tools/serve_ui.py 8000

verify: lint typecheck test benchmark determinism ui-check integrity
	@echo "verify: all gates passed"

clean:
	rm -rf output .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
