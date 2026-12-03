.PHONY: setup lint fmt typecheck test check
setup:
	uv sync
lint:
	uv run ruff check .
fmt:
	uv run ruff format . && uv run ruff check --fix .
typecheck:
	uv run ty check
test:
	uv run pytest -q
check: lint typecheck test
