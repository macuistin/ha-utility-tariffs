# The tariff tile

A card for any dashboard. It says what a tariff is costing right now in one line, and a tap opens
the detail behind it. It comes with the integration, so nothing needs installing.

![The tile in four sizes: electricity large, wide and half, and gas large and half](images/tile-sizes.png)

## Add it

Edit a dashboard, choose **Add card** and pick **Utility Tariffs tile**. Or add it by hand:

```yaml
type: custom:utility-tariffs-tile
tariff: electricity
```

| Option | Values | What it does |
| --- | --- | --- |
| `tariff` | `electricity`, `gas`, `water`, or the key of a custom utility | Which tariff the tile shows. Electricity when left out |
| `size` | `auto`, `large`, `wide`, `half`, `small` | `auto` picks large on a wide card and half on a narrow one |
| `tap` | `popup`, `dashboard` | What a tap opens. `popup` when left out |
| `dashboard` | An address such as `/energy/bill` | The page the Dashboard button opens. Left out, it is the tariff's tab on the bundled dashboard, when one is set up |

With `tap: dashboard` and no dashboard to go to, a tap still opens the popup.

## What the tile says

An electricity tile with an import meter leads with the money: "Electricity is costing you 0.42 an
hour", or "is earning you" while more is sold than bought. Under it are the power bought or sold
and its price, the rate and when it ends, and three figures: spent today, where the bill is
heading and the last bill. The picture is the sky of the hour, the home, the grid line and which
way energy is moving. Solar panels show when a home use meter is set, and a battery when its
meters are.

While the battery is giving power, the tile says how much, and what share of the home's use that
is, such as "Battery gives 2.0 kW, all you use". A small tile says "Battery 2.0 kW · 100%".

On a price feed the rate is a label, Low, Mid, High or Below zero, with the time it ends. The
labels use the low and high percentiles set in the options.

A gas, water or custom tile leads with what today has cost and how much was used.

Until a meter has moved once after a restart, the tile shows the price and says it is waiting. With no
meter chosen, a tile shows the price of a unit and asks for a meter. When the prices held
are out of date the tile turns grey and the money figures are paused.

## What a tap opens

With an import meter, the popup shows the same moving picture as the bundled dashboard, with the
power of the grid, the home, solar and the battery on it. The figures are the same as the words
beside them.

![The Now tab: the home's power by source, the prices of today and tomorrow, and the best time to run something](images/tile-now.png)

| Tab | What it shows |
| --- | --- |
| Now | Where the home's power comes from, the prices of today and tomorrow, and the best time to run a dishwasher, a car charge, a washing machine, a tumble dryer and the hot water, with the saving against starting now |
| Today | The cost of each hour, the total, the same weekday over the last four weeks once three are recorded, and what solar and the battery saved |
| This bill | The bill so far against where it is heading and the last bill, line by line |
| Last bill | The last bill, the bills before it and the one to come |

![The This bill tab: the bill so far, where it is heading, and each line of it](images/tile-this-bill.png)

The bar under the picture replays today every five minutes, or hour by hour with no record of
them. **All tariffs** lists every tariff and opens
any of them. **Dashboard** opens the tariff's tab. A line marked **Needs you** appears when the
cheapest plan would have cost less over the range set by **Compare plans over**, which is the longest
your history holds unless you change it.

## Where the figures come from

The tile works nothing out about a tariff. The money figures are the integration's sensors, the
hours of the day are the cost statistics it writes for the Energy dashboard, and the prices and
best times are the same ones the price forecast and the cheapest-hours actions use. So a figure on
the tile matches the same figure on the bill dashboard.
