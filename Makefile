# One entry point for every routine task (spec 17.18). `make ci` runs every check CI runs; CI runs
# the same targets (lint, test, generated, a11y, motion) as parallel jobs, motion split eight ways.

WEB := src/control_center/web
export UV_SYSTEM_CERTS := 1

.PHONY: install dev server web types mock-data preview lint test build a11y motion generated corners ci containment front-door standin install-dry-run

install:  ## Install Python and front-end dependencies, and the browser `make a11y` drives.
	uv sync
	cd $(WEB) && pnpm install --frozen-lockfile
	cd $(WEB) && pnpm exec playwright install chromium

dev:  ## Run the server on mock backends and the front end with live reload.
	$(MAKE) -j2 server web

server:
	BRAIN_DEV_IDENTITY=1 uv run python -m control_center

web:
	cd $(WEB) && pnpm dev

standin:  ## Like `make dev`, with web chat and Models on the pipeline engine's stand-in (Phase 5).
	BRAIN_ENGINE=standin $(MAKE) -j2 server web

front-door:  ## The front-door suite (spec 25.1): run on every change to the lead loop or channels.yaml.
	uv run pytest tests/aiplatform/test_front_door.py tests/control_center/test_engine_chat.py

types:  ## Regenerate the front end's API types from the server's models.
	mkdir -p build
	uv run python scripts/export_openapi.py build/openapi.json
	cd $(WEB) && pnpm types

PREVIEW_DIR := $(WEB)/src/preview

mock-data:  ## Re-export the mock world and re-record the server's answers for the preview.
	uv run python scripts/export_mock_world.py $(PREVIEW_DIR)/mock-world.json
	uv run python scripts/record_mock_parity.py $(PREVIEW_DIR)/parity.json
	uv run python scripts/export_settings_defaults.py config/settings.defaults.yaml

preview: mock-data  ## The in-browser preview: the app and its mock backend in one HTML file.
	cd $(WEB) && pnpm build:preview
	@echo "Preview: $(WEB)/dist-preview/brain-preview.html"

lint:  ## Every style, type, docstring, dead-code and duplication check, and shellcheck on the Mac scripts.
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run mypy --follow-imports=silent $(filter-out scripts/local-coder/run.py,$(wildcard scripts/local-coder/*.py))
	uv run lint-imports
	uv run pydoclint src
	uv run vulture
	uv run shellcheck -x -S warning scripts/phase0/*.sh scripts/phase3/*.sh scripts/install/*.sh scripts/hardware-acceptance/*.sh scripts/local-coder/image/*.sh scripts/local-coder/image/web-check
	cd $(WEB) && pnpm lint && pnpm exec tsc -b

test:  ## Server and front-end tests.
	uv run pytest
	cd $(WEB) && pnpm test

build:  ## Build the front end and check the initial JavaScript budget.
	cd $(WEB) && pnpm build && pnpm size

A11Y_PORT := 8499

a11y: build  ## axe on every page in a real browser, Day and Night, phone and desktop (spec 17.16).
	@# Refuse a taken port: otherwise the check would scan whatever server is already there.
	@! curl -sf http://127.0.0.1:$(A11Y_PORT)/health >/dev/null || \
		{ echo "a11y: port $(A11Y_PORT) is already in use; stop that server first." >&2; exit 1; }
	BRAIN_DEV_IDENTITY=1 BRAIN_PORT=$(A11Y_PORT) uv run python -m control_center & server=$$!; \
	trap 'kill $$server 2>/dev/null' EXIT; \
	for _ in $$(seq 50); do \
		kill -0 $$server 2>/dev/null || { echo "a11y: Brain exited during start-up." >&2; exit 1; }; \
		curl -sf http://127.0.0.1:$(A11Y_PORT)/health >/dev/null && break; sleep 0.2; \
	done; \
	curl -sf http://127.0.0.1:$(A11Y_PORT)/health >/dev/null || \
		{ echo "a11y: Brain did not answer /health within 10 s." >&2; exit 1; }; \
	cd $(WEB) && BRAIN_URL=http://127.0.0.1:$(A11Y_PORT) pnpm a11y

corners: preview  ## Concentric corners: every page, phone and desktop, in a real browser (spec 7.12).
	cd $(WEB) && pnpm corners

motion: preview  ## Nothing appears or flashes: every page and control in a real browser (spec 7.14).
	@# MOTION_SHARD=k/n checks one of n slices; CI runs the eight slices side by side.
	cd $(WEB) && pnpm motion

generated:  ## Fails if the generated API types or the preview's mock data are out of date.
	$(MAKE) mock-data
	git diff --exit-code -- $(PREVIEW_DIR)/mock-world.json $(PREVIEW_DIR)/parity.json \
		config/settings.defaults.yaml
	mkdir -p build
	uv run python scripts/export_openapi.py build/openapi.json
	cd $(WEB) && pnpm types
	git diff --exit-code -- $(WEB)/src/api/schema.d.ts

ci: lint test a11y corners motion generated  ## Everything CI checks (a11y includes the build and bundle budget).

install-dry-run:  ## Print every step the Phase 1-5 installer would take (scripts/install/RUNBOOK.md).
	scripts/install/install.sh --dry-run

containment:  ## On the Mac only, after the Phase 3 install: the containment suite (spec 25.1).
	scripts/phase3/containment.sh
