# Entities and actions

Each followed tariff is one device. Prices are in the tariff's currency per kWh.

| Entity | Meaning |
| --- | --- |
| Import price, Export price | The price in force now, all taxes and discounts in. On a plan whose price steps with the kWh used in a bill (a tier table, such as a lower price for the first 1,000 kWh of the month), Import price is the price of your next kWh: the step the bill period has reached, counted by your import meter. With no import meter it stays at the price heavy use pays, which is the last step. While a discount that ends is running, Import price also has `discount_ends` (the day it ends) and `standard_price` (the price of each band after it), and nothing extra otherwise. Attributes `raw_today` and `raw_tomorrow` list the day's prices as `start`, `end` and `value`, the shape the Nordpool integration publishes, so a cheapest-hours blueprint or chart written for it reads this sensor too. `tomorrow_valid` says whether tomorrow is fully priced, and `raw_tomorrow` is empty until it is. `forecast` lists the next 48 hours in the shape evcc takes from a custom tariff (ISO times and `value`), and the same list suits EMHASS On a tier table, Import price also has `tier` (the step reached, from 1), `tier_count`, `tier_price`, `tier_kwh_used`, `tier_kwh_left` (empty on the last step) and `next_tier_price`, and the bill dashboard says it in a line under the price. Bill so far has the same attributes. Attribute `price_parts` splits the price into energy, levies, discounts and taxes, from the same bill calculation. It is left out on a price feed and on a tier table. On a utility of your own with dated price changes, Import price also has `price_changes`: each change's `from` day (empty for the first prices) and `price`, earliest first |
| Import rate band | The name of the band in force now |
| Previous import price, Next import price, Next price change | The price before the current one, the one after it, and when it starts |
| Day class today, Day class tomorrow | The class of the day for a plan whose prices depend on one the supplier announces, such as a colour or a critical-peak day: the class name, `standard` for a day with none, and unknown while the day is not yet announced. Only a plan with such classes has them. The price sensors and the bill already price each day by its class |
| Standing charge | The fixed charge for each day, in the plan's currency a day, with tax and discounts applied. A charge made once a month is spread over the days. `billing_period_months` and `per_billing_period` give the amount a full bill period carries, in the period the plan bills it. Zero for a plan with none |
| Import price rating | Where the current price sits in today's range: very low, low, normal, high or very high. A flat tariff is always normal |
| Lowest, highest and average import price today | Over the local day. The average is weighted by time. The export versions are off until you enable them |
| Time of the lowest and highest import price, today and tomorrow | Timestamps, all off until you enable them. Tomorrow's is unknown until the whole day is priced. A band that began the day before gives the start of the day |
| Import price as a share of today's highest | Percentage, off until you enable it |
| Cheaper periods today | How many half hours of today cost less than now, off until you enable it. Unknown until the day is priced in full |
| Lowest, highest and average import and export price tomorrow | The same figures for tomorrow, all off until you enable them. They are unknown until tomorrow's prices are all held, so a price-feed tariff shows nothing until the feed publishes the whole day, and never a guess |
| Cheapest window start and end, Dearest window start, Cheapest window active | The best stretch of the length set in the options, from now to the end of tomorrow. The window starts at its earliest best time and ends where that price stops changing, so a window inside a long band ends with the band |
| Off-peak | On while the tariff's lowest import price is in force. Off-peak means that lowest price only, not every band below the day's average, so a three-band tariff is off-peak in its cheapest band alone. Its attributes `current_start`, `current_end`, `next_start` and `next_end` hold the times. Unavailable, not off, for a tariff with one price all day and for one that follows a price feed |
| Negative price | Only for a tariff on a price feed. On while the import price in force is below zero, so a load can run and be paid for it. Unavailable when no price is held for now |
| Price spike | Only for a tariff on a price feed. On while the price is high and at least twice the middle price for this time of day over the past days (the prices known ahead until a week of history is held), so a load can be stopped when the price runs away from its usual level. A regular daily peak is not a spike. Unavailable when no price is held for now or too little is known to rate it |
| Import price: *band*, Export price: *band* | One sensor for each rate band of the tariff, so an automation can read the off-peak price at noon. The price is the all-in price of one more kWh in that band, with every tax and discount applied, from the same bill calculation as the bill. When a new revision adds a band its sensor appears, and when a revision drops a band its sensor is removed, with no reload. A tariff with more than three bands has these sensors off until you enable them. A tariff on a half-hourly price feed has no band prices and none of these sensors. Attributes: `in_force` (whether the band applies now), `in_force_until`, `next_start` and `next_end` (the next time it applies, from the prices held), `windows` (each rule that puts time into the band: clock times, weekdays, months, how a public holiday counts, or `otherwise` for the band that applies when no rule does) and `price_parts` (the price split into energy, levies, discounts and taxes) |
| Prices valid from, Prices valid to, Tariff status, Prices last read, Tariff summary, Tariff store offline, Tomorrow's prices available | Diagnostics. The dates are the store's for the plan in force (valid to is unknown while open ended). Tariff status is `current`, `ending` (an end date within 14 days and nothing after it), `ended` (the store lists the plan but holds no prices in force) or `withdrawn` (the store no longer lists it). It is worked out from the store, never typed. The sensor's `needs_attention` attribute is true for `ended` and `withdrawn`, which also raise a repair issue until you follow another plan or the store lists the plan again. The prices already held stay in use meanwhile. Prices last read is when this install last read the store. The summary is named after the plan and lists provider, country, how complete the store is for that country and why, revision, source link (the page of the plan's country on powercompare.org), completeness and band prices. Tomorrow's prices available is only for a tariff on a price feed |

