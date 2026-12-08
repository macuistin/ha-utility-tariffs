# Use it with the Energy dashboard

The Energy dashboard needs a running total for the cost of your grid energy. This integration
writes one for you, with the standing charge in it. It is a long-term statistic, not a sensor, so
you find it by name in the picker.

## What to pick

Open **Settings, Dashboards, Energy**, then edit **Electricity grid** (or add a grid connection).

| Field | Pick |
| --- | --- |
| **Grid consumption** | Your own import meter, a `kWh` sensor that only goes up. The same one you gave this integration |
| **Return to grid** | Your own export meter, if you have one |
| **Use an entity tracking the total costs** | `<plan> import cost` |
| **Use an entity tracking the total compensation** | `<plan> export compensation` |

In the cost and compensation boxes, type `import cost` or `export compensation` and pick the name
that starts with your plan. The ids look like `utility_tariffs:<plan>_import_cost`. They are
statistics, so searching for a `sensor.` id finds nothing.

With the cost set, the dashboard shows what you spent in the currency of your plan. Nothing else
is needed for the standing charge. It is already in the import cost.

## Needs

- An import meter in the integration's options. Without one nothing is written. The
  [setup guide](setup-guide.md) shows where.
- A little time. The statistics are written a few minutes after each hour, and the whole history
  is written again at every start.

## Common mistakes

- **Choosing a cost rate sensor.** The dashboard says the unit must be a currency, not
  `EUR/h`. A rate is how fast you spend, not how much you have spent. Use `import cost` instead.
- **Choosing Bill so far or Import this bill period.** These are the bill of one period. They
  reset at every bill, so the dashboard cannot add them up. Use the statistics.
- **Choosing the import price sensor in the cost box.** A price is per kWh. It belongs in the
  other choice, **Use an entity with the current price**, instead of the total cost.
- **Looking for the statistic by entity id.** Search by its name, for example `import cost`.
- **A price entity that does not show.** The dashboard lists only prices in your Home Assistant
  currency (**Settings, System, General**).
- **Expecting demand charges.** These are not a price per kWh, so they are not in the hourly
  figure of the cost statistics. **Bill so far** includes them. A tier table is in them: on a
  plan whose price steps with the kWh used in a bill, each kWh of the import cost is priced at
  the step it fell in, counted from the first day of the bill. Without a tier table every kWh is
  priced at the price of its band.
- **Pointing at the wrong meter.** Grid consumption must be the same meter the integration reads.
  A different one gives a cost that does not match the kWh.

## If the cost looks wrong

- Check that the plan in the name is the one you follow. After a plan change the whole history is
  priced again under the new plan.
- Run `utility_tariffs.backfill` after you add or change a meter.
- An hour with energy but no price held costs only the standing charge until the price arrives. The next refresh starts again from the first day, up to a week back, whose prices were missing, so the day is priced once they are there. The energy still without a price is logged as a warning and shown in the diagnostics as `energy_without_price_kwh`.

See [Features](features.md#energy-dashboard) for how the statistics are written.
