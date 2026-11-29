"""Thin HA reading layer; parsing and rendering live in independent modules."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import DEFAULT_ENTITIES
from .data import parse_dashboard
from .energy import build_energy_month, month_start
from .models import DashboardData, EnergyMonth, Meta
from .runtime import KindleDashRuntime

_LOGGER = logging.getLogger(__name__)


async def async_energy_month(hass: HomeAssistant) -> EnergyMonth | None:
    """Month-to-date grid cost and per-device cost from the Energy dashboard setup.

    The grid statistics and device sensors are taken from the user's Energy
    preferences, so nothing needs to be configured here. Returns None when the
    Energy dashboard has no grid source with a cost statistic.
    """
    from homeassistant.components.energy.data import async_get_manager
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period

    prefs = (await async_get_manager(hass)).data or {}
    grid = next(
        (
            source
            for source in prefs.get("energy_sources", [])
            if source.get("type") == "grid"
            and source.get("stat_energy_from")
            and source.get("stat_cost")
        ),
        None,
    )
    if grid is None:
        return None
    # A device nested in another tracked device would be counted twice.
    devices = [
        (device.get("name") or device["stat_consumption"], device["stat_consumption"])
        for device in prefs.get("device_consumption", [])
        if device.get("stat_consumption") and not device.get("included_in_stat")
    ]
    now = dt_util.now()
    ids = {grid["stat_energy_from"], grid["stat_cost"], *(stat for _, stat in devices)}
    try:
        stats = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            dt_util.as_utc(month_start(now)),
            None,
            ids,
            "hour",
            None,
            {"change"},
        )
    except (HomeAssistantError, TimeoutError):
        _LOGGER.warning("Energy statistics unavailable")
        return None
    return build_energy_month(
        stats,
        grid_kwh_id=grid["stat_energy_from"],
        grid_cost_id=grid["stat_cost"],
        devices=devices,
        now=now,
    )


async def async_dashboard_data(
    hass: HomeAssistant,
    runtime: KindleDashRuntime,
    battery: int | None = None,
) -> DashboardData:
    """Fetch supported forecasts through the response action, never legacy attrs."""
    options = runtime.options
    weather = options["weather_entity"]

    async def forecast(kind: str) -> dict[str, Any]:
        if options.get("layout") == "energy" or not weather or not hass.services.has_service("weather", "get_forecasts"):
            return {}
        try:
            async with asyncio.timeout(10):
                response = await hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    {"entity_id": weather, "type": kind},
                    blocking=True,
                    return_response=True,
                )
                return response or {}
        except (HomeAssistantError, TimeoutError):
            _LOGGER.warning("Weather %s forecast unavailable", kind)
            return {}

    hourly, daily = await asyncio.gather(forecast("hourly"), forecast("daily"))
    energy = None
    if options.get("layout") == "energy":
        try:
            energy = await async_energy_month(hass)
        except Exception:  # Never let the optional energy page break the image.
            _LOGGER.exception("Unable to read energy statistics")
    states = {
        entity_id: {"state": state.state, "attributes": dict(state.attributes)}
        for key, entity_id in options.items()
        if key in DEFAULT_ENTITIES and entity_id and (state := hass.states.get(entity_id))
    }
    data = parse_dashboard(
        states,
        hourly,
        daily,
        options=options,
        meta=Meta(
            battery=battery if battery is not None else runtime.battery,
            last_seen=runtime.last_seen,
            time_zone=hass.config.time_zone,
        ),
    )
    return replace(data, energy=energy)
