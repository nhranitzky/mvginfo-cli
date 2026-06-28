# mvginfo Simplification Report

Review of `/Users/hran/Projects/hermes/clis/mvginfo-cli/mvginfo/` for reuse, simplification, efficiency, and clarity. No changes were applied — this is a written report only. Functionality-preserving suggestions throughout.

Severity legend: **warning** = correctness/maintainability risk worth addressing; **suggestion** = clarity/consistency improvement.

---

## cli.py

### 1. `_err` is effectively `NoReturn`; the `return` statements after it are dead code — **warning**
`_err` always ends with `raise typer.Exit(...)`, so every `return` that follows a `_err(...)` call is unreachable (lines 71, 86, 113, 124, 128, 161, 164, 169, 197). They exist only to satisfy the type checker / reader, which is misleading.

Fix: annotate the helper so the type checker knows control never returns, then delete the dead `return`s.
```python
from typing import NoReturn

def _err(message: str, code: str, json_out: bool, exit_code: int = 1, suggestion: str = "") -> NoReturn:
    render_error(message, code, OutputFormat.json if json_out else OutputFormat.text, suggestion)
    raise typer.Exit(exit_code)
```
After this, the trailing `return` lines can be removed and `find_nearby(lat, lng)  # type: ignore[arg-type]` is reachable only when `lat`/`lng` are non-None, so the ignore can stay or be replaced with an `assert lat is not None and lng is not None`.

### 2. The `parse_transport_types` try/except block is duplicated three times — **suggestion**
The exact same eight-line guard appears in `departures_cmd`, `connections_cmd`, and `disruptions_cmd`:
```python
try:
    tt = parse_transport_types(transport) if transport else None
except ValueError as exc:
    _err(str(exc), "INVALID_ARG", json_out, exit_code=2)
    return
```
Fix: extract a small helper in cli.py that maps the parse error onto `_err`:
```python
def _parse_transport(transport: Optional[str], json_out: bool) -> list[str] | None:
    if not transport:
        return None
    try:
        return parse_transport_types(transport)
    except ValueError as exc:
        _err(str(exc), "INVALID_ARG", json_out, exit_code=2)  # raises
```
Each command becomes `tt = _parse_transport(transport, json_out)`.

### 3. `find_station` + not-found `_err` pattern is repeated four times — **suggestion**
The resolve-or-error sequence appears in `stations_cmd`, `departures_cmd`, and twice in `connections_cmd` (origin + destination). A helper centralizes the message and code:
```python
def _resolve(name: str, json_out: bool, label: str = "Station") -> Station:
    station = find_station(name)
    if station is None:
        _err(f'{label} "{name}" not found.', "NOT_FOUND", json_out,
             suggestion="mvginfo stations <name> to search")  # raises
    return station
```
Note this also requires the `find_station` call itself to remain inside the existing `try/except ClientError`, so scope carefully if applied.

### 4. `--lines` means two different things across commands — **suggestion**
In `stations_cmd`, `--lines` is a boolean flag (`with_lines`) that triggers an extra API call. In `departures_cmd` and `disruptions_cmd`, `--lines` is a value option for line filtering. Same flag name, different semantics — a usability papercut for agents/users. Consider renaming the stations flag to `--with-lines` (keeping `--lines` reserved for filters) if a small CLI break is acceptable.

### 5. `disruptions` sort key lives in the command, rendering re-derives the same condition — **suggestion**
`cli.py:200` sorts by `0 if d.type == "INCIDENT" else 1`, and `output.py:148` picks the icon with the same `d.type == "INCIDENT"` test. The "INCIDENT is primary" concept is split across two files. Minor; consider centralizing the incident/non-incident distinction (e.g., a property on `Disruption`) so both ordering and icon derive from one place.

---

## core.py

### 6. `find_station` builds `Station` twice — **suggestion**
Both branches construct a `Station` from differently-named source fields. The duplication can collapse by normalizing the source object first:
```python
def _to_station(src, station_id: str) -> Station:
    return Station(id=station_id, name=src.name, place=src.place,
                   latitude=src.latitude, longitude=src.longitude)
```
Then the `de:` branch passes `s.id` and the location branch passes `loc.globalId or ""`. Reduces the chance of the two constructions drifting apart.

### 7. `get_disruptions`: `msg_tts` is built as a set, cast to list, then cast back to a set — **suggestion / minor efficiency**
Line 194 creates a set comprehension wrapped in `list(...)`, and line 198 does `set(msg_tts) & wanted`, re-creating a set. Keep the set around and order only for output:
```python
msg_tts_set = {ln.transportType.upper() for ln in msg.lines if ln.transportType}
...
if transport_types and not msg_tts_set & {t.upper() for t in transport_types}:
    continue
...
transport_types=sorted(msg_tts_set),  # stable, deduped order for display/JSON
```
This also gives deterministic ordering in output (the current `list(set(...))` order is non-deterministic across runs). The two nested `if` blocks (lines 196–199 and 201–203) can likewise each fold into a single `if cond: continue`.

### 8. `wanted` set is recomputed per message inside the loop — **suggestion / minor efficiency**
`{t.upper() for t in transport_types}` is built on every iteration (line 197). Hoist it (and the `line_filter` is already a set) above the loop so each comprehension runs once.

