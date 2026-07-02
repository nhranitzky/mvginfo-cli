# Implementation Plan: Review-Fixes mvginfo-cli

Basis: `documents/review.md` (kommentiert). Alle 7 Findings sind zur Umsetzung freigegeben. Entscheidungen wurden im Interview geklärt (siehe unten je Punkt).

## Entscheidungen

1. **`--output text|json` ersetzt `--json` vollständig** (Breaking Change, kein Alias). TTY-Default: interaktiv → `text`, nicht-interaktiv → `json`.
2. **JSON-Ausgabe wird auf Wrapper-Objekt `{items: [...], truncated: bool}` umgestellt** für `stations`, `departures`, `connections` (Breaking Change der Top-Level-Struktur). `disruptions` hat kein `--limit`, bleibt daher als reine Liste — konsistent mit dem, was tatsächlich truncatable ist.
3. **Fehler-`suggestion`** wird bei `API_ERROR`, `NETWORK_ERROR` und `ARG_CONFLICT` ergänzt.
4. **`--help`-Beispiele** als erweiterte Docstring mit `Examples:`-Block pro Command.
5. **`mvginfo commands --output json`** als neuer, einfacher Subcommand mit statischer Metadaten-Liste.
6. **Zwei Fehlercodes:** `NETWORK_ERROR` (Verbindungs-/Timeout-Fehler) vs. `API_ERROR` (alles andere aus der `mvg_api`).
7. **Input-Validierung:** Kontrollzeichen (`\x00`–`\x1f` außer normalem Whitespace) in Freitext-Inputs (`query`, `--from`, `--to`) werden mit `INVALID_ARG` (exit 2) abgelehnt, vor dem API-Call.

## Checkliste

### 1. `--output` Flag (ersetzt `--json`)
- [x] `output.py`: `OutputFormat`-Enum bleibt (`text`, `json`), keine Änderung nötig.
- [x] `cli.py`: In allen 4 Commands `json_out: bool = typer.Option("--json", ...)` durch `output: OutputFormat = typer.Option("--output", "-o", ...)` ersetzen.
- [x] TTY-Default implementieren: `sys.stdout.isatty()` → `text`, sonst `json`, als Default-Callback oder `default_factory`.
- [x] `_err()` Signatur von `json_out: bool` auf `fmt: OutputFormat` umstellen; alle Aufrufer anpassen.
- [x] Alle `_resolve`, `_parse_transport` Hilfsfunktionen entsprechend anpassen.
- [x] `tests/test_cli.py`: alle `"--json"`-Aufrufe auf `"--output", "json"` ändern; Text-Modus-Tests ggf. explizit `"--output", "text"` setzen (da CliRunner kein reales TTY hat → Default wäre sonst `json`).
- [x] `README.md`: Command-Übersicht, Beispiele und Exit-Codes-Abschnitt aktualisieren (`--json` → `--output json`).

### 2. `truncated`-Wrapper für limitierte Listen
- [x] `models.py`: Neues generisches Wrapper-Modell, z. B. `class ListResult(BaseModel, Generic[T]): items: list[T]; truncated: bool`.
- [x] `core.py`: `find_nearby`, `get_departures`, `get_connections` geben weiterhin reine Listen zurück (Core bleibt frei von Presentation-Concerns) — Truncation-Erkennung erfolgt in `cli.py` (Vergleich `len(result) >= limit` vor dem Slicing) und wird als zusätzlicher Parameter an `output.py` durchgereicht.
- [x] `output.py`: `render_stations`, `render_departures`, `render_connections` bekommen einen `truncated: bool`-Parameter; JSON-Zweig gibt `{"items": [...], "truncated": ...}` aus; Text-Zweig zeigt bei `truncated=True` eine Hinweiszeile (`"… showing first N results, more available"`).
- [x] `disruptions` unverändert lassen (keine `--limit`-Option vorhanden).
- [x] `tests/test_cli.py`: JSON-Assertions von `data[0][...]` auf `data["items"][0][...]` umstellen; neue Tests für `truncated=True`/`False` ergänzen.

### 3. Erweiterte Fehler-`suggestion`
- [x] `cli.py`: Bei `API_ERROR`/`NETWORK_ERROR` (siehe Punkt 6) jeweils passende `suggestion` ergänzen (z. B. `"retry, or check network connectivity"` für `NETWORK_ERROR`).
- [x] Bei `ARG_CONFLICT` (stations: QUERY + `--lat`) `suggestion` ergänzen (`"use either QUERY or --lat/--lng, not both"`).
- [x] Tests für die neuen `suggestion`-Werte ergänzen (mind. 1 Fall je neuer Code).

### 4. `--help`-Beispiele
- [x] Docstrings aller 4 Commands (`stations_cmd`, `departures_cmd`, `connections_cmd`, `disruptions_cmd`) um `Examples:`-Block erweitern, analog zu den README-Beispielen.
- [x] Manuell prüfen: `uv run mvginfo <command> --help` zeigt die Beispiele lesbar an (Rich-Markup, falls nötig).

