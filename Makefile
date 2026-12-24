# make demo      open the review desk in a browser. Nothing to install: standard library only
# make test      every test, with the browser
# make lint      check the code, and that the tables match the results
# make bench     score the readers again from the recorded model answers, about 10 seconds
# make mutants   plant 23 bugs one at a time and check that the tests notice
# make record    record the screenshots, video and static replay again
# make letters   write the invented letters again from their seeds
# make record-model LLAMA_SERVER=... MODEL=...   ask the model again
PYTHON ?= $(shell command -v python3.13 || command -v python3)
PY := .venv/bin/python

.PHONY: demo test lint bench mutants record letters record-model
demo:
	$(PYTHON) -m denials.server $(DEMO_ARGS)

test: .venv/dev
	$(PY) -m pytest -q

lint: .venv/dev
	$(PY) -m ruff check .
	$(PY) -m bench.report --check

bench: .venv/dev
	$(PY) -m bench.evaluate
	$(PY) -m bench.report

mutants: .venv/dev
	$(PY) -m scripts.mutation_check

record: .venv/dev
	$(PY) -m scripts.record_demo

letters:
	$(PYTHON) -m letters.make

record-model:
	$(PYTHON) -m bench.record_model --server $(LLAMA_SERVER) --model $(MODEL) develop fit seen unseen planted

.venv/dev: requirements-dev.txt
	test -x $(PY) || $(PYTHON) -m venv .venv
	$(PY) -m pip --version >/dev/null 2>&1 || $(PY) -m ensurepip
	$(PY) -m pip install -q --disable-pip-version-check -r requirements-dev.txt
	$(PY) -m playwright install chromium
	touch $@