### Price forecast

| Entity | Meaning |
| --- | --- |
| Price forecast | The time the prices are known until. For a tariff on a price feed that is the end of the published prices. For a fixed tariff the prices hold until the next revision the store holds, so it is that revision's start, or unknown when there is none (the `prices_fixed` attribute is true). Its `slots` attribute lists the next 48 hours (start, end, import price, export price, band and whether the price is `fixed` or `published`). `import_rates` and `export_rates` hold today's and tomorrow's prices as rows of `start`, `end` and `value`, the shape evcc reads, with neighbouring half hours at the same price joined into one row. None of these attributes are kept in the history. `changes` lists revisions the store already holds, with each band's new price. `window_percentiles` and `history_percentiles` give the low, 50th and high percentile of the prices ahead and of this time of day over the last 28 days (shown after 7 days). `complete` says whether prices are known to the end of the range asked for |
| Next tariff change | The day the next revision starts, with the band prices before and after |
| Tariff price changes | How many times the store holds this plan's prices changing in the last three years. `revisions` lists each set of prices with the day it started (`from`, `import_prices` by band, `standing_charge` a day) and `changes` each price that moved, the newest first (`date`, `what`, `before`, `after`, `change`). A revision that moved no price is not counted. Unknown for rates you typed and for a tariff on a price feed |
| Next low price, Next high price | When the price next falls to the low percentile of the prices known ahead, or rises to the high one, with when that stretch ends |
| Price level (tariffs on a half-hourly price feed only) | Low, mid or high for the price now, compared with this time of day over the last 28 days, or with the prices ahead until a week of history is held. The `basis` attribute says which. Attributes: `low_at_or_below` and `high_at_or_above` (the prices known ahead that count as low and high), and `periods`: today's and tomorrow's runs of low, mid and high with their `start`, `end`, `lowest`, `highest` and time-weighted `average`. The runs are rated against the prices known ahead, so they show where the cheap and dear stretches lie |
| Low price percentile, High price percentile | Numbers that set what counts as low (1 to 49, default 10) and high (51 to 99, default 90). A change applies at once |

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
