# Run from this directory. Files are named one by one on purpose: never `ant apply .` from the
# repo root, because ../.claude/agents/ sits in a folder named `agents` and would be applied too.
FILES = agents/agency-lead.md agents/market-researcher.md agents/creative.md agents/analyst.md \
        environments/agency-cloud.yaml
BRIEF ?= briefs/example-launch.md

.PHONY: install test plan apply run

install:
	python3 -m pip install -r requirements.txt

test:
	python3 -m pytest -q tests

plan: test
	ant apply --dry-run -v $(FILES)

apply: test
	ant apply $(FILES)

run:
	python3 run.py $(BRIEF)
