# Kindle dashboard for Home Assistant

Turn an old, jailbroken Kindle into a low-power e-ink dashboard for Home Assistant.

- **`custom_components/kindle_dash`** — a Home Assistant integration that draws a 1072×1448 grayscale PNG. The default **Energy costs** layout shows this month's electricity cost, a chart of the cost per day and the cost per device, all taken from your Energy dashboard setup. The older **Weather and spot prices** layout (weather, prices for the next 6 hours / 6 days, and when to run the dishwasher) can be chosen in *Configure* and serves it to the Kindle. It also tells the Kindle how long to sleep, and exposes the Kindle's battery and a "stopped checking in" problem sensor.
- **`kindle/`** — a KUAL extension for the Kindle (tested target: Paperwhite 3 / 7th gen). It wakes on an RTC alarm, turns wifi on only to fetch the image, displays it and suspends again.

![Energy preview](docs/preview-energy.png)

![Prices preview](docs/preview.png)

## Requirements

- Home Assistant 2026.11 or newer.
- A jailbroken Kindle with KUAL (and SSH for installing/debugging).
- For the **Energy costs** layout (default): the Energy dashboard set up with a grid source that has a cost statistic.
- For the **Weather and spot prices** layout only: entities for weather, 15-minute electricity prices (`data_today` / `data_tomorrow` lists of `{start, end, buy}`) and a [load-scheduler](https://github.com/machadolucas/ha-load-scheduler) schedule sensor for the dishwasher. All entity ids are configurable.

### Energy layout

Needs the Energy dashboard to be set up with a grid source that has a cost statistic.
The integration reads that setup itself, so there is nothing to configure:

- **Month total and daily cost** come from the grid cost statistic, summed per day.
- **Device cost** is each device's kWh times the grid price of that hour (grid cost ÷ grid kWh).
  For hours the utility has not reported yet it uses the month's average price.
- Devices nested in another device (`included_in_stat`) are left out so nothing is counted twice.
  **Untracked** is the grid use no device accounts for.

## Install the integration (HACS)

1. HACS → ⋮ → *Custom repositories* → add `https://github.com/Jameshooper/kindle-ha-dash` as type *Integration*.
2. Install **Kindle dashboard**, restart Home Assistant.
3. *Settings → Devices & services → Add integration → Kindle dashboard*.
4. Open the integration's *Configure* dialog to pick entities, edit the schedule and copy the image URL path (it contains a secret token).

### Schedule

One period per line, `HH:MM-HH:MM <interval in minutes>`:

```
08:30-00:00 30
00:00-08:30 60
```

The Kindle is told to sleep until the next point on this grid, so changes take effect at its next check-in.

### Entities

| Entity | Meaning |
|---|---|
| Battery | Kindle battery level reported at each check-in |
| Charging | Whether the Kindle is charging |
| Last seen / Next expected | Check-in timestamps |
| Problem | On when the Kindle is overdue by more than the grace period (default 2 h) |

Example automation: notify when `binary_sensor.kindle_dashboard_problem` turns on or the battery sensor drops below 15 %.

## Using the Kindle for something else

The dashboard only owns the screen while its loop is running. Tap **Dashboard: Stop** to get the
stock Kindle back (for example to read recipes), and **Dashboard: Start** to resume.

## Install on the Kindle

See [kindle/README.md](kindle/README.md).

## Development

See [tools/README.md](tools/README.md) for tests and offline previews.

## Credits

Maintained by James Hooper. Forked from [machadolucas/kindle-ha-dash](https://github.com/machadolucas/kindle-ha-dash) by Lucas Machado, who wrote the Kindle client and the original weather and spot-price dashboard. This fork adds the energy costs layout.

## License

MIT. Bundled Noto Sans fonts are under the SIL Open Font License.
