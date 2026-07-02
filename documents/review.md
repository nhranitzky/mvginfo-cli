# Review: mvginfo-cli

Bewertet gegen [CLI Design Principles](../../../../../skills-marketplace/plugins/llmcli/references/cli-design-principles.md) und [CLI in Python](../../../../../skills-marketplace/plugins/llmcli/references/cli-python.md).

Geprüfte Dateien: `mvginfo/cli.py`, `core.py`, `output.py`, `models.py`, `run.py`, `__main__.py`, beide `pyproject.toml`, `Makefile`, `tests/test_cli.py`, `README.md`.

## Zusammenfassung

Die Struktur folgt dem geforderten Layout sauber (cli/core/output/models getrennt, PEP 723 `run.py`, zwei `pyproject.toml`). Haupt-Findings betreffen den `--json`-Flag-Stil, fehlende `--limit`-Governance/Pagination-Hinweise bei `connections`/`departures`, sowie einen In-Prozess-Default für `--output`, der von der TTY-Erkennungsregel abweicht.

## Findings

### Blocker

Keine.

### Warning

1. **`--json` statt `--output text|json` (Verstoß gegen "Structured Output" / "Data Format")**
   - `cli.py` verwendet für jeden Befehl einen booleschen `--json`-Flag statt eines einheitlichen `--output`/`-o`-Schalters mit `text`/`json` (und optional `toon`).
   - Die Prinzipien fordern explizit ein `--output json` bzw. `-o json`-Muster sowie TTY-basierte Default-Wahl (interaktiv → `text`, nicht-interaktiv → `json`). Aktuell ist der Default in jedem Fall `text` (`False`), unabhängig vom TTY-Status.
   - Fix: `OutputFormat`-Enum ist in `output.py` bereits vorhanden — es fehlt nur der CLI-seitige `--output`-Parameter. Empfehlung: `--output {text,json}` mit `isatty()`-Default einführen; `--json` optional als Alias/Deprecation-Pfad beibehalten, falls Rückwärtskompatibilität gewünscht ist.

<comment>Änderung durchführen </comment>

2. **Kein `--limit`-Truncation-Hinweis / kein `truncated`-Feld (Verstoß gegen "Token Efficiency")**
   - `stations`, `departures`, `connections` unterstützen `--limit`, aber weder Text- noch JSON-Output melden, ob das Ergebnis abgeschnitten wurde (`truncated=true`).
   - Besonders bei `find_nearby` (stations) und `get_connections` ist nicht erkennbar, ob mehr Ergebnisse existiert hätten.
   - Fix: In den Pydantic-Response-Modellen bzw. einer Wrapper-Struktur ein `truncated: bool`-Feld ergänzen, sobald `len(result) == limit` (oder mehr Rohdaten vorlagen als zurückgegeben wurden).

   <comment>Änderung durchführen </comment>

3. **Keine strukturierte Fehler-`suggestion` bei allen Fehlerpfaden**
   - `_err()` unterstützt `suggestion`, wird aber nicht konsistent gesetzt (z. B. bei `API_ERROR` aus `ClientError` nie, bei `ARG_CONFLICT` nie). Das ist kein Blocker, da optional, aber die Prinzipien empfehlen es explizit ("recovery suggestion") überall, wo der Agent den Fehler beheben kann.
   - Fix: Bei `API_ERROR` z. B. `suggestion="retry or check network connectivity"` ergänzen, bei `ARG_CONFLICT` einen Hinweis auf die erlaubte Kombination.

 <comment>Änderung durchführen </comment>

### Suggestion

4. **`--help`-Beispiele fehlen auf Befehlsebene**
   - Jeder Befehl hat nur eine einzeilige Docstring (`"""Search MVG stations..."""`), aber keine Beispielaufrufe im `--help`-Text selbst (nur im README). Die Prinzipien fordern "Include realistic examples" direkt im `--help`.
   - Fix: `epilog=` oder erweiterte Docstrings mit `Examples:`-Block pro Typer-Command ergänzen.

<comment>Fixen</comment>

5. **Kein maschinenlesbares Command-Discovery (`commands list --output json` / `schema`)**
   - Bei nur 4 Befehlen ist das laut Prinzipien optional ("For very complex CLIs"), aktuell also kein echtes Problem — nur als Hinweis für künftiges Wachstum vermerkt.

<comment>Fixen</comment>

6. **`find_station` behandelt jede Exception pauschal als `ClientError`**
   - `core.py:33-48` fängt `Exception` breit ab und verpackt sie 1:1 in `ClientError(str(exc))`. Das ist für einen kleinen Wrapper um `mvg_api` akzeptabel, verschleiert aber z. B. Netzwerk- vs. Parsing-Fehler im `error`-Code (immer `API_ERROR`). Kein Blocker, da die Prinzipien nur "distinguishable exit codes" fordern und die Exit-Codes (0/1/2) bereits konsistent sind — aber ein feingranularerer `error`-Code (`NETWORK_ERROR` vs. `PARSE_ERROR`) würde Agenten bei der Fehlerbehandlung helfen.

<comment>Fixen</comment>


7. **Keine explizite Validierung gegen Steuerzeichen/Path-Traversal in `query`/`station`-Inputs** ("Treat Inputs as Hostile")
   - Freitext-Inputs (`stations QUERY`, `--from`/`--to`) werden ungefiltert an die MVG-API weitergereicht. Da es sich um reine Lesezugriffe auf eine externe API ohne Dateisystem-/Shell-Interaktion handelt, ist das Risiko gering — aber formal ein Abweichen vom Prinzip. Kein Blocker.

<comment>Fixen</comment>

## Positiv (Konformität)

- Layout entspricht exakt dem geforderten Schema (`cli.py`/`core.py`/`output.py`/`models.py`/`run.py`/`__main__.py`, zwei `pyproject.toml`).
- `run.py` ist korrekt als PEP 723 Standalone-Skript mit `sys.path.insert` implementiert.
- Exit-Codes sind konsistent dokumentiert und getestet (0/1/2).
- JSON-Fehlerausgabe mit `{"error": code, "message": ...}` auf stdout — folgt exakt dem empfohlenen Muster.
- Kein globaler `@app.callback()`-State — jeder Befehl hat sein eigenes `--json`, was die im Guide beschriebene UX-Falle vermeidet.
- `output.py` übernimmt alle Rendering-Verantwortung; `cli.py` bleibt dünn (Validierung, Core-Aufruf, Rendering-Dispatch).
- `core.py` kennt kein Typer, gibt ausschließlich Pydantic-Modelle zurück oder wirft `ClientError`.
- Relative Imports (`.core`, `.output`, `.models`) korrekt verwendet.
- `ruff line-length = 120` bereits gesetzt (bekannte Falle vermieden).
- Tests nutzen `CliRunner()` ohne `mix_stderr` (bekannte Falle vermieden) und decken Text-/JSON-Modus, fehlende/konfliktäre Args, Fehler-Pfade ab.
- Beide `pyproject.toml` stimmen bei `requires-python` (`>=3.13,<3.14`) überein — Dependency-Duplikation korrekt synchron gehalten.
- README ist vollständig (drei Ausführungsmodi, Exit-Codes, Projektlayout, Beispiele) und auf Englisch.
