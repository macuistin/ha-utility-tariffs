# Configuration

## Options

The last page of setup asks for the meters and bill dates below, with the meters from your Energy
dashboard suggested. Leave it empty to show prices only. The same fields are in the options.

Open the integration, choose the three dots, then **Configure**. Configure is a list of pages, each
with a line saying what is set now. Open a page, change it and you come back to the list. Coming back saves the change and reloads the integration once. Choose **Done** to close Configure.

| Page | What is on it |
| --- | --- |
| Electricity tariff, Gas tariff, Water tariff | **Choose a different plan** with the same pages as setup: country, supplier and plan, area, or your own rates. A Bills page follows, for the day a bill starts, how long it runs and, for electricity, the connected load. The same page, and the window length and cheap rule, can also be opened from the tariff page without changing the plan, because they belong to that fuel's tariff. The sensors keep their entity IDs and history. Each service is changed from this one Configure. A fuel that is not followed yet shows "not followed yet" and is added when you come back to the list |
| Energy meters (Gas meter for gas, Water meter for water) | The import, export and whole-home sensors, the start of history and the largest rise a meter can show. **Fill history now** reads the meters' statistics and fills the half hours nothing was booked for when you save. It is the same as the `backfill` action |
| Battery | The battery's discharge and charge meters, charge level, size and wear. Electricity only |
| Tariff store | Read the store again, or delete the saved files. Both happen when you save |

| Option | Meaning |
| --- | --- |
| Window length | Minutes in the cheapest and dearest windows, 30 to 720 in steps of 30 (default 120) |
| Energy imported, exported, used by the home, taken out of the battery | Sensors in kWh that only ever rise. The import meter switches the bill on |
| Battery charge, size and wear per kWh | Used with the home meter to value the energy the battery holds |
| Connected load (kW) | Only for a tariff that charges per kW of connected (sanctioned) load, as some in India do. Find it on your bill or supply agreement. Without it that tariff shows prices but no bill, and its bill service reports that the load is missing |
| Largest rise a meter can show (kW) | The most power your home could draw, default 100. A meter reading that rises faster than this is left out of the bill and raises a repair issue. A meter reset, or a meter that comes back after being unavailable, is left out without a repair |
| Start of history | Optional. The first day to fill from your meters' hourly statistics when the plan starts. Leave empty for the last year. Saving the options runs the fill again |
| Day of the month a bill starts, months in one bill, a month a bill starts in | Line the bill up with your supplier's. Empty follows the tariff |

Two tick boxes on the Tariff store page act once and are not saved: **Read the tariff store again now** and
**Delete the saved tariff files first**. See [how the tariffs are kept current](tariff-store.md).

## Selling price

Where the store holds export tariffs for your country, **Electricity tariff** in Configure has a **Selling price** page. Choose what you are paid for the power you send to the grid. Left empty, the plan's own export price applies.

**Contract started** is the day your agreement to sell began, which is often not the day you joined your supplier. It is only needed where the price changes with the age of the contract, for example 20 a kWh for four years and 7 after that. Without it, the first price is used. Following such a change needs a tariff library that holds it, which this version does not require yet.

The page is not offered for your own rates, which have their own export price, or for a plan made of a network and a supply part.

## Bill dates

In the integration's options you can set the day of the month a bill starts (1 to 28) and how many
months one bill covers (1, 2, 3, 4, 6 or 12). For a bill longer than a month, also give a month a
bill starts in, so the periods line up with your supplier's: a two-month bill that starts on
16 February has start day 16 and start month 2. Anything left empty follows the tariff, and a day
count is not offered because suppliers bill by calendar month. The bill so far and the saving this
bill period both use these dates.

## Discounts that end

Some plans give a discount for a set time, such as 10% off the energy for 12 months. On the same page
as the bill dates, give **Signed up on**, the day you signed up, and pick **What you have or do**
(paying by direct debit, taking the bill by email and so on). A discount that lasts a set number of
months then ends that long after your sign-up day, and the price sensors change to the standard rate
on that day. A discount that needs something you did not pick is priced as if you had no discount, so
the price is never lower than you can get. With no sign-up day, no discount ends. For your own rates,
**Months the discount lasts** sets how long the discount you typed lasts, and 0 means it never ends.
The **Next tariff change** sensor shows the day the discount ends and the prices before and after it, and the **Import price** sensor gains `discount_ends` and `standard_price` while the discount runs. Fourteen days before the end, a repair says when it ends and what the price will be, so you can look for a cheaper plan. It clears on its own after the day.

## Your own rates

When your plan is not in the store, choose **Type in my own rates** at setup, or in Reconfigure.
First pick the shape closest to your tariff: a flat rate, day and night (night 23:00 to 08:00), peak
and off-peak (peak 17:00 to 19:00), a cheap midday (11:00 to 15:00) or a cheap overnight window
(02:00 to 06:00), or start from nothing. The shape only fills in the rate names and hours. You type
the prices, and can add more timed rates afterwards.
The form starts from the country you chose and the VAT rate in force there today, read from the
store, which you can change. Prices are in the currency Home Assistant is set to (**Settings,
System, General**), and each shows its unit, such as `EUR/kWh`. There is no currency setting: if
you change the currency in Home Assistant, typed prices are read in the new one without
conversion.
Enter the main unit rate, export rate, standing charge per day, monthly levy, discount on energy,
VAT, whether your prices already include VAT, and the day of the month a bill starts (1 to 28). Then
add any timed rates, such as a night rate, with their hours. Where timed rates overlap, the
cheapest applies. Rates are entered as they appear on your bill, before VAT unless you say the
prices include it. They are kept in your own Home Assistant and are never sent to the store.
Public holidays are not applied. Changing the rates means reconfiguring again.

