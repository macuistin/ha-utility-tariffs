# Features

```mermaid
flowchart LR
    M[Your meters<br/>import, export, home, battery] --> A[Half-hourly<br/>energy history]
    T[Followed tariff] --> B[Bill so far]
    A --> B
    A --> S[Savings this<br/>bill period]
    A --> R[Plan ranking]
    S --> O[Sensors, repairs<br/>and bill summary]
    B --> O
    R --> O
```

Every feature below that uses energy needs an import meter set in the
[options](configuration.md). Without one you still get prices, bands and windows.

## Use cases

- Start a load in the cheapest window: trigger on **Cheapest window active**, or call
  `utility_tariffs.find_window` for a load of a given power and length.
- Run a load for a number of hours that need not be next to each other, such as the cheapest three
  hours of the night: call `utility_tariffs.find_cheapest_slots` with `mode: separate`.
- Warn when the price is high or low with a ready-made blueprint (see [Price alert blueprints](#price-alert-blueprints)), or trigger on **Import price rating** becoming `high` or `very_high`.
- Send the bill by email or notification with `utility_tariffs.bill_summary`.
- Check a supplier's bill: call `utility_tariffs.check_bill` with the bill's first and last day and
  its total. It prices the same days from your meters and says how far the bill is off. A bill
  your history does not fully cover is left unmatched.
- Fill history from a supplier's usage download or some bills, for the time before your meter was
  set: call `utility_tariffs.import_usage` with a CSV of `start,end,kwh` rows. Half hours your
  meter booked live are never touched.
- Find out whether another plan would have cost less with **Cheapest plan saving**.

## Bill so far

![The bill dashboard: the bill so far, the price right now and a tile for each page](images/bill-dashboard.png)

The picture is the [bill dashboard](examples/README.md) that comes with the integration, with
sample meter readings.

In the integration's options, choose the sensors that count the energy you import and export, such
as your smart meter's totals (kWh, Wh or MWh, only ever rising). Every minute the rise since the
last reading is booked into a half-hourly history, which is saved and priced under the tariff for
the current bill period. You get the bill so far, the energy imported this period and how much of
the period the history covers. A meter that updates only every half hour or day books each step in
the minute it appears, so the bill by rate band can differ slightly from your supplier's. When the
tariff's prices change or are corrected inside the bill period, each day is priced under the
prices in force on it.

### The last bill

**Last bill** is what the bill period before this one cost, priced from the half-hourly history under the plan you followed then, where the change of plan is remembered (see below), and otherwise under the plan you follow now. Its `plan` attribute names it. Use it to see whether this bill is running higher or lower, with one plan or many. It has `period_start`, `period_end`, `days_priced`, `days_in_period`, `coverage`, `import_kwh`, `lines` (each with `line`, `paid` and `included`) and `days` (each recorded day with its `date`, `total` and `lines`) as attributes. Its `bills` attribute lists up to twelve earlier bills, the oldest first, each with `period_start`, `period_end`, `days_priced`, `days_in_period`, `days_recorded`, `coverage`, `total`, `import_kwh` and `plan`. Each also says whether it is `whole` (95% of its half hours are held), its `per_day` cost when it is, and `new_plan` when its plan differs from the bill before. `bills_per_day` gives the `cost` a day over the whole bills and the `days` they cover. Each is priced at the prices of the plan followed then as they stand today, so two bills differ by what was used and by a change of plan, not by a price the same plan changed since. It is unknown until the history holds a day of that period. When the history starts partway through it, only the days held are priced and `coverage` and `days_priced` say so. It needs an import meter, not a house consumption meter.

**Cost rate** is what the home is costing right now, in the plan's currency per hour: the power your import meter shows, averaged over the last five minutes, at the import price in force, less the export power at the export price. A negative figure means you are earning. It needs no power sensor, because the power comes from the energy meters you already chose. The standing charge is not in it. Attributes: `import_power_kw`, `export_power_kw` and `import_price`. A meter that updates only every few minutes shows a steadier figure than a fast one, and the sensor is unknown until two readings are held.

**Solar savings this bill period** and **Battery savings this bill period** split the saving by source. They appear when both a battery discharge meter and a battery charge meter are set, and they add up to **Savings this bill period**. The battery's part is what the bill would have been without it: each half hour is priced again with the energy it gave back added to the grid exchange and the energy it took in taken off, then its wear is taken off and the change in the energy it holds is added. Energy that charged it from the grid at a low price and was used at a higher one therefore counts as saved only by the difference, and a battery that costs more than it returns shows as negative. Solar is the rest.

**Cost** and **Saving** over a window are priced for the last 30 days, the last 365 days and today, from the recorded half-hourly history. **Cost, last 30 days** is on by default and needs an import meter. **Saving, last 30 days** also needs a whole-home energy sensor. The other windows are off until you enable them on the entity page. A window crosses bill dates without trouble: the library prices it one bill period at a time and shares each standing charge by the days priced. A window longer than the history says so. `days_in_window` is its length, `days_covered` is how many days hold readings and `coverage` is the share of its time that was observed, so a new install does not claim a year. A saving window also has `bill_without_system` and `share`, the saving as a percentage of that bill. "Today" is the current local day so far.

**Export credit this bill period** is what the energy you exported earned, in the plan's currency, each half hour priced at the export price in force. It is the same figure as the export compensation statistic, summed over the bill period, and it updates a few minutes after each hour. It needs an export meter in the options. A plan that pays nothing for export shows 0.

## Cheap electricity used

With an import meter set, three sensors give the share of the electricity you imported that was
used at cheap times: today, this bill period (both on) and the last 30 days (off until enabled).
Each is a percentage, with `cheap_kwh` and `imported_kwh` as attributes. Today's figure works as a
rating for the day.

- By default a half hour is cheap when it falls in the tariff's cheapest import band. The band
  comes from the tariff and the price of a band from the engine. In the options, **Which half
  hours count as cheap** can instead count every band priced at or below today's average price,
  which suits a tariff with three or more bands.
- A tariff with a single price all day has nothing cheap to use, so the share is 0 and cannot
  improve. The sensor is not unavailable.
- A tariff that follows a price feed has no bands, and the prices of past days are not held, so
  the sensors are unavailable for it.
- They read the half-hourly history, so a new plan shows them from the filled history.

A fourth sensor, **Cheap electricity rating today**, labels today's share: `very_good` from 75%,
`good` from 50%, `average` from 25%, otherwise `poor`. Use it in automations and cards. A flat
tariff always rates `poor`. It is unknown until something has been imported today, so an empty day
is not rated `poor`.

## Savings

Add a sensor for the energy the whole home uses and you also get "Savings this bill period": what
the home would have paid buying all of its energy from the grid, less what it paid, with export
credit counted. The standing charge cancels, because both bills carry it. For a battery, add its
size and its charge sensor, and the value of the energy it holds more or less than when the bill
period began is added or taken off. A sensor for the energy taken out of the battery, and a wear
cost per kWh, take wear off. Without a record of what was bought for the battery, stored energy is
valued at the cheapest rate band.

A home uses at least what it imports. When the whole home sensor has counted clearly less than the
import sensor over the last whole days (three days with both, and a tenth less or more), a repair
says the sensor is probably not the whole home and the savings are wrong. It is not raised when a
battery charge sensor is set, because charging from the grid is imported but is not use by the home.

A second sensor, "Savings share this bill period", gives the saving as a percentage of what the
bill would have been without it. It has `days_covered`, `days_in_period` and `coverage` attributes,
so a new plan with a short history does not look like a full period. It is unknown when the bill
without the saving is zero.

### The bill line by line, and day by day

The bill and savings sensors hold the detail as attributes, so a card needs no template engine
beyond reading them. **Bill so far** has `bands`, the energy imported and what it cost in each band (`band`, `kwh` and `cost`; `cost` is empty for a tier table, which has no band lines). **Bill so far** has `lines`, a list of `line`, `paid` and `included`. It also has `rows`, the same bill as a table that adds up beside the last bill: each line that is not part of another with `paid`, `projected`, `last` (the line on the last bill) and `change` (projected less last), a line only the last bill had, then a row with `total` true. `last` is empty without a last bill, and `change` is empty until every line has a projection.
**Savings this bill period** has `lines` (each with `paid`, `would_have_paid` and `saved`),
`rows` (the same lines as a table that adds up: the lines that are not part of another, a row for
the energy held in the battery and one for its wear when there is any, then a row with `total`
true whose `saved` is the sensor's value) and
`daily` (each recent day, up to 62, with `date`, `paid`, `would_have_paid` and `saved`).
The words the integration writes into an attribute (the total row, the battery rows, the plan's
rank) are in the language Home Assistant is set to, where the integration has that language, and
in English otherwise. The `summary` sentence of **Plan rank** follows it too. The lines of a bill keep
the names the supplier's tariff gives them.

The bundled bill dashboard shows its own words in that language as well: headings, tiles, the
text in the pictures and the messages. The translations are in `dashboard_text/`, one file a
language, each English phrase beside its translation, and a phrase a language lacks stays
English. Dates, the lines of a bill, plan names and the note about meters to choose stay as they
are. The translations were not written by native speakers, so a correction is welcome.

- A line with `included: true` is a tax already in the prices. It is part of the other lines, so
  leave it out when you add them up.
- Each day is priced on its own, so a standing charge is shared by the days priced. A day's
  `saved` is the bill difference, without the battery's stored energy or wear.
- A day with no recorded house load is left out.
- These attributes are not kept in the history.

**Bill so far** also has `projected_bill` and `days_left`. The projection is the bill so far plus the
days left, each at the average cost of the last seven whole days before today. Each of those days
is priced on its own, so a standing charge is shared by the days priced. It is a pace, not a
forecast: it knows nothing of the weather, a holiday or a price change still to come. It is
unknown until one whole day before today is recorded, and it equals the bill once the period ends.

Each of its `lines` has a `projected` figure worked out the same way, so the lines add up to
`projected_bill`. `days` lists each recorded day of the period with its `date`, its `total` and its
`lines`, priced on its own with a period charge shared by the day. The bill dashboard draws its
**Line by line** and **Day by day** panels from them.

## Changing plan or supplier

Choose a different plan with **Reconfigure** on the integration's page. The entities keep their ids
and the meter history stays. The last step asks for the first day on the new plan, today unless you
change it. A date to come is taken as today.

Days before that day keep the plan they were billed at, as it stood on its last day. The bill period
holding the change is priced in two parts and **Bill so far** lists them in `plans`. `switch_saving`
is what the days since the change would have cost more on the plan before: negative when the new
plan costs more. The projection takes its pace only from the days on the new plan. The saving from
solar and a battery, the cost per unit used and the cheaper plans still price a period under one
plan, the one followed now.

## Cheaper plans

<p align="center">
  <img src="images/cheapest-plans.png" alt="The cheapest plans card: your plan ranked against the others" width="420">
</p>

When an import meter is set, the integration prices your last whole bill under every other plan of
your country and area in the store, every night shortly after midnight, and ranks them. **Plan
rank** is where your plan stands (1 is the cheapest), with the cheapest few plans and their bills
in its attributes. **Cheapest plan saving** is what the cheapest plan would have saved, and is 0
when yours is cheapest. When the saving is at least 5% of your bill, a repair notice names the
plan.
Both sensors and the notice say how much history the comparison rests on: the bill's first and
last day (`period_start`, `period_end`) and how many of its days have recorded use
(`days_recorded`). A bill with few recorded days is a weak basis for switching.

When a discount ends inside the next twelve months, on your plan or on another, the plans are
ranked over those twelve months instead. Each plan is priced with its discount while it lasts and
at the standard rate after it, and the two bills are weighted by the days each lasts. A plan you
would sign up for starts its discount today. Yours keeps the **Signed up on** day. The summary then
also says which plan is cheapest once the discounts end, and the attribute `priced_over` appears.
With no discount that ends, nothing changes.

This re-prices what you used. It is not a forecast, it never switches your plan, and it does not
know exit fees, contract terms or whether a plan is open to you. A plan that lists no export price
is priced with your plan's export rate. Plans that hold only other areas, or cannot be read, are
left out and counted. To follow a plan, use Reconfigure.

**Plan rank** also has `plan_lines`: the last whole bill line by line on each plan the ranking
lists, by plan name, with the followed plan under `Your plan`. The bill dashboard's **What if you
switched** table reads it.

## Ways to pay less

**Possible saving a month** reads the last four weeks of half-hourly history and adds up what the
ways to pay less it finds are worth, for a month of 30 days. It needs an import meter and a week
of recorded days, and is unknown before that. Its `ways` attribute lists each one, the biggest
first, with its `kind`, its `amount` and the figures behind it:

| Kind | What it found | Figures |
| --- | --- | --- |
| `battery_empty` | Energy bought at a dear rate after the battery last gave any that day. The amount is that energy priced at the dear rate less the lowest rate. Needs the battery discharge meter | `days`, `of_days`, `kwh`, `stops_at` (when it usually last gave energy, in minutes after midnight), `short_kwh` (bought after that on such a day) and, when the battery's charge is recorded, `filled_days` (the days among them it had been full) |
| `always_on` | What 50 W less of the load that never stops is worth, at the average price over the day. Needs the house meter | `watts`, `per_watts` |
| `move_load` | What a tenth of the energy bought at dear rates would save at the lowest rate. Energy counted under `battery_empty` is left out | `dear_kwh`, `moved_kwh` |

A rate is dear when it costs more than the middle of the tariff's rates. Every half hour is priced
at today's rates. These are sums over what the meters recorded, not a forecast, and a tariff with
one price all day or on a price feed has none.

## How the home uses energy

**Cost per unit used this bill period** is the bill so far divided by the energy the home used,
so it shows what solar, the battery and cheap-rate use bring the price of a kWh down to. It needs
the house meter. Its attributes describe the last four weeks, once a week is recorded:

- `sources`: the share of the home's use that came from the grid at cheaper rates, the grid at
  dear rates, the battery and solar. Solar is the use that neither the grid nor the battery gave
  in each half hour, held to what the day's meters leave over (use, export and battery charge,
  less import and battery discharge). Meters that count in steps would otherwise show solar on a
  day with none.
- `daily_kwh` and `daily_use`: the average use a day, and each of the last 14 days.
- `always_on_w` and `always_on_cost`: the power the home stays above nine tenths of the time,
  and what it costs a month if all of it comes from the grid.
- `week` and `dearest_hour`: what the imported energy cost in each hour of each weekday, Monday
  first, and the hour that cost the most.
- `spend`: what that grid adds up to (`total`), and its worst hour of the week (`day`, Monday
  as 0, `hour` and what it cost, `top`). It sums the spend at the dear rate when there was any
  (`by_rate` true) and all of the grid spend otherwise.

## Energy dashboard

The import price and export price sensors can be used as the "entity with the current price" for
a grid connection in the Energy dashboard, and as the entity for export compensation.

- Both report the price per kWh in the tariff's currency, such as `EUR/kWh`, and move at every
  half hour.
- The export price is `0` when the tariff pays nothing for export, so it is always a number.
- The dashboard lists only price entities in your Home Assistant currency (Settings, System,
  General). A tariff in another currency does not appear in the picker.

### Cost and compensation statistics

With an import meter set, the integration also writes what your energy cost as long-term
statistics. A price sensor cannot carry a standing charge, so these give the Energy dashboard the
cost that includes it.

| Statistic | Meaning |
| --- | --- |
| `utility_tariffs:<plan>_import_cost` | The running cost of the energy you imported, each half hour at the price then in force, plus the standing charge spread over every recorded day |
| `utility_tariffs:<plan>_export_compensation` | The running credit for the energy you exported, at the export price in force |

![The Energy dashboard with the import cost and export credit statistics](images/energy-dashboard-costs.png)

In the Energy dashboard, edit the grid connection and choose these under "Use an entity tracking
the total costs" and "Use an entity tracking the total compensation". They are named after the
plan, so look for "import cost" and "export compensation" in the picker. The
[Energy dashboard guide](energy-dashboard.md) has the full steps and the common mistakes.

- Each hour is written a few minutes after it ends. The last two days are written again each hour.
- The whole history is written again at every start, after a history fill and after the
  `utility_tariffs.backfill` action. So when you follow a different plan, the history is priced
  under the new plan.
- A demand or capacity charge is not a price per kWh, so it is not in an hour's figure. The
  **Bill so far** sensor still includes it. On a tier table, each kWh of the import cost is priced
  at the step it fell in, counted from the first day of the bill period, so a bill that crosses
  the limit shows the step on the hour it crossed. The count starts again on each bill's first
  day, follows a change of plan or price, and is redone for the history when it is written again.
  The **Import price** sensor follows the same step once an import meter is set.
- An hour with energy but no price held costs only the standing charge until the price arrives. The next refresh starts again from the first day, up to a week back, whose prices were missing, so the day is priced once they are there. The energy still without a price is logged as a warning and shown in the diagnostics as `energy_without_price_kwh`.

## History from your meters

When a plan starts, and each time Home Assistant starts, the history is filled from your meters'
hourly long-term statistics, so a new plan does not begin with an empty bill. Each hour is spread
evenly over its two half hours. The result is exact only for a price that does not change within
the hour. What a meter counted live is never changed. A meter set in the options after a day was
counted live has nothing for that day, so its half hours are filled beside the others. An hour the
statistics have no figure for, or a rise no supply could deliver, is left empty and not counted as zero.

The `utility_tariffs.backfill` action runs the fill again. Use it after you add or change a meter.
Give `start` to fill from a later day than the one in the options. It replaces what an earlier fill
wrote and answers with `half_hours_filled`, `first_day` and `last_day`.

## Bill summary

The `utility_tariffs.bill_summary` action returns the bill so far as a self-contained HTML page in
`html`, with `total`, `currency`, `period_start` and the days priced beside it. The page lists the
energy imported in each band and every line of the bill (energy, saving, standing charge, levy,
VAT and export credit), so the lines add up to the total. It follows your light or dark setting and
fits a phone. It needs an import meter. Use the response in an email or a notification, or save it
to a file:

```yaml
action: utility_tariffs.bill_summary
data:
  config_entry_id: <your entry>
  service: electricity  # or gas or water, electricity when left out
response_variable: bill
```

## Price alert blueprints

Two automation blueprints run your own actions when the **Import price rating** reaches a level you
choose. Import one with **Settings > Automations & scenes > Blueprints > Import blueprint** and
paste its address:

- Low price alert: `https://github.com/macuistin/ha-utility-tariffs/blob/main/blueprints/automation/utility_tariffs/low_price.yaml`
  (acts on `very_low` and `low` by default)
- High price alert: `https://github.com/macuistin/ha-utility-tariffs/blob/main/blueprints/automation/utility_tariffs/high_price.yaml`
  (acts on `very_high` by default)

Pick the rating sensor and the import price sensor of your tariff, the ratings to act on and the
actions. The actions can use `{{ message }}`, `{{ rating }}` and `{{ price }}`, for example in a
notification. The alert runs when the rating changes to one of the levels, not while it stays there.
