"""Pure month-to-date energy cost maths; statistics rows in, immutable model out."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from typing import Any

from .models import DeviceCost, EnergyMonth


def month_start(now: datetime) -> datetime:
    """Local civil midnight on the first of the month."""
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _hourly(rows: Sequence[Mapping[str, Any]] | None) -> dict[float, float]:
    """Map hour start (epoch seconds) to its non-negative change; skip bad rows."""
    result: dict[float, float] = {}
    for row in rows or ():
        start, change = row.get("start"), row.get("change")
        if isinstance(start, int | float) and isinstance(change, int | float):
            result[float(start)] = max(0.0, float(change))
    return result


def build_energy_month(
    stats: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    grid_kwh_id: str,
    grid_cost_id: str,
    devices: Sequence[tuple[str, str]],
    now: datetime,
) -> EnergyMonth:
    """Combine hourly statistics ("start" epoch seconds, "change") into the month view.

    A device hour costs its kWh times that hour's effective grid price (cost/kWh).
    Hours the utility has not reported yet fall back to the month's average price.
    """
    start = month_start(now)
    kwh, cost = _hourly(stats.get(grid_kwh_id)), _hourly(stats.get(grid_cost_id))
    total_cost, total_kwh = sum(cost.values()), sum(kwh.values())
    average = total_cost / total_kwh if total_kwh > 0 else 0.0
    daily: dict[date, float] = {}
    for at, value in cost.items():
        day = datetime.fromtimestamp(at, now.tzinfo).date()
        daily[day] = daily.get(day, 0.0) + value
    price = {at: cost[at] / kwh[at] for at in cost if kwh.get(at, 0) > 0}
    rows = []
    for name, stat_id in devices:
        used = _hourly(stats.get(stat_id))
        if not used:
            continue
        rows.append(
            DeviceCost(
                name, sum(used.values()), sum(v * price.get(at, average) for at, v in used.items())
            )
        )
    rows.sort(key=lambda item: item.cost, reverse=True)
    # Only compare consumption over the span the grid meter has reported.
    covered = 0.0
    if kwh:
        last = max(kwh)
        for name, stat_id in devices:
            covered += sum(v for at, v in _hourly(stats.get(stat_id)).items() if at <= last)
    rest = max(0.0, total_kwh - covered)
    untracked = DeviceCost("Untracked", rest, rest * average) if total_kwh > 0 else None
    through = max(daily) if daily else None
    days = []
    if through:
        day = start.date()
        while day <= through:
            days.append((day, daily.get(day, 0.0)))
            day += timedelta(days=1)
    return EnergyMonth(
        month_start=start.date(),
        total_cost=total_cost,
        total_kwh=total_kwh,
        daily=tuple(days),
        devices=tuple(rows),
        untracked=untracked,
        data_through=through,
    )