### 9. New `SyncApi()` instantiated on every call — **suggestion**
`_api()` returns a fresh `SyncApi()` for each of the up-to-three calls a single command makes (e.g. `connections_cmd` resolves origin, destination, then routes = three clients). If `SyncApi` is cheap this is fine; if it sets up a session/connection pool, constructing one per call wastes setup. Consider a module-level lazily-cached instance (`functools.lru_cache` on `_api`) unless there is a reason each call needs isolation. Confirm `SyncApi` is stateless-safe before applying.

### 10. Inconsistent error strategy between `get_station_lines` and its siblings — **suggestion (intentional, worth a comment)**
`get_station_lines` swallows all exceptions and returns `[]`, while every other fetcher raises `ClientError`. This looks deliberate (line details are a best-effort enrichment behind `--lines`), but the divergence is silent. Add a one-line comment stating that line lookup is best-effort and must not fail the command, so a future reader doesn't "fix" it into a raise.

### 11. Three near-identical `except Exception as exc: raise ClientError(str(exc)) from exc` wrappers — **suggestion**
`find_station`, `find_nearby`, `get_departures`, `get_connections`, and `get_disruptions` repeat the same translate-to-ClientError boilerplate. A small decorator or context manager (`with _as_client_error():`) would remove the repetition:
```python
@contextmanager
def _as_client_error():
    try:
        yield
    except Exception as exc:
        raise ClientError(str(exc)) from exc
```
Caveat: in `find_station` the current `try` also wraps the `Station(...)` construction; preserve or tighten that scope intentionally rather than by accident.

---

## models.py

### 12. `int` timestamp fields documented only by comment — **suggestion**
`Departure.planned_time` / `realtime_time` are millisecond epoch ints, conveyed by trailing comments (lines 24–25). This is fine and clear; no change needed. Optionally a shared `# ms epoch` type alias documents intent, but the comments are adequate — flagging only so it's a conscious choice.

### 13. Mutable defaults (`= []`) — **no action (safe)**
`Station.lines = []`, `Disruption.lines = []`, etc. look like the classic mutable-default trap, but Pydantic v2 deep-copies field defaults per instance, so these are safe. Noting explicitly so it isn't "fixed" unnecessarily.

---

## output.py

### 14. JSON-dump branch duplicated in all three renderers — **suggestion**
`render_stations`, `render_departures`, `render_connections`, and `render_disruptions` each open with the identical pattern:
```python
if fmt == OutputFormat.json:
    print(_json.dumps([x.model_dump() for x in items], ensure_ascii=False, indent=2))
    return
```
Extract one helper:
```python
def _dump_json(items: list[BaseModel]) -> None:
    print(_json.dumps([i.model_dump() for i in items], ensure_ascii=False, indent=2))
```
Each renderer becomes `if fmt == OutputFormat.json: return _dump_json(items)`.

### 15. The `═ × 60` header block is repeated three times — **suggestion**
`render_departures`, `render_connections`, and `render_disruptions` each print `\n` + rule + title + rule. Extract:
```python
def _print_header(title: str) -> None:
    rule = "═" * 60
    console.print(f"\n{rule}")
    console.print(f"  {title}")
    console.print(rule)
```
Callers pass `f"🚏 {station.name}, {station.place}  –  {now_str}"` etc. Removes the magic `60` from three sites.

### 16. `import json as _json` alias is unusual — **suggestion**
There is no local `json` name to avoid colliding with, so the `_json` alias adds noise. Plain `import json` (and `json.dumps`) reads more conventionally. Trivial, apply only alongside other output.py edits to keep the diff focused.

### 17. `payload: dict` is under-annotated — **suggestion**
`render_error` line 170 annotates `dict` with no parameters. `dict[str, str]` documents the shape and lets the type checker catch a wrong value type.

### 18. Renderer signatures are inconsistent: object vs. raw strings — **suggestion**
`render_departures` receives a `Station` object (and uses `station.name`/`station.place`), while `render_connections` receives `origin`/`destination` as raw strings (the user's input, not resolved station names). This means connection headers echo the user's typed query rather than the canonical station name shown elsewhere. If consistency is desired, pass the resolved `Station` objects to `render_connections` and use their `.name`. Behavioral change to header text — confirm desired before applying.

---

## Cross-cutting / lower priority

### 19. `find_nearby` builds all `Station` objects, then cli slices `[:limit]` — **suggestion / minor efficiency**
`cli.py:78` slices after `find_nearby` has already constructed every `Station`. Passing `limit` into `find_nearby` (and slicing the raw API result before model construction) avoids building objects that are immediately discarded. Negligible at current result sizes; apply only if `get_nearby` can return many entries.

### 20. `run.py` script-header dependency drift — **suggestion**
The PEP 723 header in `run.py` pins `async-mvg-api>=0.3`, `pydantic>=2.7`, `typer>=0.12`, but the code imports `rich` (`output.py`) and `mvg_api.v3.syncapi`. If `rich` is not a transitive dependency of the listed packages, a `uv run run.py` could fail to resolve it. Verify `rich` is declared (here or in `pyproject.toml`) so the standalone runner stays reproducible.

---

## Summary of highest-value items
1. **#1** — mark `_err` as `NoReturn`, delete the dead `return`s (correctness clarity).
2. **#2 / #3** — collapse the repeated transport-parse and resolve-station guards in cli.py.
3. **#7 / #8** — fix the set→list→set round-trip and per-iteration set rebuild in `get_disruptions` (also makes output ordering deterministic).
4. **#14 / #15** — extract the JSON-dump and header helpers in output.py.

All items above preserve current behavior except **#4**, **#5**, and **#18**, which are explicitly flagged as visible/CLI-surface changes to confirm before applying.
