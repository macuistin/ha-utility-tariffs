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

- Charge the car, heat the water or run an appliance in the cheapest hours with a ready-made
  blueprint (see [Cheapest hours blueprints](#cheapest-hours-blueprints)).
- Start a load in the cheapest window: trigger on **Cheapest window active**, or call
  `utility_tariffs.find_window` for a load of a given power and length.
- Run a load for a number of hours that need not be next to each other, such as the cheapest three
  hours of the night: call `utility_tariffs.find_cheapest_slots` with `mode: separate`.
- Warn when the price is high or low with a ready-made blueprint (see [Price alert blueprints](#price-alert-blueprints)), or trigger on **Import price rating** becoming `high` or `very_high`.
- Warn before a new peak raises the bill, on a plan that charges for your highest power: trigger on **Peak demand warning** (see [Peak demand](#peak-demand)).
- Send the bill by email or notification with `utility_tariffs.bill_summary`.
- Check a supplier's bill: call `utility_tariffs.check_bill` with the bill's first and last day and
  its total. It prices the same days from your meters and says how far the bill is off. A bill
  your history does not fully cover is left unmatched.
- Tell it when a bill really ended: call `utility_tariffs.set_bill_end` with the bill's last day, or
  use [the dashboard](configuration.md#bills-that-end-early-or-late).
- Fill history from a supplier's usage download or some bills, for the time before your meter was
  set: call `utility_tariffs.import_usage` with a CSV of `start,end,kwh` rows. Half hours your
  meter booked live are never touched.
- Tell it about free, cheaper or dearer hours your supplier announced: call
  `utility_tariffs.set_price_window` (see [Free hours and other offers](#free-hours-and-other-offers)).
- Find out whether another plan would have cost less with **Cheapest plan saving**.

## Free hours and other offers

Some suppliers announce hours at another price than the plan says: free energy on a sunny afternoon,
half price on a Sunday, or a dearer hour when the grid is short. The store holds plans, not
announcements, so you or an automation state them with the action `utility_tariffs.set_price_window`:

```yaml
action: utility_tariffs.set_price_window
data:
  config_entry_id: YOUR_ENTRY_ID
  start: "2027-06-12 13:00:00"
  end: "2027-06-12 16:00:00"
  name: Happy hours
```

You can also fill it in by hand under **Developer tools**, **Actions**. The hours are free unless you
give one of these:

- `percent_off`: how much comes off the price of a kWh, such as `50` for half price.
- `price`: what a kWh costs in those hours, everything included. A price above the plan's makes them
  dearer.

Set `covers` to `energy` when only your supplier's energy charge is free and you still pay the
network charges and taxes. Read the offer to know which it is. For a plan stored or typed with one
price for everything, the two are the same, because the parts are not known.

**What follows the offer:** the price and band sensors, the price chart, the cheapest hours and the
cheapest-hours blueprints, the best times, the bill, the cost of each hour and of each device. The bill
shows it as a line of its own, with what it took off. A charge for your highest power is not
changed: a free hour can still set the peak of the month.

**A network plan and a supply plan:** the offer comes from your supplier. With `covers: energy` the
network price stays. A set `price` is for both together, and a percentage comes off each.

State an offer before or after it happened. Hours gone by change the bill and the costs at once. The
history of the price sensors keeps what they showed then: `utility_tariffs.rebuild_prices` puts it
right. Hours start and end on the hour or the half hour, and two offers cannot overlap. One with the same
start is replaced, so an automation may state it twice. `remove_price_window` forgets one, and
`get_price_windows` lists them. They are not used when [plans are compared](#cheaper-plans), because
another supplier would not have made the offer.

This automation states free hours for every Sunday, on the day before:

```yaml
triggers:
  - trigger: time
    at: "12:00:00"
    weekday: sat
actions:
  - action: utility_tariffs.set_price_window
    data:
      config_entry_id: YOUR_ENTRY_ID
      start: "{{ today_at('11:00') + timedelta(days=1) }}"
      end: "{{ today_at('17:00') + timedelta(days=1) }}"
      name: Free Sunday
```

This one takes them from a calendar you keep the offers in, a day before each starts:

```yaml
triggers:
  - trigger: calendar
    event: start
    offset: "-24:00:00"
    entity_id: calendar.free_hours
actions:
  - action: utility_tariffs.set_price_window
    data:
      config_entry_id: YOUR_ENTRY_ID
      start: "{{ trigger.calendar_event.start }}"
      end: "{{ trigger.calendar_event.end }}"
      name: "{{ trigger.calendar_event.summary }}"
```

## Bill so far

![The Overview page of the bill dashboard](images/bill-dashboard.png)

The picture is the [bill dashboard](examples/README.md) that comes with the integration, with
sample meter readings.

In the integration's options, choose the sensors that count the energy you import and export, such
as your smart meter's totals (kWh, Wh or MWh, only ever rising). Every minute the rise since the
last reading is booked into a half-hourly history, which is saved and priced under the tariff for
the current bill period. You get the bill so far, the energy imported this period and how much of
the period the history covers. A meter that updates only every half hour or day books each step in
the minute it appears, so the bill by rate band can differ slightly from your supplier's. When the
tariff's prices change or are corrected inside the bill period, each day is priced under the
prices in force on it. The savings, the cheap electricity used this bill period and the
`check_bill` action price each day the same way.

On a plan whose price steps with the units used, a day costs what it added to the bill, so the days
add up to the bill and the later days show the later price. The forecast goes through the steps still
to come.

### The bill on a half-hourly price feed

A plan on a price feed, such as Agile Octopus, is billed at the published price of each half hour.
Where the prices change every quarter hour, as day-ahead prices in most of Europe do, your use is
kept by the quarter hour too and each is billed at its own price. This starts by itself. Days recorded
before it, and days filled from statistics, are spread evenly over their quarter hours.
Energy used in a half hour whose price is not published yet is left out of the total, never guessed:

- **Bill so far** has `complete`, which is false while a half hour waits for its price, and
  `half_hours_waiting`, how many do. The dashboard says so under the bill.
- When more than 48 half hours wait, a day's worth, the bill is unknown until the prices arrive. An
  earlier bill lacking that many is left out.
- A day with a half hour that waits is not in the list of days, and today's cost is unknown until each
  of its half hours has a price.
- When a price is more than an hour late, a repair says so. The feed is read again every half hour
  and the repair clears by itself.

### The last bill

**Last bill** is what the bill period before this one cost, priced from the half-hourly history under the plan you followed then, where the change of plan is remembered (see below), and otherwise under the plan you follow now. Its `plan` attribute names it. Use it to see whether this bill is running higher or lower, with one plan or many. It has `period_start`, `period_end`, `days_priced`, `days_in_period`, `coverage`, `import_kwh`, `lines` (each with `line`, `paid` and `included`) and `days` (each recorded day with its `date`, `total` and `lines`) as attributes. Its `bills` attribute lists up to twelve earlier bills, the oldest first, each with `period_start`, `period_end`, `days_priced`, `days_in_period`, `days_recorded`, `coverage`, `total`, `import_kwh` and `plan`. Each also says whether it is `whole` (95% of its half hours are held), its `per_day` cost when it is, and `new_plan` when its plan differs from the bill before. `dates_confirmed` is true for a bill whose last day you gave. When you also gave its total, `billed` is that total, and `difference` and `difference_percent` say how far it is from what your meter makes it. `bills_per_day` gives the `cost` a day over the whole bills and the `days` they cover. Each is priced at the prices of the plan followed then as they stand today, so two bills differ by what was used and by a change of plan, not by a price the same plan changed since. It is unknown until the history holds a day of that period. When the history starts partway through it, only the days held are priced and `coverage` and `days_priced` say so. It needs an import meter, not a house consumption meter.

On the Bills page of the dashboard, an earlier bill says **why it changed** from the one before. The difference is split into a longer or shorter bill, more or less use a day, what each kWh cost on average, standing charges, your highest power and what selling paid. The amounts add up to the difference. Tax and discounts are shared between them. It appears when both bills are whole.

**Cost rate** is what the home is costing right now, in the plan's currency per hour: the power your import meter shows, averaged over the last five minutes, at the import price in force, less the export power at the export price. A negative figure means you are earning. It needs no power sensor, because the power comes from the energy meters you already chose. The standing charge is not in it. Attributes: `import_power_kw`, `export_power_kw` and `import_price`. A meter that updates only every few minutes shows a steadier figure than a fast one, and the sensor is unknown until two readings are held.

**Solar savings this bill period** and **Battery savings this bill period** split the saving by source. They appear when both a battery discharge meter and a battery charge meter are set, and they add up to **Savings this bill period**. The battery's part is what the bill would have been without it: each half hour is priced again with the energy it gave back added to the grid exchange and the energy it took in taken off, then its wear is taken off and the change in the energy it holds is added. Energy that charged it from the grid at a low price and was used at a higher one therefore counts as saved only by the difference, and a battery that costs more than it returns shows as negative. Solar is the rest.

**Cost** and **Saving** over a window are priced for the last 30 days, the last 365 days and today, from the recorded half-hourly history. **Cost, last 30 days** is on by default and needs an import meter. **Saving, last 30 days** also needs a whole-home energy sensor. The other windows are off until you enable them on the entity page. A window crosses bill dates without trouble: the library prices it one bill period at a time and shares each standing charge by the days priced. A window longer than the history says so. `days_in_window` is its length, `days_covered` is how many days hold readings and `coverage` is the share of its time that was observed, so a new install does not claim a year. A saving window also has `bill_without_system` and `share`, the saving as a percentage of that bill. "Today" is the current local day so far.

**Export credit this bill period** is what the energy you exported earned, in the plan's currency, each half hour priced at the export price in force. It is the same figure as the export compensation statistic, summed over the bill period, and it updates a few minutes after each hour. It needs an export meter in the options. A plan that pays nothing for export shows 0.

## Peak demand

Some plans charge for the highest power you draw in a bill period, as well as for the energy. One
busy half hour, with the oven, a heater and a car charging together, then costs money for the whole
month. On such a plan, with an import meter set, you get these entities:

- **Peak demand warning** is on while the interval in progress is heading for a peak that raises
  the bill. It joins the energy used since the interval began with the power you are drawing now.
- **Peak demand this bill period** is the power the charge is set by so far.
- **Peak demand today** and **Peak demand this month** are the highest power drawn today and since
  the first of the month. Their attributes say how much energy it took, and when it started and
  ended.
- **Peak demand limit** is a peak you accept. At the start of a bill period no peak is set, so on a
  plan that charges for every kW almost any use raises the bill. Set the limit to a peak you
  normally cannot avoid, for example 4 kW, and the warning stays off up to it.

`extra_cost` on the warning is what the interval adds to your bills if the power stays as it is,
taxes included, compared with drawing nothing. It comes from the same calculation as the bill. So
a charge with a minimum gives no warning below it, and a charge that goes up in steps gives none
until a step is crossed. `stay_under_kw` is the power that avoids it for the rest of the interval.
It is 0 when the peak is already set.

- The import meter must update every minute or so. With a meter that reports every half hour or
  hour, the warning sees only energy already counted and can come too late.
- An interval is what the plan says: a quarter hour, a half hour or an hour. Use recorded before this
  was kept by the quarter hour gives half hours, and those smooth a short peak.
- The charge is not in the import price, or in the cheapest window.

### Charges on the average of 12 months

The capacity tariff in Flanders does not charge for the peak of one month alone. It averages the
highest peak of each of the last 12 months, and each month counts at least 2.5 kW. The bill, the
last bills and the savings all work that way.

- One high peak costs a little on every bill for a year. `extra_cost` is all of it at today's price,
  and `extra_cost_this_bill` is the part on this bill.
- **Peak demand this bill period** shows the average, and `peaks_kw` the peak of each month behind it.
- A month with no history is left out of the average, so the first year can differ from your bill.

Your network bills the quarter hours your meter measures. If your meter publishes its peak of the
month so far, choose that sensor under **Monthly peak measured by the meter** on the Energy meters
page in Configure, under **Electricity > Meters**. The page shows it only on such a plan. The sensor of DSMR Smart Meter and of
HomeWizard is filled in for you. The bill then uses the meter's peak where it is higher than the
recorded one, and earlier months are read from the sensor's statistics where it keeps them. Choose
the peak of the month, not the power now, or the bill comes out too high.

In Flanders, pick your region, then your Fluvius area and then your supplier's plan. The bill is the
two together.

To be told, import the peak demand blueprint with **Settings > Automations & scenes > Blueprints >
Import blueprint**: `https://github.com/macuistin/ha-utility-tariffs/blob/main/blueprints/automation/utility_tariffs/peak_demand.yaml`.
Its actions can use `{{ message }}`, `{{ extra_cost }}`, `{{ currency }}`, `{{ stay_under_kw }}` and
`{{ until }}`. It waits a minute first, so a kettle does not set it off, and can skip a small cost.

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
- A tariff that follows a price feed has no bands, so the sensors are unavailable for it.
- On a network plan and a supply plan, the two prices are added first. The cheapest hours are those
  where the sum is lowest, which can be other hours than the cheapest of either plan.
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

### When solar and a battery pay for themselves

Type what the solar system and the battery cost, and the day each was installed, under
**Configure > Electricity > Meters > Payback**. A sensor for each then gives the day it is forecast to have paid for itself:
"Solar pays for itself" and "Battery pays for itself". If you paid one price for both, split it.

- It takes the saving of the last 365 whole days, at the prices of the plan you follow now, and
  counts from the day of installation as if every year saved the same. A system that cost 5,000 and
  saves 500 a year has its date ten years after it was installed. It is a forecast, not a promise:
  prices, the weather and your use will change.
- It is unknown until a year is recorded with the equipment in place. `days_recorded` and
  `days_needed` say how far along that is. It is also unknown when the saving is too small to pay
  the cost back within 100 years.
- `saving_last_365_days`, `years_to_pay_back`, `saved_so_far_estimate` and `paid_back_percent` are
  attributes. The last two also assume that every year since the installation saved the same.
- It needs the whole home meter. The battery needs its charge and discharge meters too. Without
  them the whole saving counts as solar, as the two cannot be told apart.
- It is worked out once a day, and again when the plan is read again.

## A budget for each bill

Give the most you mean to spend on one bill, on the Bills page under **Budget for each bill**, for
example 150. The page and the overview then say whether this bill is heading over or under it, and
by how much. **Budget left this bill** is a sensor, below zero when the bill is heading over, so an
automation can warn you. Its `verdict` attribute is `within`, `heading_over` or `over`.

There is no budget, and no sensor, until you set one. Each tariff has its own. Only an administrator
can set it.

## The year ahead

Open **Bills** on the dashboard. **Your year ahead** says what the next 12 months are likely to cost,
between which two amounts, and what that rests on. It needs an import meter and a week of history.

- With last year recorded, each day ahead is the same weekday a year before, moved up or down by how
  your last four weeks compare with the same weeks last year. Your plan prices it, with the price
  changes already published and the standing charge.
- With only part of last year recorded, the other days repeat your last four weeks. With none of it,
  all of them do. The card then says that it cannot see winter or summer coming.
- On a price feed nobody knows next year's prices, so those of the last four weeks are repeated.
- The range covers what use alone does, about four times in five. A new price, a new car or a new
  heat pump is not in it. It is wide for a home that sells solar energy, because buying more and
  selling less both raise the bill.

It is worked out once a day, when you open the page.

### Does your monthly payment cover it?

![The year ahead and a monthly payment that is more than needed](images/year-ahead.png)

Many suppliers take the same amount every month and settle the difference once a year. Tap **Check
a fixed monthly payment** and give the amount, the day it is taken and the day your supplier next
settles. The balance on your last bill is optional, with a minus in front when you owe.

The card says first whether the payment is about right, too little or more than you need, and what
would cover it. Below that is the balance now and the balance expected on the day of settling. Once
two payments or fewer are left before that day, it suggests an amount for the year after instead.

- The count starts with the first day of the bill you are in. When a bill comes, give its balance and
  it starts again from there.
- When the amount changes, type the new one. The payments before that day stay at the old one.
- After the day of settling, the account starts again at zero and is settled a year later.
- A payment is for one tariff. When one payment covers electricity and gas, enter each part under its
  own tariff.
- When days are missing from the history, the card says how many were recorded, because the use of a
  missing day is not counted.
- Only an administrator can set, change or stop it. An install that sets no payment has nothing new.

The figures are in three sensors, for a warning of your own (see [the entities](entities.md)).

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

The bundled bill dashboard and the tariff tile show their words in the language each user has chosen.
Those translations are in `frontend/words/`, one file a language. The classic look has its own in
`dashboard_text/`, each English phrase beside its translation, and follows Home Assistant's language. Dates, the lines of a bill, plan names and the note about meters to choose stay as they
are. The translations were not written by native speakers, so a correction is welcome.

- A line with `included: true` is a tax already in the prices. It is part of the other lines, so
  leave it out when you add them up.
- Each day is priced on its own, so a standing charge is shared by the days priced. A day's
  `saved` is the bill difference, without the battery's stored energy or wear.
- A day with no recorded house load is left out.
- These attributes are not kept in the history.

**Bill so far** also has `projected_bill` and `days_left`. The projection is the whole period
priced with each day left using the average energy, band by band, of the last seven whole days
before today. On a price feed those days keep the prices they had. It is a pace, not a forecast: it knows nothing of the weather, a holiday or a price change still to come. It is
unknown until one whole day before today is recorded, and it equals the bill once the period ends.

Each of its `lines` has a `projected` figure from the same bill, so the lines add up to
`projected_bill`. `days` lists each recorded day of the period with its `date`, its `total` and its
`lines`: what that day added to the bill, with a period charge shared by the day. The bill
dashboard draws its **Line by line** and **Day by day** panels from them.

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
know exit fees, contract terms or whether you qualify for a plan. A plan the store marks as closed
to new customers is not compared, unless it is the one you follow. A plan that lists no export price
is priced with what your plan pays for export, prices by time of day included. Plans that hold only other areas, or cannot be read, are
left out and counted. To follow a plan, use Reconfigure.

The dashboard also compares plans over your last 3, 6 and 12 bills, as each is recorded, because one
bill cannot tell a summer plan from a winter one. **Compare plans over** is the range that the
dashboard, the tile and the repair about a cheaper plan use. It starts on the longest range held, and
a range longer than the history falls back to the longest one. The sensors keep to the last bill.

**Plan rank** also has `plan_lines`: the last whole bill line by line on each plan the ranking
lists, by plan name, with the followed plan under `Your plan`. The classic dashboard's **What if you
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
| `spare_load` | What one kW less of connected load would save, on a plan that charges for each kW you are connected for. Needs the connected load in the bill settings and 90 days of readings | `load_kw` (what you pay for), `highest_kw`, `days` (how many it was seen over), `per_kw`, `averaged` |

A rate is dear when it costs more than the middle of the tariff's rates. Every half hour is priced
at today's rates. These are sums over what the meters recorded, not a forecast, and a tariff
with one price all day has no dear rate to avoid. One on a price feed has only `spare_load`.

`spare_load` reads the highest power of up to a year from the power sensor of your grid connection on
the Energy dashboard. Without one it takes your meter's highest half hour and sets `averaged` to true.
An average hides short peaks, so it then shows only when there is more room to spare. Check what your
supplier says before you ask for less: there can be a fee, and going above your limit can cut the
supply. A plan with two limits, one for each part of the day, is checked as if it had one.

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

## What each device cost

The bundled dashboard's **Your home** page starts with what each smart plug or other device meter
cost: today, over 7 days, over any bill, or over your last 12 bills. The Overview page names the
three that cost most today. It needs an import meter.

![What each device cost, with one device opened](images/device-costs.png)

Tap a device to see what powered it, when it ran, and what it would have cost without solar and the
battery. **How this adds up** goes from the devices to the bill, line by line.

Each device has an icon and says what it is doing now, when Home Assistant knows: a hot water tank its
temperature, a washing machine the time left, a heat pump the room and what it is set to.

An opened device also lists the last times it ran, with what each run cost: a wash, a charge, a
dinner. A run starts when the device uses more than it does on standby, and ends after half an hour
of rest. A device that never rests for half an hour has no runs. One that starts more than eight
times a day, such as a fridge, is not listed either. Runs come from Home Assistant's 5-minute
statistics, which it keeps for 10 days unless you changed that.

### Cars and their charger

Only the charger costs money, so your cars are listed inside it. Under **Choose devices**, open the
charger and add the battery level of each car. The charger's row then says which car is charging or
plugged in, and the charger, once opened, says what each car took and cost.

- A charge goes to the car whose battery filled while the charger ran. When none did, or two did
  alike, it is listed as **Not known which car**.
- The cost for each 100 km (or 100 miles) needs the car's odometer in Home Assistant and at least 50
  driven. It is left out when more than a tenth of the energy went to no known car, and it never
  counts charging away from home. When the car has several distance sensors, the one that reads highest
  is used.
- One charger that serves several cars counts once in your bill, whatever the cars add up to.

### Devices in the picture

The picture at the top of the electricity dashboard draws a car charger with up to two of its cars,
an electric water heater such as an immersion, and heat pumps and electric heaters. Each lights up
and says what it draws while it runs, from 100 W. This works live and as you play back the day.

- They are the devices you chose, so nothing else needs setting up. Set **What is it?** if one is
  missing or drawn as the wrong thing.
- A device with a power sensor shows its power live. One without shows its last five minutes.
- A car shows how full it is. One that is not plugged in is faint.
- All heating adds up to one figure. A heater measured inside another one is not counted twice.

### Live power in the picture

The labels always add up: what the grid, solar and the battery give is what the devices with a label
and the rest of the home use. While no device has a label, the home shows all of its use. Where they come from depends
on Home Assistant's Energy settings (**Settings > Dashboards > Energy**):

- **With a power sensor on every source there**, the picture reads those sensors, so every figure is
  of this moment. Add one under **Power** to the grid, to each solar source and to each battery.
- **Without them**, power is worked out from the energy meters. A meter that counts in steps of
  0.1 kWh can be some minutes late, so a load that just started or stopped takes a while to show.
  After a restart, a part whose meter has not moved twice yet shows its newest recorded five minutes.

The bill never reads a power sensor.

### When to run a device

An opened device can carry advice, and **What your devices could save** on **Your home** lists every
saving found in the last 10 days, largest first.

![What your devices could save](images/device-savings.png)

| Device | What it can say |
| --- | --- |
| Washing machine, dryer, dishwasher | The time to start it, or that tomorrow is dry enough to dry outside |
| Car charger, hot water, pool pump | The time to start, or the cheapest hours when prices change each day |
| Heating, cooling | To warm or cool the home before the dearer rate starts, and that it starts and stops too often |
| Fridge, freezer | That it uses more than it did, which often means a worn seal |
| Television, computer | That it was left on at night, and what standby costs |
| Any, on a plan that charges for the highest power | What ran together at the peak |

- A saving is worked out from your own runs, priced again at another time of the same days. It counts
  the export pay you would have lost by using your own solar. It is what you would have saved, not a
  forecast.
- Fire services advise against running washing machines, dryers and dishwashers while you sleep, so
  the times suggested for them are from 06:00 to 23:00. Change the hours under **Choose devices**, or
  choose **Any time**.
- On a plan with one price all day, no time is better than another, so none is suggested.

### Choose the devices

Press **Choose devices** on the card. Only an administrator can do this. The page lists the devices
in Home Assistant that count energy, each with one choice:

- **Add** gives the device its own cost.
- **Leave out** puts it away, under **Left out** at the end. What it used counts in the rest of the
  home. You can add it back at any time.

Many devices have several energy sensors that count the same energy, such as a total, today and this
month. **Add** picks the one that looks like the running total, from its name and its reading, or
every socket of a power strip. A device with several sensors then opens, so you can check. Tick more
than one only when they measure different things, or the same energy is counted twice.

Tap a device in your costs to rename it, change its sensors, or say that it is measured inside another
device, such as a plug behind a circuit meter, so that its energy is counted once.

An opened device also says **What is it?** The kind is guessed from its name and decides the icon, the
readings and the advice. Below it are the readings to show with it, filled in when they are found. You
can pick a sensor of another device, such as a thermometer on the hot water tank. These choices are
kept by this integration and never change the Energy dashboard.

The list is the Energy dashboard's own list of individual devices. A device added or renamed in one
place is there in the other, and one you already set up is there from the start. Leaving a device out,
or taking a tick away, changes only this card. Remove a device in the Energy dashboard's settings.

The page also has **Use my plan's costs**, when the Energy dashboard's grid connection reads the same
import meter. It picks the [cost statistics](#cost-and-compensation-statistics) there for you, and
asks before it replaces a cost you chose.

### Sensors for a device

Each device in your costs has three sensors on the electricity tariff's device page. They are off
until you turn them on:

- **Cost, today** and **Cost, this bill** start again at midnight and with each bill.
- **Cost, last run** is what the last finished run cost. Its attributes say when it started and
  ended, the kWh, and the average cost of the runs in the last 10 days.

The figures are the card's own, read again every ten minutes. A device you hide or leave out shows
as unavailable, and one you remove from the Energy dashboard loses its sensors.

### How the cost is worked out

- Each hour, every device gets the same mix of solar, battery and grid as the whole home had.
- Energy from the grid costs the plan's price at that time. Solar is free. Energy from the
  battery costs what filling it cost, on average, losses included.
- Energy the battery gave that your meters never saw go in has no known cost, such as what was in it
  before your history starts. It counts as free, and the card says how many kWh there were. With no
  meter for the energy put in the battery, that can be most of it.
- What no device counted is the **Rest of the home**.
- The standing charge and other fixed charges are not shared out between devices. They have their own
  line under **How this adds up**.
- With no meter for the whole home, the devices share the energy bought in each hour. What they used
  beyond it was not bought, so it is free and shows as solar. What was bought and no device counted
  is the **Rest of the home**, so **How this adds up** still reaches the bill.

Costs go back as far as both your meters' history and the device's long-term statistics do. Home
Assistant keeps those by the hour, so where a price changes on the half hour, a device's hour is
shared between the two prices as the home's was.

## What used your water, gas or oil

The dashboard page of a water, gas, heating oil or LPG tariff, and of a custom utility counted in
kWh, says what the last 10 days went on. It needs an import meter that is a sensor. A
[history with no sensor](#a-meter-with-no-sensor) comes too late to be split by the hour.

![What used your heating oil, the tank and ways to use less](images/oil-uses.png)

### Water devices

Add a shower, a washing machine or a garden tap with its own water meter as a water device in the
Energy dashboard's settings. The page then shows what each one took and cost, how many times it ran
and how much it took each time. What no device counted is the **Rest of the home**.

### Heating and hot water

One meter counts the whole home, so its use is split by what the boiler was doing in each half hour.
With the boiler at rest, the use goes under **Everything else**, such as cooking. When Home Assistant
has a boiler whose entities say when it heats rooms and when it heats water, it is found by itself.
Otherwise an administrator opens **Set up your boiler** at the end of the page:

| Setting | What it is for |
| --- | --- |
| On while it heats the rooms | An on/off sensor, a switch or a thermostat |
| On while it heats water | An on/off sensor or a switch |
| Is hot water kept in a tank? | The lowest flow temperature suggested, and whether electricity is cheaper |
| Temperature of the water sent to the radiators | The advice on the flow temperature |
| Temperature outside | The comparison with the weather |
| Level of the tank, and what it holds | How long the tank lasts, for heating oil and LPG |

Any of them can stay empty. These choices are this integration's own, and nothing else changes.

### Ways to use less

| Advice | When it shows |
| --- | --- |
| Water never stopped at night | Water ran in every hour from 01:00 to 05:00, three nights or more in a row |
| Turn the heating's flow down | The boiler sends its water out well above 65 °C, or 60 °C when you said there is no hot water tank |
| Which is the cheaper way to heat water | You said hot water is kept in a tank, and an electricity tariff is followed too. The boiler is taken to be 85% efficient |
| More, or less, than the weather explains | The last 14 days against at least 21 days before, each day judged by how cold it was |
| Order oil | 60 days or fewer are left. The date leaves two weeks for the delivery |
| The tank fell while the burner was off | It lost 1% or more in a rest of the burner, twice or more in 10 days |

A hot water tank has to stay hot enough to keep bacteria from growing, so no flow temperature under
65 °C is suggested where a boiler may fill one. The flow temperature advice gives no saving, because
the home's own readings cannot show one.

## Solar to spare

A home with solar panels sees what they will have to spare today and tomorrow, and what to do with it:
use it now, use it later, or sell it. It is a card on **Overview** and **Prices**, a set of
[sensors](entities.md#solar-to-spare), and the action `get_solar_surplus`.

Set it up on the Energy dashboard: open your solar panels there and choose a forecast. Any
integration that offers one there works, such as Forecast.Solar. The tariff needs an import meter.

- **What the home uses** is the average of the last 28 days for each half hour, weekends apart from
  weekdays, from your home meter. With no home meter it is what you bought and what the panels made,
  less what you sold and what went into the battery. It needs three whole days first.
- **A battery** is filled before anything counts as to spare, from the charge it has now. Set its
  size and its charge sensor in the options. A battery you charge at night starts the next day with
  what it usually holds then.
- **Use it or sell it** compares what selling a kWh pays with the cheapest hour to buy one. When
  selling pays more, run things at the cheapest hour instead.
- **Best time to run something** counts the sun too: energy to spare costs what you would have been
  paid for it.

It is an estimate, as good as the forecast. No bill, price or plan comparison reads it.

## When to sell

On a plan that pays more for what you send to the grid at some hours, **Best export start** and
**Best export end** say when, and **Best export time active** turns on for an automation.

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

### A meter with no sensor

Some utilities give your use on their website a day or more later. An integration that reads it, such
as Opower, writes long-term statistics and makes no sensor. Choose that history on the **Energy
meters** page, in **Imported energy, from a history with no sensor**. Gas and water have the same
box. If the Energy dashboard already uses it, setup suggests it.

- The bill runs as late as the utility's figures. **Bill so far** has `meter_read_to`, the end of the
  last half hour it holds. The days not given yet cost only the standing charge until they come, and
  `projected_bill` counts them at the pace of the days before.
- The history is looked at every hour, and a day the utility adds or corrects is filled in.
- A figure for a whole day is spread evenly over the day. On a plan with one price that is exact. On
  a plan with day and night rates it is not, so choose an hourly history where there is one. A figure
  for a month or a whole bill is left out.
- There is no power to show, so there is no **Cost rate** and no replay of today, and the tile shows
  the price now.
- When one meter is a history, every meter is read from its statistics and none live.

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
  service: electricity  # or gas, water or heating, electricity when left out
response_variable: bill
```

## Automation triggers

In the automation editor, choose **Utility Tariffs** and one of these triggers. Nothing is set up
first:

- **Cheapest time of the day started** and **ended**
- **Most expensive time of the day started** and **ended**

Set the **Length**, such as 3 hours to charge a car (1 hour if you leave it). The day runs from
midnight to midnight, so each trigger runs at most once a day. The action can use `trigger.start`,
`trigger.end` and `trigger.price` (the average price of the stretch). For gas, water or your own
utility, choose the **Service**.

## Cheapest hours blueprints

Three automation blueprints run a device in the cheapest hours of your electricity plan. Import one
with **Settings > Automations & scenes > Blueprints > Import blueprint** and paste its address:

- Charge the car: `https://github.com/macuistin/ha-utility-tariffs/blob/main/blueprints/automation/utility_tariffs/charge_car.yaml`.
  Plug in, and it charges in the cheapest hours before the time you need the car.
- Heat water: `https://github.com/macuistin/ha-utility-tariffs/blob/main/blueprints/automation/utility_tariffs/heat_water.yaml`.
  It heats every day in the cheapest hours between two times, such as 2 hours between 21:00 and 07:00.
- Run an appliance: `https://github.com/macuistin/ha-utility-tariffs/blob/main/blueprints/automation/utility_tariffs/run_appliance.yaml`.
  Load the washing machine, dishwasher or dryer and turn on a toggle helper. It starts in the
  cheapest window that still finishes in time. The machine must have a start you can control, or
  start by itself when a smart plug gives it power.

How they behave:

- They plan again every five minutes, so prices published later in the day are used.
- A car counts as unplugged after 10 minutes, so a charger that drops its reading for a moment does
  not end the charge or start a second one. The usual words of common chargers for plugged in are
  known, and you can change them under **More options**.
- A switch that does not take a command is sent it again every five minutes.
- The car and the heater often want the same cheap hours. To keep them apart, pick the charger switch
  under **Wait while these are on** in the water blueprint. The water then heats after the car, or at
  the last moment that still fits.
- With no prices, or too little time left, they run at the last moment that still fits. The car and
  the water stop at the time you set, even if they had less than the hours you asked for.
- The car and water blueprints turn the switch off while they wait and when they finish. To take
  over by hand, turn the automation off. To charge now, then turn the switch on.
- After Home Assistant restarts they plan the full time again, so a charge or a heat that was part
  done can run longer. The car and the thermostat still stop when they are full or hot.
- If Home Assistant stops while a device is on, the device stays on until Home Assistant is back.
- They need an electricity plan. The car and water ones use the cheapest hours wherever they fall.
  Under **More options** you can keep to one unbroken stretch, or run your own actions for a device
  that has no switch, such as a charger whose charge mode is a list: choose its fast mode to start
  and its stopped mode to stop.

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
