"""Energy month maths and the energy layout; pure, no Home Assistant needed."""

from datetime import datetime
from io import BytesIO
from zoneinfo import ZoneInfo

from PIL import Image

from custom_components.kindle_dash.energy import build_energy_month
from custom_components.kindle_dash.models import DashboardData
from tools.preview import _render

ZONE = ZoneInfo("Europe/Helsinki")
NOW = datetime(2026, 11, 29, 10, 0, tzinfo=ZONE)
DAY0 = datetime(2026, 11, 1, tzinfo=ZONE).timestamp()


def rows(values: list[float], start: float = DAY0) -> list[dict]:
    return [{"start": start + i * 3600, "change": v} for i, v in enumerate(values)]


def test_cost_per_device_uses_hourly_price_and_average_fallback() -> None:
    stats = {
        "kwh": rows([1, 1]),
        "cost": rows([0.1, 0.3]),  # 10 c/kWh then 30 c/kWh
        "fridge": rows([0.5, 0.5, 1.0]),  # third hour has no grid data: avg 20 c/kWh
        "pc": rows([0, 1]),
    }
    month = build_energy_month(
        stats,
        grid_kwh_id="kwh",
        grid_cost_id="cost",
        devices=[("Fridge", "fridge"), ("PC", "pc"), ("Missing", "nothing")],
        now=NOW,
    )
    assert round(month.total_cost, 4) == 0.4 and month.total_kwh == 2
    by_name = {d.name: d for d in month.devices}
    assert round(by_name["Fridge"].cost, 4) == round(0.05 + 0.15 + 0.2, 4)
    assert round(by_name["PC"].cost, 4) == 0.3
    assert "Missing" not in by_name
    assert [d.name for d in month.devices] == ["Fridge", "PC"]
    # Devices used 2 kWh of the 2 kWh the grid reported (third hour is outside it).
    assert month.untracked is not None and month.untracked.kwh == 0
    assert month.daily == ((datetime(2026, 11, 1).date(), 0.4),)
    assert month.data_through == datetime(2026, 11, 1).date()


def test_empty_statistics_do_not_fail() -> None:
    month = build_energy_month(
        {}, grid_kwh_id="a", grid_cost_id="b", devices=[("x", "x")], now=NOW
    )
    assert month.total_cost == 0 and month.devices == () and month.daily == ()
    assert month.untracked is None


def test_energy_layout_renders_16_level_png() -> None:
    hours = 27 * 24
    stats = {
        "kwh": rows([0.8] * hours),
        "cost": rows([0.12 + 0.05 * (i % 24 > 16) for i in range(hours)]),
        **{f"d{n}": rows([0.05 * (n + 1)] * hours) for n in range(14)},
    }
    month = build_energy_month(
        stats,
        grid_kwh_id="kwh",
        grid_cost_id="cost",
        devices=[(f"Device {n}", f"d{n}") for n in range(14)],
        now=NOW,
    )
    data = DashboardData(energy=month)
    png = _render.render_dashboard(data, now=NOW, layout="energy")
    image = Image.open(BytesIO(png))
    assert image.size == (1072, 1448) and image.mode == "L"
    assert set(image.tobytes()) <= set(range(0, 256, 17))
    assert png == _render.render_dashboard(data, now=NOW, layout="energy")
    # Missing energy data still produces a valid image.
    assert Image.open(
        BytesIO(_render.render_dashboard(DashboardData(), now=NOW, layout="energy"))
    ).size == (1072, 1448)
    # Largest devices first, then a single "other" row.
    names = [d.name for d in _render.device_rows(month)]  # grid use < device use: no untracked row
    assert names[0] == "Device 13" and names[-1] == "5 other devices"
