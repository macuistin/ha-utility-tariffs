# Configuration

## Options

The last page of setup asks for the meters and bill dates below, with the meters from your Energy
dashboard suggested. Leave it empty to show prices only. The same fields are in the options.

Open the integration, choose the three dots, then **Configure**. The first page has a row for each
tariff you follow, saying its plan, and a row to add each service you do not follow yet. Open a
tariff and you get **Plan**, **Bills** and **Meters**, and **Energy dashboard** for electricity, gas
and water.
Change a page and choose **Save and go back** to return to where you opened it from, and **Back**
on a menu to go up one. Going back saves the change and reloads the integration once. Choose
**Done** to close Configure.

| Where | What is on it |
| --- | --- |
| Electricity, Gas, Water, Heating | The tariff's own page: Plan, Bills and Meters. A service not followed yet shows as **Add electricity**, **Add gas**, **Add water** or, where it is offered, **Add heating**, and is added with the same pages as setup |
| Plan | **Choose a different plan** with the same pages as setup: country, supplier and plan, area, or your own rates. A Bills page follows. Also here: **Edit my rates** for your own rates, the **Selling price** where the store holds export tariffs, and **Cheap and dear windows** for the window length and cheap rule. The sensors keep their entity IDs and history |
| Bills | The day a bill starts, how long it runs and, for electricity and heating, the connected load |
| Meters | For electricity a short menu: **Energy meters** (the import, export and whole-home sensors, the start of history and the largest rise a meter can show), **Battery** (its discharge and charge meters, charge level, size and wear) and **Payback** (what the solar system and the battery cost and the day each was installed). Gas and water have one meter page. **Fill history now** reads the meters' statistics and fills the half hours nothing was booked for when you save. It is the same as the `backfill` action |
| Energy dashboard | What the Energy dashboard would take from this tariff, and **Update the Energy dashboard** to save it. See [the Energy dashboard](energy-dashboard.md) |
| Get the latest prices | The Tariff store page: read the store again, or delete the saved files. Both happen when you save |

