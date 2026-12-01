.PHONY: install backend frontend s11-check s11-ui-smoke

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm ci

backend:
	cd backend && ./run.sh

frontend:
	cd frontend && npm run dev

s11-check:
	cd backend && .venv/bin/python scripts/s11_scenario.py

s11-ui-smoke:
	node backend/scripts/ui_smoke.cjs