## Your own utility

For something the store does not hold, such as LPG from a tank, heating oil or water, choose
**Your own utility** at setup, or **Add a custom utility** on the integration's page. You can add
several, each with its own name.

| Page | What it asks |
|---|---|
| Your own utility | A name, what one price is for (kWh, cubic metres, litres, kilograms or items counted) and an optional icon. The unit cannot be changed later |
| Prices | The price of one unit, a standing charge, a monthly charge, tax and the day a bill starts. Prices are in the currency Home Assistant is set to |
| Timed rates | Optional rates for part of the day |
| How much is used | A usage sensor, a typical use for each day, month or year, or both. One of the two is needed |

Change a utility with **Change this utility** on its row. Its entities and their IDs stay. The
usage sensor only rises as the utility is used, and measures what the price is for: for volume, a
sensor in m³ or L, and for weight, g, kg or t. With it the utility has a bill so far, the amount
used and the last bill. It has no plan ranking, cost rate or Energy dashboard cost statistics.
With a typical use and no meter, the utility has an **Estimated bill** sensor instead. The `find_window`, `get_prices` and `bill_summary`
actions take `service: custom`, with `utility` naming which one when you have several.

### Price changes over time

A price change carries the day it starts, so earlier days keep the price in force then. Open
**Change this utility** and choose **Prices over time**. It shows the price in force now, the next
change and how many of the 100 changes a utility can hold are used.

- **Add a price change** takes a start day and the prices, which start from the latest ones. A
  change can start in the past, today or the future, and can sit between two others. Each change is
  a complete set of prices that applies until the next one starts.
- **Edit a price change** picks one from a list. Change its start day or prices, or switch on
  **Remove this price change**. The first prices, which apply since the beginning, are edited
  from **Name, prices and usage**.
- A day can hold only one change.
- A change up to today rebuilds the Import price and Export price statistics, the cost statistics
  and the bill from its first affected day, at once. The check page says how many days. A future
  change rebuilds nothing and starts on its day. Nothing reloads.

To change the timed rates of a change, switch on **Change the timed rates of this price change** on its page. A menu then lists them, and offers to add one or remove them all, before the check page.

At setup, the **Timed rates** menu also offers **Add a later price change**.

An automation can do the same with three actions. Each takes the integration as `config_entry_id`
and the name in `utility`, and refuses a plan followed from the store.

```yaml
action: utility_tariffs.set_rates
data:
  utility: LPG tank
  from: "2026-12-20"   # defaults to today
  base_rate: 1.10      # only what changes; the rest is copied from the prices in force that day
  replace: false       # true to overwrite a change that already starts on that day
  periods:             # optional: replaces the timed rates of this change
    - name: Night
      rate: 0.40
      start: "23:00:00"
      end: "08:00:00"
      days: [sat, sun]   # optional, every day when left out
      holidays: normal   # optional: normal, weekend or sunday
```

`set_rates` accepts `base_rate_name`, `base_rate`, `export_rate`, `standing_charge`, `levy`,
`vat_rate`, `vat_included` and `periods`. Without `periods` a new change copies the timed rates in force that day, and an empty list clears them. A timed rate that starts and ends at the same time is refused. `remove_rates` takes `from` and removes the change that starts on
that day. `get_rates` answers with `rates` (the first prices with `from` empty, then each change,
earliest first), `in_force` and `maximum`. `set_rates` and `remove_rates` answer with `rebuilt`,
`first_day` and `hours_written`.

## Water

A water tariff is added like gas: choose **Water** at setup, or **Water tariff** in Configure. The
meter is a sensor in m³ or litres that only rises. Prices are per m³.

Some suppliers bill every two months or longer and price the steps over that span. Set **Months in
one bill** and **A month a bill starts in** on the Bills page so your bills line up with theirs. For
example, two months starting in February gives bills for February and March, April and May, and so
on.

A home cannot choose its water supplier, so water has no plan ranking or saving against other plans.

## A typical use for gas or water

With no gas or water meter, give a typical use on the Gas meter or Water meter page. The **Estimated bill** sensor then
says what this bill period would cost. The use is spread evenly over the period, so it is an
estimate, marked by its `estimate` attribute. A tariff that needs a connected load, a measured
peak or published prices has no figure, and the `cannot_estimate` attribute says why. With a
meter, the real bill replaces the estimate.

## Changing plan

Open the integration, choose the three dots, then **Reconfigure** (or use the Electricity tariff or
Gas tariff page in Configure), and pick another country, supplier, plan or area. The sensors keep their entity IDs, history and place in the Energy
dashboard and your automations, and the saved energy history is priced again under the new plan.
## One integration, a tariff for each service

Utility Tariffs is one integration entry. Under it sit the tariffs you follow: an **Electricity
tariff**, a **Gas tariff** and a **Water tariff**, each with its own device. The device row shows the supplier and plan.
Add another service from Configure. Removing a tariff from the integration page removes its
device, sensors and saved history. One tariff of each service is followed.

The electricity device is always called Electricity tariff and the gas device Gas tariff, whatever
the plan, so new sensors read `sensor.electricity_tariff_import_price` or
`sensor.gas_tariff_import_price`. An install that was set up before 1.5.0b6 keeps the entity IDs it
already has, such as `sensor.utility_tariff_import_price`. Installs from before the single entry
keep their entity IDs, history and saved energy history: the first start moves each existing tariff
under the one entry.

Actions such as `find_window` take the integration's entry and an optional `service` (`electricity`
by default, or `gas`) that says which tariff to use.