### 5. `mvginfo commands --output json`
- [x] `cli.py`: Neuer Command `commands_cmd`, gibt statische Liste `[{"name": ..., "description": ..., "options": [...]}]` zurück; nutzt denselben `--output`-Mechanismus wie die anderen Commands (Default hier ggf. direkt `json`, da primär für Agenten gedacht — Text-Modus liefert einfache Auflistung).
- [x] `models.py`: Kleines `CommandInfo`-Modell für den Output.
- [x] `output.py`: `render_commands()`-Funktion ergänzen.
- [x] Test: `mvginfo commands --output json` liefert alle 4 (bzw. 5 inkl. sich selbst) Befehle.

### 6. Granularere Fehlercodes (`NETWORK_ERROR` vs `API_ERROR`)
- [x] `core.py`: In `find_station`, `find_nearby`, `get_departures`, `get_connections`, `get_disruptions` zwischen Netzwerk-Exceptions (`httpx.ConnectError`, `httpx.TimeoutException`, `ConnectionError`, `TimeoutError` — je nachdem was `mvg_api`/`httpx` tatsächlich wirft) und übrigen Exceptions unterscheiden.
- [x] Neue Exception-Klasse `NetworkError(ClientError)` einführen, damit `cli.py` unterscheiden kann, ohne den Exception-Typ von `mvg_api` direkt zu kennen.
- [x] `cli.py`: `except NetworkError` → `code="NETWORK_ERROR"`, `except ClientError` → `code="API_ERROR"` (Reihenfolge beachten: spezifischer Except-Block zuerst).
- [x] Tests: mind. 1 Test pro betroffenem Command, der `NetworkError` simuliert und `NETWORK_ERROR` im JSON-Output erwartet.

### 7. Kontrollzeichen-Validierung
- [x] `core.py` oder neue kleine Helper-Funktion `_validate_freetext(value: str) -> None`, die bei Fund eines Kontrollzeichens (`re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value)`) einen `ValueError` wirft (normale Whitespace `\t\n\r` sind erlaubt, da unproblematisch und ggf. durch Copy-Paste entstehen).
- [x] `cli.py`: Validierung für `query` (stations), `station` (departures), `origin`/`destination` (connections) vor dem jeweiligen `_resolve`/API-Aufruf; bei Fehler `_err(..., "INVALID_ARG", ..., exit_code=2)`.
- [x] Tests: je ein Fall mit eingebettetem Kontrollzeichen (z. B. `"Marien\x07platz"`) pro betroffenem Command, erwartet `exit_code == 2`.

## Reihenfolge der Umsetzung

1. Punkt 1 (`--output`) zuerst, da er die Signatur aller Commands und `_err()` betrifft und alle anderen Punkte darauf aufbauen.
2. Punkt 2 (`truncated`-Wrapper), da er die JSON-Struktur erneut ändert — beide Breaking Changes in einem Rutsch, um Tests nicht doppelt umzuschreiben.
3. Punkte 3, 6, 7 (Fehlerbehandlung) zusammen, da sie alle `cli.py`/`core.py`-Fehlerpfade betreffen.
4. Punkt 4 (Docstrings) — unabhängig, jederzeit möglich.
5. Punkt 5 (`commands`-Subcommand) zuletzt, da er auf dem finalen `--output`-Muster aufbaut.
6. Abschließend: `make check` (lint + typecheck + test), README final durchsehen, Coverage-Ziel (≥80 %) prüfen.

## Definition of Done

- [x] `ruff check` und `pytest` (40 Tests) laufen grün.
- [ ] `mypy --strict` grün — **nicht erreicht**: 2 Fehler (`output.py` `dict`-Typparameter, `cli.py` unused `type: ignore`) bestanden bereits vor diesem Review unverändert auf `main` und liegen außerhalb der 7 Findings; nicht angefasst (surgical changes).
- [ ] Coverage ≥80 % — **nicht erreicht**: 73 % (vorher 69 %), Rest liegt fast vollständig in `core.py` (echte API-Aufrufe, nicht durch die CLI-Tests gemockt); war bereits vor dem Review unter dem Ziel und ist kein eigenes Finding.
- [x] `README.md` spiegelt `--output` statt `--json`, neuen `commands`-Subcommand, aktualisierte JSON-Beispiele (Wrapper-Objekt) und erweiterte Exit-Codes-Tabelle wider.
- [x] Manueller Smoke-Test: `uv run mvginfo stations Marienplatz --lat 48.137 --output json` liefert korrekten `ARG_CONFLICT` mit `suggestion`; `uv run mvginfo commands --output json` liefert alle 5 Befehle; TTY-Default (non-tty → json) verifiziert.
