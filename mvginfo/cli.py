from __future__ import annotations

import sys
from typing import Annotated, NoReturn, Optional

import typer

from .core import (
    ClientError,
    NetworkError,
    find_nearby,
    find_station,
    get_connections,
    get_departures,
    get_disruptions,
    get_station_lines,
    parse_line_filter,
    parse_transport_types,
    validate_freetext,
)
from .models import CommandInfo, Station
from .output import (
    OutputFormat,
    render_commands,
    render_connections,
    render_departures,
    render_disruptions,
    render_error,
    render_stations,
)

app = typer.Typer(no_args_is_help=True)

_NETWORK_SUGGESTION = "retry, or check network connectivity"


def _resolve_fmt(output: OutputFormat | None) -> OutputFormat:
    if output is not None:
        return output
    return OutputFormat.text if sys.stdout.isatty() else OutputFormat.json


def _err(message: str, code: str, fmt: OutputFormat, exit_code: int = 1, suggestion: str = "") -> NoReturn:
    render_error(message, code, fmt, suggestion)
    raise typer.Exit(exit_code)


def _validate(value: str, field: str, fmt: OutputFormat) -> None:
    try:
        validate_freetext(value, field)
    except ValueError as exc:
        _err(str(exc), "INVALID_ARG", fmt, exit_code=2)


def _parse_transport(transport: str | None, fmt: OutputFormat) -> list[str] | None:
    if transport is None:
        return None
    try:
        return parse_transport_types(transport)
    except ValueError as exc:
        _err(str(exc), "INVALID_ARG", fmt, exit_code=2)


def _resolve(name: str, fmt: OutputFormat, label: str = "Station", suggestion: str = "") -> Station:
    station = find_station(name)
    if station is None:
        _err(f'{label} "{name}" not found.', "NOT_FOUND", fmt, suggestion=suggestion)
    return station  # type: ignore[return-value]


_OUTPUT_HELP = "Output format. Defaults to text in a terminal, json otherwise."


# ── stations ──────────────────────────────────────────────────────────────────


@app.command("stations")
def stations_cmd(
    query: Annotated[Optional[str], typer.Argument(help="Station name or global ID")] = None,
    lat: Annotated[Optional[float], typer.Option("--lat", metavar="LAT", help="Latitude (GPS search)")] = None,
    lng: Annotated[Optional[float], typer.Option("--lng", metavar="LNG", help="Longitude (GPS search)")] = None,
    with_lines: Annotated[bool, typer.Option("--with-lines", help="Fetch line details (extra API call)")] = False,
    limit: Annotated[int, typer.Option("--limit", help="Max number of stations for GPS search")] = 10,
    output: Annotated[Optional[OutputFormat], typer.Option("--output", "-o", help=_OUTPUT_HELP)] = None,
) -> None:
    """Search MVG stations by name, global ID, or GPS coordinates.

    Examples:
      mvginfo stations Marienplatz
      mvginfo stations --lat 48.137 --lng 11.575
      mvginfo stations Marienplatz --with-lines --output json
    """
    fmt = _resolve_fmt(output)

    if query is None and lat is None:
        _err(
            "Either QUERY or --lat/--lng is required.",
            "MISSING_ARG",
            fmt,
            exit_code=2,
            suggestion="mvginfo stations Marienplatz  or  mvginfo stations --lat 48.137 --lng 11.575",
        )
    if query is not None and lat is not None:
        _err(
            "QUERY and --lat are mutually exclusive.",
            "ARG_CONFLICT",
            fmt,
            exit_code=2,
            suggestion="use either QUERY or --lat/--lng, not both",
        )
    if lat is not None and lng is None:
        _err("--lat requires --lng.", "MISSING_ARG", fmt, exit_code=2)

    if query is not None:
        _validate(query, "QUERY", fmt)

    truncated = False
    try:
        if query is not None:
            stations = [_resolve(query, fmt, suggestion="mvginfo stations <partial name> to search")]
        else:
            stations = find_nearby(lat, lng)  # type: ignore[arg-type]
            if not stations:
                _err("No stations found near the given coordinates.", "NOT_FOUND", fmt)
            truncated = len(stations) > limit
            stations = stations[:limit]

        if with_lines:
            for s in stations:
                s.lines = get_station_lines(s.id)

    except NetworkError as exc:
        _err(str(exc), "NETWORK_ERROR", fmt, suggestion=_NETWORK_SUGGESTION)
    except ClientError as exc:
        _err(str(exc), "API_ERROR", fmt)

    render_stations(stations, fmt, truncated)


# ── departures ────────────────────────────────────────────────────────────────


