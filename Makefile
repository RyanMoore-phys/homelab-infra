# One entry point for everything. `make help` lists the targets.
SHELL := /bin/bash
VENV  := .venv
BIN   := $(VENV)/bin
PY    ?= python3
INV   ?= inventory/hosts.yml
LIMIT ?= all

.DEFAULT_GOAL := help
.PHONY: help setup guards lint syntax scripts rules test check patch-status check-nodes apply check-host apply-host clean

help: ## List targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

$(BIN)/ansible-playbook: requirements-dev.txt requirements.yml
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -r requirements-dev.txt
	$(BIN)/ansible-galaxy collection install -r requirements.yml -p .ansible/collections
	@touch $@

setup: $(BIN)/ansible-playbook ## Create .venv with pinned Ansible, linters and collections

guards: ## Private-data guard, workflow guard, shellcheck
	scripts/check-private-data.sh
	scripts/check-workflows.sh
	shellcheck scripts/*.sh runner/*.sh client/install.sh

lint: setup ## yamllint + ansible-lint (production profile)
	$(BIN)/yamllint .
	$(BIN)/ansible-lint

syntax: setup ## Playbook syntax against the example inventory
	$(BIN)/ansible-playbook -i inventory/hosts.example.yml playbooks/site.yml --syntax-check
	$(BIN)/ansible-playbook -i inventory/hosts.example.yml playbooks/patch-status.yml --syntax-check

scripts: setup ## Render and shellcheck the roles' scripts, compile the Python ones, test the AI client
	$(BIN)/python scripts/check-script-templates.py
	$(BIN)/python -m py_compile roles/gaming/files/homelab-gaming-control.py
	$(BIN)/python -m py_compile client/homelab_ai.py roles/ai/files/homelab-ai-gateway.py roles/ai/files/homelab-ai-bridge
	$(BIN)/python -m unittest discover -s client
	$(BIN)/python -m py_compile scripts/gaming-pad-readout.py
	$(BIN)/python -m json.tool roles/grafana_dashboards/files/homelab-gaming.json > /dev/null

rules: ## Alert rules' unit tests (promtool, in the Prometheus image node1 runs; needs Docker)
	docker run --rm -v "$(CURDIR)/roles/alerting/files/rules:/rules:ro" --entrypoint promtool \
	  prom/prometheus:v2.54.1 test rules /rules/homelab_test.yml

test: guards lint syntax scripts rules ## Everything CI runs (no lab access needed)

check: setup ## Dry run against the real lab: shows what WOULD change (LIMIT=host|group)
	$(BIN)/ansible-playbook -i $(INV) playbooks/site.yml --check --diff --limit '$(LIMIT)'

patch-status: setup ## Read-only: reboots, pending and held updates on every machine (LIMIT=host|group)
	$(BIN)/ansible-playbook -i $(INV) playbooks/patch-status.yml --limit '$(LIMIT)'

check-nodes: setup ## Dry run on the lab nodes, asking for their sudo password
	$(BIN)/ansible-playbook -i $(INV) playbooks/site.yml --check --diff --limit lab_nodes --ask-become-pass

apply: setup ## Apply to the lab (run `make check` first)
	$(BIN)/ansible-playbook -i $(INV) playbooks/site.yml --diff --limit '$(LIMIT)'

check-host: setup ## Dry run on ONE machine, asking for THAT machine's sudo password (HOST=name)
	@test -n "$(HOST)" || { echo "usage: make check-host HOST=<inventory name>"; exit 2; }
	$(BIN)/ansible-playbook -i $(INV) playbooks/site.yml --check --diff --limit '$(HOST)' --ask-become-pass

apply-host: setup ## Apply to ONE machine, asking for THAT machine's sudo password (HOST=name; run check-host first)
	@test -n "$(HOST)" || { echo "usage: make apply-host HOST=<inventory name>"; exit 2; }
	$(BIN)/ansible-playbook -i $(INV) playbooks/site.yml --diff --limit '$(HOST)' --ask-become-pass

clean: ## Remove the local virtualenv and collections
	$(RM) -r $(VENV) .ansible
