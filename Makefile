.PHONY: help install sync test lint format typecheck check build clean run

help:
	@grep -E '^[a-zA-Z_-]+:' Makefile

install:
	uv sync

sync:
	uv sync

test:
	uv run pytest tests/ --cov=mvginfo --cov-report=term-missing

lint:
	uv run ruff check mvginfo tests

format:
	uv run ruff format mvginfo tests
	uv run ruff check --fix mvginfo tests

typecheck:
	uv run mypy mvginfo

check: lint typecheck test

build:
	uv build

clean:
	rm -rf dist/
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type d -name .pytest_cache -exec rm -rf {} +
	find . -type d -name .mypy_cache -exec rm -rf {} +
	find . -type d -name .ruff_cache -exec rm -rf {} +

run:
	uv run mvginfo $(ARGS)

commit:
	git add -A
	git commit -m "$(MSG)"

push:
	git push