@app.command("departures")
def departures_cmd(
    station: Annotated[str, typer.Argument(help="Station name or global ID")],
    limit: Annotated[int, typer.Option("--limit", help="Number of departures")] = 20,
    offset: Annotated[int, typer.Option("--offset", help="Walking offset in minutes")] = 0,
    transport: Annotated[
        Optional[str],
        typer.Option("--transport", metavar="TYPE,TYPE", help="Transport type filter (UBAHN,SBAHN,TRAM,BUS,...)"),
    ] = None,
    lines: Annotated[
        Optional[str], typer.Option("--lines", metavar="LINE,LINE", help="Line filter (U3,S1,...)")
    ] = None,
    output: Annotated[Optional[OutputFormat], typer.Option("--output", "-o", help=_OUTPUT_HELP)] = None,
) -> None:
    """Real-time departure board for a station.

    Examples:
      mvginfo departures Marienplatz --offset 5 --limit 10
      mvginfo departures "Karlsplatz (Stachus)" --transport UBAHN,SBAHN --lines U4,U5
    """
    fmt = _resolve_fmt(output)
    _validate(station, "STATION", fmt)
    tt = _parse_transport(transport, fmt)

    try:
        resolved = _resolve(station, fmt, suggestion="mvginfo stations <name> to search")
        deps = get_departures(resolved.id, limit=limit, offset=offset, transport_types=tt)
    except NetworkError as exc:
        _err(str(exc), "NETWORK_ERROR", fmt, suggestion=_NETWORK_SUGGESTION)
    except ClientError as exc:
        _err(str(exc), "API_ERROR", fmt)

    truncated = len(deps) > limit
    deps = deps[:limit]

    if lines:
        wanted = parse_line_filter(lines)
        deps = [d for d in deps if d.line.upper() in wanted]

    render_departures(resolved, deps, offset, fmt, truncated)


# ── connections ───────────────────────────────────────────────────────────────


@app.command("connections")
def connections_cmd(
    origin: Annotated[str, typer.Option("--from", metavar="STATION", help="Origin station")],
    destination: Annotated[str, typer.Option("--to", metavar="STATION", help="Destination station")],
    limit: Annotated[int, typer.Option("--limit", help="Max number of connections")] = 6,
    transport: Annotated[
        Optional[str], typer.Option("--transport", metavar="TYPE,TYPE", help="Transport type filter")
    ] = None,
    output: Annotated[Optional[OutputFormat], typer.Option("--output", "-o", help=_OUTPUT_HELP)] = None,
) -> None:
    """Find connections with transfers between two stations.

    Examples:
      mvginfo connections --from Marienplatz --to Ostbahnhof --output json
    """
    fmt = _resolve_fmt(output)
    _validate(origin, "--from", fmt)
    _validate(destination, "--to", fmt)
    tt = _parse_transport(transport, fmt)

    try:
        origin_station = _resolve(origin, fmt, label="Origin station")
        dest_station = _resolve(destination, fmt, label="Destination station")
        conns = get_connections(origin_station.id, dest_station.id, limit=limit, transport_types=tt)
    except NetworkError as exc:
        _err(str(exc), "NETWORK_ERROR", fmt, suggestion=_NETWORK_SUGGESTION)
    except ClientError as exc:
        _err(str(exc), "API_ERROR", fmt)

    truncated = len(conns) > limit
    conns = conns[:limit]

    render_connections(origin, destination, conns, fmt, truncated)


# ── disruptions ───────────────────────────────────────────────────────────────


@app.command("disruptions")
def disruptions_cmd(
    transport: Annotated[
        Optional[str], typer.Option("--transport", metavar="TYPE,TYPE", help="Transport type filter")
    ] = None,
    lines: Annotated[Optional[str], typer.Option("--lines", metavar="LINE,LINE", help="Line filter")] = None,
    output: Annotated[Optional[OutputFormat], typer.Option("--output", "-o", help=_OUTPUT_HELP)] = None,
) -> None:
    """Show current MVG service alerts and disruptions.

    Examples:
      mvginfo disruptions --transport UBAHN
    """
    fmt = _resolve_fmt(output)
    tt = _parse_transport(transport, fmt)
    line_filter = parse_line_filter(lines) if lines else None

    try:
        disruptions = get_disruptions(transport_types=tt, line_filter=line_filter)
    except NetworkError as exc:
        _err(str(exc), "NETWORK_ERROR", fmt, suggestion=_NETWORK_SUGGESTION)
    except ClientError as exc:
        _err(str(exc), "API_ERROR", fmt)

    disruptions.sort(key=lambda d: 0 if d.type == "INCIDENT" else 1)
    render_disruptions(disruptions, fmt)


# ── commands ──────────────────────────────────────────────────────────────────

_COMMANDS = [
    CommandInfo(
        name="stations",
        description="Search MVG stations by name, global ID, or GPS coordinates.",
        options=["QUERY (positional)", "--lat/--lng", "--with-lines", "--limit", "--output {text,json}"],
    ),
    CommandInfo(
        name="departures",
        description="Real-time departure board for a station.",
        options=["STATION (positional)", "--limit", "--offset", "--transport", "--lines", "--output {text,json}"],
    ),
    CommandInfo(
        name="connections",
        description="Find connections with transfers between two stations.",
        options=["--from", "--to", "--limit", "--transport", "--output {text,json}"],
    ),
    CommandInfo(
        name="disruptions",
        description="Show current MVG service alerts and disruptions.",
        options=["--transport", "--lines", "--output {text,json}"],
    ),
    CommandInfo(
        name="commands",
        description="List available commands (machine-readable discovery).",
        options=["--output {text,json}"],
    ),
]


@app.command("commands")
def commands_cmd(
    output: Annotated[Optional[OutputFormat], typer.Option("--output", "-o", help=_OUTPUT_HELP)] = None,
) -> None:
    """List available commands (machine-readable discovery).

    Examples:
      mvginfo commands --output json
    """
    render_commands(_COMMANDS, _resolve_fmt(output))


def main() -> None:
    app(prog_name="mvginfo")
