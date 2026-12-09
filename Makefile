# Haven developer commands. Nothing here installs anything globally.
#   make dev    server on 127.0.0.1:8765 (token "dev", vault .dev-vault) + Vite on 127.0.0.1:5173
#   make web    build the interface into server/haven/webdist (commit the result)
#   make test   run the server tests
#   make serve  run the server alone the way the app does (random port and token)

DEV_PORT  ?= 8765
DEV_TOKEN ?= dev
DEV_VAULT ?= $(CURDIR)/.dev-vault

.PHONY: dev web test serve setup

setup:
	cd server && uv sync --all-extras
	cd web && pnpm install --frozen-lockfile

dev:
	@echo "Open http://127.0.0.1:5173  (API: http://127.0.0.1:$(DEV_PORT)/?token=$(DEV_TOKEN))"
	@(cd server && exec uv run --all-extras haven serve --port $(DEV_PORT) --token $(DEV_TOKEN) --vault "$(DEV_VAULT)" --log-level info) & \
	server=$$!; \
	(cd web && HAVEN_API=http://127.0.0.1:$(DEV_PORT) HAVEN_TOKEN=$(DEV_TOKEN) exec pnpm dev) & \
	web=$$!; \
	trap 'kill $$server $$web 2>/dev/null; wait' INT TERM EXIT; \
	wait

web:
	cd web && pnpm build

test:
	cd server && uv run --all-extras pytest -q

serve:
	cd server && uv run --all-extras haven serve
