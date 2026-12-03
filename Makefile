.PHONY: setup lint fmt typecheck test lock check
setup:
	uv sync
lint:
	uv run ruff check .
fmt:
	uv run ruff format . && uv run ruff check --fix .
typecheck:
	uv run --locked ty check src tests
test:
	uv run pytest -q
lock:
	uv lock --check
check: lint typecheck test lock