| Option | Meaning |
| --- | --- |
| Window length | Minutes in the cheapest and dearest windows, 30 to 720 in steps of 30 (default 120) |
| Energy imported, exported, used by the home, taken out of the battery | Sensors in kWh that only ever rise. The import meter switches the bill on |
| Imported energy, exported energy, from a history with no sensor | For a utility whose integration makes no sensor, such as Opower. Choose this or the sensor for a meter, not both. Gas and water have the import one. See [a meter with no sensor](features.md#a-meter-with-no-sensor) |
| Battery charge, size and wear per kWh | Used with the home meter to value the energy the battery holds |
| Cost of the solar system, cost of the battery, and the day each was installed | Optional. For the [payback date](features.md#when-solar-and-a-battery-pay-for-themselves). A cost needs its day and a day needs its cost |
| Connected load (kW) | Only for a tariff that charges per kW of connected (sanctioned) load, as some electricity tariffs in India and some district heating tariffs do. Find it on your bill or supply agreement. Without it that tariff shows prices but no bill, and its bill service reports that the load is missing |
| Largest rise a meter can show (kW) | The most power your home could draw, default 100. A meter reading that rises faster than this is left out of the bill and raises a repair issue. A meter reset, or a meter that comes back after being unavailable, is left out without a repair |
| Monthly peak measured by the meter | Optional, and only on a plan that charges for the average of several months' peaks. A power sensor of your meter with its highest quarter hour of the month so far. See [Peak demand](features.md#charges-on-the-average-of-12-months) |
| Start of history | Optional. The first day to fill from your meters' hourly statistics when the plan starts. Leave empty for the last year. Saving the options runs the fill again |
| Day of the month a bill starts, months in one bill, a month a bill starts in | Line the bill up with your supplier's. Empty follows the tariff |
| Days in one bill, first day of one of those bills | Only for a supplier that counts days, such as a bill every 28 days. See [bill dates](#bill-dates) |

Two tick boxes on the Tariff store page act once and are not saved: **Read the tariff store again now** and
**Delete the saved tariff files first**. See [how the tariffs are kept current](tariff-store.md).

## Selling price

Where the store holds export tariffs for your country, **Electricity > Plan** in Configure has a **Selling price** page. Choose what you are paid for the power you send to the grid. Left empty, the plan's own export price applies.

**Contract started** is the day your agreement to sell began, which is often not the day you joined your supplier. It is only needed where the price changes with the age of the contract, for example 20 a kWh for four years and 7 after that. Without it, the first price is used.

The page is not offered for your own rates, which have their own export price, or for a plan made of a network and a supply part.

## Bill dates

In the integration's options you can set the day of the month a bill starts (1 to 28) and how many
months one bill covers (1, 2, 3, 4, 6 or 12). For a bill longer than a month, also give a month a
bill starts in, so the periods line up with your supplier's: a two-month bill that starts on
16 February has start day 16 and start month 2. Anything left empty follows the tariff.

Some suppliers count days, such as a bill every 28 days. Give **Days in one bill** (20 to 366) and
**First day of one of those bills**. Any one bill will do, because the others are counted from it.
These two replace the day of the month and the months. They are on the Bills page in Configure, not
on the pages of the first setup.

The bill so far, the last bill, the savings and the plans compared all use these dates.

### Bills that end early or late

The settings above are an estimate. When a bill ends on another day, open **Bills** on the dashboard,
find **Your bill dates** and tap the bill. Give its last day, and its total if you want to compare it.
The dashboard shows what your meter makes of those days before you save.

- That bill, the one after it and the forecast are worked out again from the history you already hold.
- The bills you did not correct are still estimated. With no start day chosen, the first last day you
  save sets the usual day.
- **Go back to the estimate** forgets a last day you saved.
- Once you have corrected a bill, the dashboard asks for the last day of each new one. It stops asking
  when you leave two bills in a row uncorrected.
- Only an administrator can change a date on the dashboard.

A home with fixed dates needs none of this. The actions `set_bill_end` and `remove_bill_end` do the
same from an automation, such as one that reads the bill's email. They also work for a custom utility.

## Discounts that end

Some plans give a discount for a set time, such as 10% off the energy for 12 months. On the same page
as the bill dates, give **Signed up on**, the day you signed up, and pick **What you have or do**
(paying by direct debit, taking the bill by email and so on). A discount that lasts a set number of
months then ends that long after your sign-up day, and the price sensors change to the standard rate
on that day. A discount that needs something you did not pick is priced as if you had no discount, so
the price is never lower than you can get. With no sign-up day, no discount ends. For your own rates,
**Months the discount lasts** sets how long the discount you typed lasts, and 0 means it never ends.
The **Next tariff change** sensor shows the day the discount ends and the prices before and after it, and the **Import price** sensor gains `discount_ends` and `standard_price` while the discount runs. Fourteen days before the end, a repair says when it ends and what the price will be, so you can look for a cheaper plan. It clears on its own after the day.

## When your contract ends

If your contract has an end date, give it as **Contract ends on**, on the same page as the bill dates.
Use the last day the contract covers. **Remind me this many days before** sets how early the reminder
comes, from 1 to 180 days. It is 30 when left empty. Set it longer than the notice your supplier asks
for, such as 45 days for a notice of one month.

The **Contract end** sensor then shows the day, with `days_left` and `remind_on` as attributes for an
automation. From the reminder day a repair says when the contract ends. Once the day has passed,
another says your prices may have changed. Both go when you change or clear the date. No price, bill
or plan comparison reads it.

## Your own rates

When your plan is not in the store, choose **Type in my own rates** at setup, or in Reconfigure.
First pick the shape closest to your tariff: a flat rate, day and night (night 23:00 to 08:00), peak
and off-peak (peak 17:00 to 19:00), a cheap midday (11:00 to 15:00) or a cheap overnight window
(02:00 to 06:00), or start from nothing. The shape only fills in the rate names and hours. You type
the prices, change the hours if yours differ, and can add more timed rates afterwards. Each rate
needs its own name.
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
Public holidays are not applied.

If you are paid a different price for export at certain hours, enter the price for the rest of the
day as the export rate. Then choose **Timed export prices** in the **Timed rates** menu and add each
of the others with its hours. For example 0.01 as the export rate and 0.05 from 16:00 to 21:00. Where
two overlap, the highest applies.

A plan that is closed to new customers is often published nowhere, so the store cannot hold it. Your
own rates are the way to follow one.

To change the rates, open **Configure**, choose the tariff, then **Plan** and **Edit my rates**, or use
Reconfigure. The form starts from the rates you have. The timed rates are listed, and each can be
changed or removed. When a price changes you are asked for the first day of the new rates, today or earlier: days before it keep the old ones. Turn on
**These correct a mistake** to use the new rates for every day instead.

## Your own utility

For something the store does not hold, such as LPG from a tank, heating oil or water, choose
**Your own utility** at setup, or **Add a custom utility** on the integration's page. You can add
several, each with its own name.

| Page | What it asks |
|---|---|
| Your own utility | A name, what one price is for (kWh, cubic metres, litres, kilograms or items counted) and an optional icon. The unit cannot be changed later |
| Prices | The price of one unit, a standing charge, a monthly charge, tax and the day a bill starts. Prices are in the currency Home Assistant is set to |
| Timed rates | Optional rates for part of the day, or optional price steps for a price that changes with how much is used in a bill |
| How much is used | A usage sensor, a typical use for each day, month or year, or both. One of the two is needed |

Change a utility with **Change this utility** on its row. Its entities and their IDs stay. The
usage sensor only rises as the utility is used, and measures what the price is for: for volume, a
sensor in m³ or L, and for weight, g, kg or t. With it the utility has a bill so far, the amount
used and the last bill. It has no plan ranking, cost rate or Energy dashboard cost statistics.
With a typical use and no meter, the utility has an **Estimated bill** sensor instead. The `find_window`, `get_prices` and `bill_summary`
actions take `service: custom`, with `utility` naming which one when you have several.

### Price steps

Some suppliers change the price with how much you use in a bill, such as one price for the first
8 m³ and a lower one after that. The **Timed rates** menu offers **Add a price step** for this. A
step says how much is used in the bill before it starts, and the price of one unit from there.
The price on the Prices page covers what is used before the first step.

- The amounts are in the unit of the utility and the prices are for one of that unit, so a step
  has no unit of its own.
- The count starts again with each bill, on the day a bill starts.
- A utility has timed rates or price steps, not both. The menu offers only the kind it has, and
  **Remove the price steps** or **Remove the timed rates** brings the other back.
- With a usage sensor, the price sensor shows the price of the next unit, and its `tier`
  attributes say which step the bill has reached.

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

**Change the price steps of this price change** does the same for its price steps. Each change carries its own steps, which start from the latest ones, as its prices do. A new base price on the page becomes the price before the first step. If the price changes part way through a bill, the count of the steps starts again from that day.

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

Price steps go in `tiers` instead of `periods`, the lowest first. Each row has a `rate` and,
except the last, `upto`: how much is used in the bill before the next row starts.

```yaml
action: utility_tariffs.set_rates
data:
  utility: LPG tank
  tiers:
    - rate: 1.20       # becomes the base rate
      upto: 8
    - rate: 1.00
```

`set_rates` accepts `base_rate_name`, `base_rate`, `export_rate`, `standing_charge`, `levy`,
`vat_rate`, `vat_included`, `periods` and `tiers`. Without `periods` a new change copies the timed rates in force that day, and an empty list clears them. `tiers` works the same way, and a `base_rate` given without `tiers` moves the first row's rate. Rows whose `upto` does not rise, a last row with `upto`, and `tiers` with timed rates are refused. A timed rate that starts and ends at the same time is refused. `remove_rates` takes `from` and removes the change that starts on
that day. `get_rates` answers with `rates` (the first prices with `from` empty, then each change,
earliest first), `in_force` and `maximum`. `set_rates` and `remove_rates` answer with `rebuilt`,
`first_day` and `hours_written`.

## Water

A water tariff is added like gas: choose **Water** at setup, or **Add water** in Configure. The
meter is a sensor in m³ or litres that only rises. Prices are per m³.

Some suppliers bill every two months or longer and price the steps over that span. Set **Months in
one bill** and **A month a bill starts in** on the Bills page so your bills line up with theirs. For
example, two months starting in February gives bills for February and March, April and May, and so
on.

A home cannot choose its water supplier, so water has no plan ranking or saving against other plans.

## District heating

**Heating** is offered at setup, and as **Add heating** in Configure. Pick the country of your heat
network from the ones the store has district heating plans for. If yours is not there, add your heat
as a utility of your own, priced per kWh.

Pick your heat supplier and then your network. The meter is an energy sensor, such as in kWh, MWh or
GJ, that only rises. A home cannot choose its heat network, so heating has no plan ranking.

Some published prices are the most a supplier may charge, and the plan's name says so.

## A gas meter that counts volume

Gas prices are shown per kWh, also where your supplier charges by volume or per MJ. With the energy in 1 m³ filled in, the **Gas price per m³** sensor gives the price of a cubic metre too. If your gas meter counts m³, ft³ or CCF, choose it on the Gas
meter page and say how much energy is in 1 m³ of gas. There are two ways, so use the one your bill gives:

- **Energy in 1 m³ of gas**, in kWh. Divide the kWh on a bill by the m³ it charged for, for example 1100 kWh for 100 m³ is 11.
- **Heating value** in MJ, and **Pressure or correction factor** if the bill has one. For example 36 MJ and a factor of 1.1 is
  36 × 1.1 ÷ 3.6 = 11 kWh. Bills also call them HV or calorific value, and PCF or volume correction.

Fill in one of the two. If you change both on the same page, the heating value counts.

The figure changes a little from bill to bill. When a bill arrives, type its figures and, in **This energy starts on**, the first day of
that bill. The use since that day is counted again, up to the day of the next figure you gave. Leave the day empty and a changed figure starts today. The first figure
you give is for every day. To correct one, give its day again with the right figure. Clearing the energy and the heating value forgets every figure.

Japanese city gas bills show only m³: the Japanese plans in the store are converted at 12.5, so use 12.5 and a price per m³ is the price shown per
kWh times 12.5. A typical use is typed in kWh, so multiply the m³ by the same figure.

## Units of typed-in rates

Own gas rates are per kWh, MJ or m³, as you choose on the template page. Rates per MJ are typed and edited per MJ. The sensors show them per
kWh, which is 3.6 times the price per MJ. A meter that counts volume needs the figures above for a price per kWh or MJ, and none for a price per
m³. Own water rates are per m³. A utility
of your own is per kWh, m³, litre, kilogram or item counted. For another unit, such as a therm or a
gallon, choose **Items counted** and use a sensor that counts that unit.

Meters may count in ft³, CCF or gallons for a price per m³ or litre, and in MJ or GJ for a price per
kWh. They are converted as they are read.

## A typical use for gas or water

With no gas or water meter, give a typical use on the Gas meter or Water meter page. The **Estimated bill** sensor then
says what this bill period would cost. The use is spread evenly over the period, so it is an
estimate, marked by its `estimate` attribute. A tariff that needs a connected load, a measured
peak or published prices has no figure, and the `cannot_estimate` attribute says why. With a
meter, the real bill replaces the estimate.

## Changing plan

Open the integration, choose the three dots, then **Reconfigure** (or open the tariff in Configure
and choose **Plan**), and pick another country, supplier, plan or area. The sensors keep their entity IDs, history and place in the Energy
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
