# Entities and actions

Each followed tariff is one device. Prices are in the tariff's currency per kWh.

| Entity | Meaning |
| --- | --- |
| Import price, Export price | The price in force now, all taxes and discounts in. On a plan whose price steps with the kWh used in a bill (a tier table, such as a lower price for the first 1,000 kWh of the month), Import price is the price of your next kWh: the step the bill period has reached, counted by your import meter. With no import meter it stays at the price heavy use pays, which is the last step. While a discount that ends is running, Import price also has `discount_ends` (the day it ends) and `standard_price` (the price of each band after it), and nothing extra otherwise. Attributes `raw_today` and `raw_tomorrow` list the day's prices as `start`, `end` and `value`, the shape the Nordpool integration publishes, so a cheapest-hours blueprint or chart written for it reads this sensor too. `tomorrow_valid` says whether tomorrow is fully priced, and `raw_tomorrow` is empty until it is. `currency` stands beside the lists, which is what HAEO needs to read them: choose this sensor there as the import or export price. That is from HAEO's code, not tried on a live install. `forecast` lists the next 7 days, or as far as the prices are known (a day-ahead plan is known to the end of tomorrow), in the shape evcc takes from a custom tariff (ISO times and `value`), and the same list suits EMHASS. On a tier table, Import price also has `tier` (the step reached, from 1), `tier_count`, `tier_price`, `tier_kwh_used`, `tier_kwh_left` (empty on the last step) and `next_tier_price`, and the bill dashboard says it in a line under the price. Bill so far has the same attributes. Attribute `price_parts` splits the price into energy, levies, discounts and taxes, from the same bill calculation. It is left out on a price feed and on a tier table. On a utility of your own with dated price changes, Import price also has `price_changes`: each change's `from` day (empty for the first prices) and `price`, earliest first |
| Import rate band | The name of the band in force now |
| Gas price per m³ | The gas price in force for a cubic metre, for a gas plan priced per kWh. It is there once you have said how much energy is in 1 m³ of gas on the Gas meter page, and uses the figure that holds today (attribute `kwh_per_m3`). A plan priced per m³ already shows this as Gas price |
| Previous import price, Next import price, Next price change | The price before the current one, the one after it, and when it starts |
| Day class today, Day class tomorrow | The class of the day for a plan whose prices depend on one the supplier announces, such as a colour or a critical-peak day: the class name, `standard` for a day with none, and unknown while the day is not yet announced. Only a plan with such classes has them. The price sensors and the bill already price each day by its class |
| Day class forecast | An estimate of the class of the first day not announced yet, off until you turn it on. Only EDF's Tempo colours have one. The `days` attribute lists the days after it with the chance of each class in per cent. No price, bill or plan comparison reads it. Turned on, it reads a file from [Open DPE](https://open-dpe.fr) every three hours (CC BY 4.0) |
| Peak demand warning | Only for a plan that charges for your highest power, with an import meter set. On while the half hour (or hour) in progress is heading for a peak that raises the bill. Attributes: `heading_for_kw`, `raises_bill_above_kw`, `stay_under_kw` (the power for the rest of the interval that avoids it), `extra_cost` (on this bill and, for an average of months, on later ones), `extra_cost_this_bill`, `currency`, `counts_now`, `interval_start` and `interval_end`. See [Peak demand](features.md#peak-demand) |
| Peak demand this bill period | The power the charge is set by so far, in kW: the highest peak, or the average of the highest few, or of the last 12 months, where the plan averages them. `peaks_kw` lists them |
| Peak demand today, Peak demand this month | The highest power drawn today and since the first of the month, in kW. `energy_kwh`, `start` and `end` say how much energy it took and when. With the meter's own peak set, the month shows the higher of the two, `meter_kw` is the meter's and `recorded_kw` the one recorded here |
| Peak demand limit | A number in kW, 0 at first. The warning stays off for a peak up to it |
| Standing charge | The fixed charge for each day, in the plan's currency a day (`EUR/day`), with tax and discounts applied. It can be a fixed cost in the Energy dashboard of Home Assistant 2027.1. A network plan and a supply plan are added. A charge made once a month is spread over the days. `billing_period_months` and `per_billing_period` give the amount a full bill period carries, in the period the plan bills it. Zero for a plan with none |
| Import price rating | Where the current price sits in today's range: very low, low, normal, high or very high. A flat tariff is always normal |
| Lowest, highest and average import price today | Over the local day. The average is weighted by time. The export versions are off until you enable them |
| Time of the lowest and highest import price, today and tomorrow | Timestamps, all off until you enable them. Tomorrow's is unknown until the whole day is priced. A band that began the day before gives the start of the day |
| Import price as a share of today's highest | Percentage, off until you enable it |
| Cheaper periods today | How many half hours of today cost less than now, off until you enable it. Unknown until the day is priced in full |
| Lowest, highest and average import and export price tomorrow | The same figures for tomorrow, all off until you enable them. They are unknown until tomorrow's prices are all held, so a price-feed tariff shows nothing until the feed publishes the whole day, and never a guess |
| Cheapest window start and end, Dearest window start, Cheapest window active | The best stretch of the length set in the options, from now to the end of tomorrow. The window starts at its earliest best time and ends where that price stops changing, so a window inside a long band ends with the band |
| Export rate band, Next export price, Best export start and end, Best export time active | Electricity only. The name of the export band in force, the next different export price (attribute `starts` says when), and the time from now to the end of tomorrow that pays most for the length set in the options. It ends where that price changes. Off until you enable them on a plan that pays one export price all day, where the best time stays unknown |
| Network rate band, Supplier rate band, Network import price, Supplier import price | Only for a network plan and a supply plan together. Each plan's own band and price, which the other price sensors add. Attributes: `cheapest` (whether this is that plan's lowest price of today and tomorrow), `next_start`, `next_band` and `next_price` |
| Off-peak | On while the tariff's lowest import price is in force. Off-peak means that lowest price only, not every band below the day's average, so a three-band tariff is off-peak in its cheapest band alone. Its attributes `current_start`, `current_end`, `next_start` and `next_end` hold the times. Unavailable, not off, for a tariff with one price all day and for one that follows a price feed |
| Negative price | Only for a tariff on a price feed. On while the import price in force is below zero, so a load can run and be paid for it. Unavailable when no price is held for now |
| Price spike | Only for a tariff on a price feed. On while the price is high and at least twice the middle price for this time of day over the past days (the prices known ahead until a week of history is held), so a load can be stopped when the price runs away from its usual level. A regular daily peak is not a spike. Unavailable when no price is held for now or too little is known to rate it |
| Import price: *band*, Export price: *band* | One sensor for each rate band of the tariff, so an automation can read the off-peak price at noon. The price is the all-in price of one more kWh in that band, with every tax and discount applied, from the same bill calculation as the bill. When a new revision adds a band its sensor appears, and when a revision drops a band its sensor is removed, with no reload. A tariff with more than three bands has these sensors off until you enable them. A tariff on a half-hourly price feed has no band prices and none of these sensors. Attributes: `in_force` (whether the band applies now), `in_force_until`, `next_start` and `next_end` (the next time it applies, from the prices held), `windows` (each rule that puts time into the band: clock times, weekdays, months, how a public holiday counts, or `otherwise` for the band that applies when no rule does) and `price_parts` (the price split into energy, levies, discounts and taxes) |
| Year forecast | Off until you turn it on. What the next 12 months are likely to cost, from last year's use. `low` and `high` give the range, `method` is `last_year`, `part_of_last_year` or `recent_days`, `change_percent` is how your last four weeks compare with last year, and `repeats_prices` is true on a price feed. See [The year ahead](features.md#the-year-ahead) |
| Payment account balance, Suggested monthly payment | Only while a fixed monthly payment is set on the dashboard. What is in credit, or owed when it is below zero, and the monthly amount that brings the account to zero. The balance has `expected_at_settlement`, `settles_on` and `paid`. The suggestion has `current_payment` and `verdict` (`on_track`, `short` or `over`) |
| Contract end | The last day of your own contract, only once you have typed it in. Attributes: `days_left` and `remind_on`. See [When your contract ends](configuration.md#when-your-contract-ends) |
| Prices valid from, Prices valid to, Tariff status, Prices last read, Tariff summary, Tariff store offline, Tomorrow's prices available | Diagnostics. The dates are the store's for the plan in force (valid to is unknown while open ended). Tariff status is `current`, `ending` (an end date within 14 days and nothing after it), `ended` (the store lists the plan but holds no prices in force) or `withdrawn` (the store no longer lists it). It is worked out from the store, never typed. The sensor's `needs_attention` attribute is true for `ended` and `withdrawn`, which also raise a repair issue until you follow another plan or the store lists the plan again. The prices already held stay in use meanwhile. A plan whose prices ran out in the last 31 days, with nothing that took over, is priced at its last prices after a restart too. The status sensor and both price sensors then carry `last_priced_day`, and the price sensors `out_of_date`. Prices last read is when this install last read the store. The summary is named after the plan and lists provider, country, how complete the store is for that country and why, whether the plan, or the network and supply plans together, hold every charge on the bill (`whole_bill`), revision, source link (the page of the plan's country on powercompare.org), completeness and band prices. Tomorrow's prices available is only for a tariff on a price feed |

