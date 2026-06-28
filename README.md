# mvginfo CLI

CLI for real-time MVG (Münchner Verkehrsgesellschaft) public transport information. Designed for both human use and AI agents.

## Running

### 1. Installed tool

Build and install permanently:

```bash
uv build
uv tool install dist/mvginfo_cli-1.0.0-py3-none-any.whl
mvginfo --help
```

Or install directly from source:

```bash
uv tool install .
mvginfo --help
```

### 2. Without installation (PEP 723 script)

Run the script directly — `uv` resolves and caches dependencies automatically:

```bash
uv run mvginfo/run.py --help
uv run mvginfo/run.py departures Marienplatz --json
```

Works from any directory, no `uv sync` required.

### 3. Local development

```bash
uv sync
uv run mvginfo --help
```

## Commands

```
mvginfo stations QUERY [--lat LAT --lng LNG] [--with-lines] [--limit N] [--json]
mvginfo departures STATION [--limit N] [--offset MIN] [--transport T,T] [--lines L,L] [--json]
mvginfo connections --from STATION --to STATION [--limit N] [--transport T,T] [--json]
mvginfo disruptions [--transport T,T] [--lines L,L] [--json]
```

All commands support `--json` for machine-readable output on stdout.

## Examples

```bash
# Search station by name
mvginfo stations Marienplatz

# Search nearby stations by GPS
mvginfo stations --lat 48.137 --lng 11.575

# Station search with line details
mvginfo stations Marienplatz --with-lines --json

# Real-time departures (with 5-minute walking offset)
mvginfo departures Marienplatz --offset 5 --limit 10

# Filter by transport type and line
mvginfo departures "Karlsplatz (Stachus)" --transport UBAHN,SBAHN --lines U4,U5

# Journey planner
mvginfo connections --from Marienplatz --to Ostbahnhof --json

# Current disruptions for U-Bahn
mvginfo disruptions --transport UBAHN
```

## Transport types

`UBAHN`, `SBAHN`, `TRAM`, `BUS`, `BAHN`, `REGIONAL_BUS`, `SCHIFF`, `SEV`

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Application error (station not found, API error) |
| 2 | Invalid input (missing or conflicting arguments) |

## Project layout

```
mvginfo-cli/
├── pyproject.toml      # installable package
├── Makefile
├── README.md
├── tests/
│   └── test_cli.py
└── mvginfo/
    ├── pyproject.toml  # runtime deps for skill/script mode
    ├── run.py          # PEP 723 standalone entry point
    ├── cli.py          # Typer commands
    ├── core.py         # MVG API client and domain logic
    ├── models.py       # Pydantic output models
    └── output.py       # text and JSON rendering
```

## API

Built on [async-mvg-api](https://github.com/Plutokekz/MVG-Api) — an unofficial, sync/async wrapper for the MVG backend with Pydantic schema validation. Covers all known endpoints as of early 2026 (`bgw-pt/v3`).

## Runtime dependencies

| Library | Version | Purpose |
|---------|---------|---------|
| [`async-mvg-api`](https://github.com/Plutokekz/MVG-Api) | ≥0.3 | Unofficial MVG API wrapper — provides `SyncApi` with Pydantic-validated responses; requires Python ≥3.13,<3.14 |
| [`typer`](https://typer.tiangolo.com/) | ≥0.12 | CLI framework — argument parsing, `--help` generation, exit codes |
| [`pydantic`](https://docs.pydantic.dev/) | ≥2.7 | Data models for structured JSON output (`Station`, `Departure`, `Connection`, `Disruption`) |
| [`rich`](https://rich.readthedocs.io/) | (bundled with typer) | Terminal formatting — tables, coloured output; no separate install needed |

## Development

```bash
make install     # uv sync
make test        # pytest with coverage
make lint        # ruff check
make typecheck   # mypy
make check       # lint + typecheck + test
make build       # uv build
make run ARGS="departures Marienplatz --json"
```

## License

MIT

## AI Usage

This project was developed with AI assistance and human review/testing.
