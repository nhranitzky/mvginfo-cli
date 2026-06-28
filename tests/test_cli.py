from __future__ import annotations

import json
from unittest.mock import patch

from typer.testing import CliRunner

from mvginfo.cli import app
from mvginfo.core import ClientError
from mvginfo.models import Connection, ConnectionLeg, Departure, Disruption, Line, Station

runner = CliRunner()

_STATION = Station(id="de:09162:1", name="Marienplatz", place="München", latitude=48.137, longitude=11.575)
_STATION2 = Station(id="de:09162:50", name="Sendlinger Tor", place="München", latitude=48.133, longitude=11.566)

_DEPARTURE = Departure(
    line="U3",
    type="UBAHN",
    destination="Moosach",
    planned_time=1_700_000_000_000,
    realtime_time=1_700_000_060_000,
    delay_minutes=1,
    realtime=True,
    cancelled=False,
    platform=1,
)

_LEG = ConnectionLeg(
    line="U3",
    type="UBAHN",
    origin="Marienplatz",
    departure="10:00",
    destination="Sendlinger Tor",
    arrival="10:03",
    direction="Fürstenried West",
)

_CONNECTION = Connection(duration=3, transfers=0, legs=[_LEG])

_DISRUPTION = Disruption(
    type="INCIDENT",
    title="Störung U3",
    lines=["U3"],
    transport_types=["UBAHN"],
    valid_from="27.06.2026 10:00",
)


# ── stations ──────────────────────────────────────────────────────────────────


def test_stations_text():
    with patch("mvginfo.cli.find_station", return_value=_STATION):
        result = runner.invoke(app, ["stations", "Marienplatz"])
    assert result.exit_code == 0
    assert "Marienplatz" in result.output