### Price forecast

| Entity | Meaning |
| --- | --- |
| Price forecast | The time the prices are known until. For a tariff on a price feed that is the end of the published prices. For a fixed tariff the prices hold until the next revision the store holds, so it is that revision's start, or unknown when there is none (the `prices_fixed` attribute is true). Its `slots` attribute lists the next 48 hours (start, end, import price, export price, band and whether the price is `fixed` or `published`). `import_rates` and `export_rates` hold today's and tomorrow's prices as rows of `start`, `end` and `value`, the shape evcc reads, with neighbouring half hours at the same price joined into one row. None of these attributes are kept in the history. `changes` lists revisions the store already holds, with each band's new price. `window_percentiles` and `history_percentiles` give the low, 50th and high percentile of the prices ahead and of this time of day over the last 28 days (shown after 7 days). `complete` says whether prices are known to the end of the range asked for |
| Next tariff change | The day the next revision starts, with the band prices before and after |
| Tariff price changes | How many times the store holds this plan's prices changing in the last three years. `revisions` lists each set of prices with the day it started (`from`, `import_prices` by band, `standing_charge` a day) and `changes` each price that moved, the newest first (`date`, `what`, `before`, `after`, `change`). A revision that moved no price is not counted. Unknown for rates you typed and for a tariff on a price feed. For a network plan and a supply plan, a set of prices is the two added, and a change of either plan is listed |
| Solar pays for itself, Battery pays for itself | The day each is [forecast](features.md#when-solar-and-a-battery-pay-for-themselves) to have saved what it cost. Made when its cost and the day it was installed are set. Unknown until a year is recorded with it in place |
| Next low price, Next high price | When the price next falls to the low percentile of the prices known ahead, or rises to the high one, with when that stretch ends |
| Price level (tariffs on a half-hourly price feed only) | Low, mid or high for the price now, compared with this time of day over the last 28 days, or with the prices ahead until a week of history is held. The `basis` attribute says which. Attributes: `low_at_or_below` and `high_at_or_above` (the prices known ahead that count as low and high), and `periods`: today's and tomorrow's runs of low, mid and high with their `start`, `end`, `lowest`, `highest` and time-weighted `average`. The runs are rated against the prices known ahead, so they show where the cheap and dear stretches lie |
| Low price percentile, High price percentile | Numbers that set what counts as low (1 to 49, default 10) and high (51 to 99, default 90). A change applies at once |
| Compare plans over | A choice of how far back plans are compared: the longest range held, the last bill, or 3, 6 or 12 bills. The dashboard, the tile and the repair about a cheaper plan use it. **Plan rank** and **Cheapest plan saving** stay on the last bill. Needs an import meter |

A fixed tariff is priced two weeks ahead, over every revision the store already holds. A tariff
on a price feed such as Agile Octopus is priced from the published half-hourly prices and stops
where they stop: nothing is guessed for the part not yet published. Tomorrow's Agile prices appear
in the afternoon, so the feed is read every half hour from 16:00 until they are held. If they are
still missing after 22:00 a repair issue says so. The price history for the percentiles builds as
days are published.

The `get_prices` action returns every price that overlaps a range, from yesterday to the furthest
price known, with the import and export price, band and source, and says whether the range is
fully covered and where the prices are known until. The
`find_window` action finds the cheapest or dearest stretch for a load of a given power. The
`find_cheapest_slots` action finds the cheapest slots that add up to a length of time, either as one
stretch or as separate slots (`mode`), with an optional minimum or maximum price. The `check_bill` action sets a supplier's bill against the meters over the same days (see below). All four return
their answer, so use them with `response_variable`.

The `set_bill_end` action saves the last day of a bill that came (`last_day`), with its total if you
give one (`amount`). `replaces` is the last day shown before, when you move a bill you already
corrected. `remove_bill_end` goes back to the estimate. See
[bills that end early or late](configuration.md#bills-that-end-early-or-late).

The `set_price_window` action states hours your supplier announced at another price: `start`, `end`, an
optional `name`, and `percent_off` or `price` (free with neither). `covers: energy` leaves the network
charges and taxes as they are. `remove_price_window` forgets the hours that begin at `start`, and
`get_price_windows` lists them. Once you state the first one there is a **Special price hours** binary
sensor, on while they last, with the hours under way (`current`) and the ones that follow (`next`). See
[free hours and other offers](features.md#free-hours-and-other-offers).

The `get_solar_surplus` action returns the solar energy expected to be to spare, by half hour, with
the advice below. Give `energy` (kWh) and `duration` to get the best time to run something
(`best_time`), with the sun counted at what selling it would pay.

### Solar to spare

Made when the Energy dashboard has a [solar forecast](features.md#solar-to-spare) and the tariff has
an import meter. Unknown until three whole days of use are recorded.

| Entity | Meaning |
| --- | --- |
| Solar surplus left today, Solar surplus tomorrow | The kWh expected beyond what the home uses and the battery takes. Attribute `forecast` on the first lists each half hour from now to the end of tomorrow: `start`, `solar_kwh`, `used_kwh` and `spare_kwh`. It is not kept in the history |
| Solar surplus expected now | The average power to spare in this half hour, in kW |
| Solar surplus start, Solar surplus end | The stretch with the most to spare, today if any is left, else tomorrow |
| Solar surplus level | `none`, `low` or `high` for this half hour. High is 1 kW or more |
| Solar surplus advice | `use_now`, `use_later`, `sell` or `none`. Attributes: `sold_for` (what a kWh to spare earns), `cheapest_to_buy` (the lowest import price in the same days) and `gain_per_kwh_used` (the difference) |
| Solar surplus expected | On in a half hour with 0.1 kWh or more to spare |

### Charting the prices

The price forecast sensor holds the prices as attributes, so a chart card needs no template. The
entity id below uses `electricity_tariff`, the name a new tariff's device gets. If you renamed the
device, use its name. This apexcharts-card example draws today's and tomorrow's import price as steps:

```yaml
type: custom:apexcharts-card
graph_span: 48h
span:
  start: day
header:
  show: true
  title: Import price
series:
  - entity: sensor.electricity_tariff_price_forecast
    type: line
    curve: stepline
    data_generator: |
      return entity.attributes.import_rates.flatMap((row) => [
        [new Date(row.start).getTime(), row.value],
        [new Date(row.end).getTime(), row.value],
      ]);
```

![Today's import price on a half-hourly tariff, drawn as steps](images/dynamic-prices.png)

Use `export_rates` for the export price. The rows are not checked against a live evcc or Predbat
install: the shape is the one evcc's custom tariff reads, so verify it there before relying on it.

## Units and state classes

A utility of your own shows its own unit, such as `<currency>/L`. A gas or custom tariff with a
typical use and no meter has an **Estimated bill** sensor, marked by its `estimate` attribute.
The bill attributes named for kWh, such as `import_kwh`, count the tariff's unit.

Every price sensor has the unit `<currency>/kWh`, which is what the Energy dashboard checks for
a price entity. It needs a numeric state and a unit ending in a price per energy unit, and nothing
else, so it does not ask for a device class or a state class.

Only the **Import price** and **Export price** (the price in force now) have the `measurement`
state class, so Home Assistant keeps long-term statistics for them. The next and previous price,
the day's lowest, highest and average, the price rating and the window and forecast sensors have
no state class, so they are not summarised into statistics. Their values come from the same held
prices, and a long history of them adds nothing the current price does not already hold.

This follows the integrations that the maintainers compared. In Home Assistant 2026.10, Nord Pool,
Amber Electric, easyEnergy and EnergyZero give the `measurement` class to the price in force now.
Nord Pool also gives it to its optional block averages and its optional daily average, and Amber
to its forecast. None of them gives it to the last, next, lowest or highest price. Changing a state
class later changes what is kept in statistics, so do not add one to another sensor without a
reason.