def test_stations_json():
    with patch("mvginfo.cli.find_station", return_value=_STATION):
        result = runner.invoke(app, ["stations", "Marienplatz", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data[0]["name"] == "Marienplatz"
    assert data[0]["id"] == "de:09162:1"


def test_stations_gps_text():
    with patch("mvginfo.cli.find_nearby", return_value=[_STATION]):
        result = runner.invoke(app, ["stations", "--lat", "48.137", "--lng", "11.575"])
    assert result.exit_code == 0
    assert "Marienplatz" in result.output


def test_stations_gps_json():
    with patch("mvginfo.cli.find_nearby", return_value=[_STATION]):
        result = runner.invoke(app, ["stations", "--lat", "48.137", "--lng", "11.575", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data[0]["name"] == "Marienplatz"


def test_stations_with_lines():
    with (
        patch("mvginfo.cli.find_station", return_value=_STATION),
        patch("mvginfo.cli.get_station_lines", return_value=[Line(label="U3", transport_type="UBAHN")]),
    ):
        result = runner.invoke(app, ["stations", "Marienplatz", "--with-lines"])
    assert result.exit_code == 0


def test_stations_not_found():
    with patch("mvginfo.cli.find_station", return_value=None):
        result = runner.invoke(app, ["stations", "XYZ123"])
    assert result.exit_code == 1


def test_stations_not_found_json():
    with patch("mvginfo.cli.find_station", return_value=None):
        result = runner.invoke(app, ["stations", "XYZ123", "--json"])
    assert result.exit_code == 1
    data = json.loads(result.output)
    assert data["error"] == "NOT_FOUND"


def test_stations_missing_arg():
    result = runner.invoke(app, ["stations"])
    assert result.exit_code == 2


def test_stations_conflicting_args():
    result = runner.invoke(app, ["stations", "Marienplatz", "--lat", "48.137"])
    assert result.exit_code == 2


def test_stations_missing_lng():
    result = runner.invoke(app, ["stations", "--lat", "48.137"])
    assert result.exit_code == 2


# ── departures ────────────────────────────────────────────────────────────────


def test_departures_text():
    with (
        patch("mvginfo.cli.find_station", return_value=_STATION),
        patch("mvginfo.cli.get_departures", return_value=[_DEPARTURE]),
    ):
        result = runner.invoke(app, ["departures", "Marienplatz"])
    assert result.exit_code == 0
    assert "U3" in result.output
    assert "Moosach" in result.output


def test_departures_json():
    with (
        patch("mvginfo.cli.find_station", return_value=_STATION),
        patch("mvginfo.cli.get_departures", return_value=[_DEPARTURE]),
    ):
        result = runner.invoke(app, ["departures", "Marienplatz", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data[0]["line"] == "U3"
    assert data[0]["destination"] == "Moosach"


def test_departures_transport_filter():
    with (
        patch("mvginfo.cli.find_station", return_value=_STATION),
        patch("mvginfo.cli.get_departures", return_value=[_DEPARTURE]) as mock_dep,
    ):
        result = runner.invoke(app, ["departures", "Marienplatz", "--transport", "UBAHN,SBAHN"])
    assert result.exit_code == 0
    mock_dep.assert_called_once()
    _, kwargs = mock_dep.call_args
    assert "UBAHN" in kwargs["transport_types"]
    assert "SBAHN" in kwargs["transport_types"]


def test_departures_invalid_transport():
    result = runner.invoke(app, ["departures", "Marienplatz", "--transport", "FLUGZEUG"])
    assert result.exit_code == 2


def test_departures_lines_filter():
    dep_s1 = Departure(
        line="S1",
        type="SBAHN",
        destination="Ostbahnhof",
        planned_time=1_700_000_000_000,
        realtime_time=1_700_000_000_000,
        delay_minutes=0,
        realtime=False,
        cancelled=False,
    )
    with (
        patch("mvginfo.cli.find_station", return_value=_STATION),
        patch("mvginfo.cli.get_departures", return_value=[_DEPARTURE, dep_s1]),
    ):
        result = runner.invoke(app, ["departures", "Marienplatz", "--lines", "S1", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert len(data) == 1
    assert data[0]["line"] == "S1"


def test_departures_station_not_found():
    with patch("mvginfo.cli.find_station", return_value=None):
        result = runner.invoke(app, ["departures", "XYZ123"])
    assert result.exit_code == 1


def test_departures_api_error():
    with patch("mvginfo.cli.find_station", side_effect=ClientError("Netzwerkfehler")):
        result = runner.invoke(app, ["departures", "Marienplatz"])
    assert result.exit_code == 1


def test_departures_api_error_json():
    with patch("mvginfo.cli.find_station", side_effect=ClientError("Netzwerkfehler")):
        result = runner.invoke(app, ["departures", "Marienplatz", "--json"])
    assert result.exit_code == 1
    data = json.loads(result.output)
    assert data["error"] == "API_ERROR"
    assert "Netzwerkfehler" in data["message"]


# ── connections ───────────────────────────────────────────────────────────────


def test_connections_text():
    with (
        patch("mvginfo.cli.find_station", side_effect=[_STATION, _STATION2]),
        patch("mvginfo.cli.get_connections", return_value=[_CONNECTION]),
    ):
        result = runner.invoke(app, ["connections", "--from", "Marienplatz", "--to", "Sendlinger Tor"])
    assert result.exit_code == 0
    assert "U3" in result.output


def test_connections_json():
    with (
        patch("mvginfo.cli.find_station", side_effect=[_STATION, _STATION2]),
        patch("mvginfo.cli.get_connections", return_value=[_CONNECTION]),
    ):
        result = runner.invoke(app, ["connections", "--from", "Marienplatz", "--to", "Sendlinger Tor", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data[0]["duration"] == 3
    assert data[0]["legs"][0]["line"] == "U3"


def test_connections_origin_not_found():
    with patch("mvginfo.cli.find_station", return_value=None):
        result = runner.invoke(app, ["connections", "--from", "XYZ", "--to", "Sendlinger Tor"])
    assert result.exit_code == 1


def test_connections_destination_not_found():
    with patch("mvginfo.cli.find_station", side_effect=[_STATION, None]):
        result = runner.invoke(app, ["connections", "--from", "Marienplatz", "--to", "XYZ"])
    assert result.exit_code == 1


def test_connections_empty():
    with (
        patch("mvginfo.cli.find_station", side_effect=[_STATION, _STATION2]),
        patch("mvginfo.cli.get_connections", return_value=[]),
    ):
        result = runner.invoke(app, ["connections", "--from", "Marienplatz", "--to", "Sendlinger Tor"])
    assert result.exit_code == 0
    assert "No connections" in result.output


# ── disruptions ───────────────────────────────────────────────────────────────


def test_disruptions_text():
    with patch("mvginfo.cli.get_disruptions", return_value=[_DISRUPTION]):
        result = runner.invoke(app, ["disruptions"])
    assert result.exit_code == 0
    assert "Störung U3" in result.output


def test_disruptions_json():
    with patch("mvginfo.cli.get_disruptions", return_value=[_DISRUPTION]):
        result = runner.invoke(app, ["disruptions", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data[0]["title"] == "Störung U3"
    assert data[0]["type"] == "INCIDENT"


def test_disruptions_empty():
    with patch("mvginfo.cli.get_disruptions", return_value=[]):
        result = runner.invoke(app, ["disruptions"])
    assert result.exit_code == 0
    assert "No current" in result.output


def test_disruptions_transport_filter():
    with patch("mvginfo.cli.get_disruptions", return_value=[_DISRUPTION]) as mock_dis:
        result = runner.invoke(app, ["disruptions", "--transport", "UBAHN"])
    assert result.exit_code == 0
    mock_dis.assert_called_once_with(transport_types=["UBAHN"], line_filter=None)


def test_disruptions_invalid_transport():
    result = runner.invoke(app, ["disruptions", "--transport", "RAKETE"])
    assert result.exit_code == 2
