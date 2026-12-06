# The bill dashboard

The integration comes with a dashboard for the bill, with a tab for each tariff you have added.
A tab shows the bill so far with where it is heading, the price at this moment with today's prices
as a strip, and a tile for each page behind it. Each heading and tile opens a page of its own.

![The front page on a wide screen](../images/bill-dashboard.png)

## Add it with no setup

Make a new dashboard (Settings, Dashboards, Add dashboard) and choose **Utility Tariffs** under
Community dashboards. Or make a blank dashboard, open its raw configuration editor and use this:

```yaml
strategy:
  type: custom:utility-tariffs
```

The integration builds the dashboard each time it opens, with the entity ids your install really
has, so a renamed device or entity still works and nothing is pasted. It leaves out a tile whose
sensor the tariff does not have. If the page says the strategy timed out, reload it once. To change
the cards, paste the YAML below instead.

## A tab for each tariff

| Tariffs added | Tabs |
| --- | --- |
| Electricity | Electricity |
| Gas | Gas |
| Both | Electricity, then Gas |
| A utility of your own | A tab for each one, after the others, named and iconed as you set it |

A tab reads only its own tariff's sensors. A tariff whose plan the store no longer offers keeps its
tab, with what to do. After adding or removing a tariff, reload a dashboard that is already open.

Amounts are in the currency Home Assistant is set to. A plan from the store published in another
currency is shown in its own, not converted, and its tab says so.

The **Gas** tab has the price, the bill, **Save money**, **Tariff history**, **This bill** and
**Plan**. The bill and the plan pages need a gas meter in the options. It has no export, solar,
battery, efficiency or best time page.

The tab of a utility of your own (LPG, water, district heating) shows the bill so far, or the
estimate for a typical use when no meter is set, the price now in the unit you chose, such as
`SEK/L`, its rate band and the next change. It has no pages behind it, since it has no store plan to
compare. The pasteable copy is [custom-dashboard.yaml](custom-dashboard.yaml): paste it again for
each utility and give each copy its own `path`.

## The electricity pages

| Page | What it shows |
| --- | --- |
| This bill | **Line by line**: each line of the bill so far, what it is heading for, the same line of the last bill and the change. **Day by day**: every day of the period as a bar split by rate, with the same day of the last bill marked and the days to come at the recent pace. **Bill by bill**: each earlier bill the history holds, up to twelve, named by the day it closed, with its cost a day and the running bill last. After a change of plan, both plans and what the change has saved |
| Save money | Ways to pay less found in the last four weeks, the biggest first, each with what it is worth a month, and what is already right |
| Savings | What solar and the battery saved, as steps from the bill without them to the bill paid, each day's saving, and the saving line by line |
| Best time | Today's prices round a clock, the cheapest hours as clock times, and what a load costs now and at the cheapest price |
| Tariff history | Each rate over time, the next price change and each change the store holds |
| Efficiency | What each kWh used really cost, where the home's energy came from, the load that is always on hour by hour, and the grid spend by weekday and hour |
| Plan | Where your plan stands among the others, in words, and your last bill line by line on the cheapest other plan |

![The Save money, Savings, Best time, Tariff history and Efficiency pages](../images/bill-dashboard-pages.png)

<p align="center">
  <img src="../images/bill-dashboard-this-bill.png" alt="The This bill and Plan pages" width="640">
</p>

## Themes, phones and languages

The dashboard follows a light or a dark theme. The rings, bars and tables are pictures, and a
picture cannot follow a theme change on its own, so reload the page once after you change theme.

![The front page, This bill, Savings, Efficiency and Plan in a light theme](../images/bill-dashboard-pages-light.png)

On a phone each page stacks into one column:

<p align="center">
  <img src="../images/bill-dashboard-phone.png" alt="The front page on a phone" width="300">
</p>

Its words follow the language Home Assistant is set to: Danish, Dutch, English, French, German,
Irish, Italian, Polish, Portuguese or Spanish. Dates, the lines of a bill and plan names stay as they are.
The translations were not written by native speakers, so tell us about a wrong or clumsy one.

The pictures use sample meter readings priced on a published plan.

Every card is a standard one. The rings, bars and charts are pictures the markdown card draws from
the sensors, so nothing needs installing.

A page that needs more history says so. **Save money** and most of **Efficiency** need a week of
recorded energy. Nothing is estimated before that.

## Paste it instead


A pasted copy does not change when you add or remove a tariff. The gas tab is in
[gas-dashboard.yaml](gas-dashboard.yaml): add its views after the electricity ones, or paste it alone.

1. Open your dashboard, choose **Edit**, then the three dots, then **Raw configuration editor**.
2. Replace the whole contents with this file. To keep your other views, paste every item under `views:` after your own. The pages open each other by their `path`, so keep the paths as they are.
3. The entity ids use `electricity_tariff`, the name a new tariff's device gets. If you renamed the device, replace `electricity_tariff` in each entity id with its name.

Set an import meter in the options first. The saving needs a house consumption meter too.

## What it reads

| Page | Entities and attributes it reads |
| --- | --- |
| Front page | **Bill so far** (`days_priced`, `days_in_period`, `projected_bill`), **Last bill**, **Import price** (`raw_today`), **Cost rate**, **Possible saving a month**, **Savings this bill period**, **Cost per unit used this bill period**, **Plan rank** and **Tariff price changes** |
| This bill | **Bill so far** (`rows`, `days`, `plans`, `switch_saving`, `period_start`, `next_period_start`, `days_left`), **Last bill** (`days`, `plan`, `bills`, `bills_per_day`), **Import this bill period** and **Export credit this bill period** |
| Save money | **Possible saving a month** (`ways`), **Plan rank** and **Cheapest plan saving** |
| Savings | **Savings this bill period** (`bill_without_system`, `bill_so_far`, `daily`, `rows`), **Savings share**, **Battery savings**, **Solar savings** and **Export credit this bill period** |
| Best time | **Import price** (`raw_today`, `raw_tomorrow`), **Import rate band**, **Cheapest window start** and **end** |
| Tariff history | **Tariff price changes** (`revisions`, `changes`) and **Next tariff change** |
| Efficiency | **Cost per unit used this bill period** (`sources`, `daily_kwh`, `daily_use`, `always_on_w`, `always_on_cost`, `always_on_hours`, `spend`, `week`, `dear_week`) |
| Plan | **Plan rank** (`top_plans`, `plans_compared`, `plan_lines`, `period_start`, `period_end`) and **Cheapest plan saving** |

Gas has its own bill and plan sensors under the gas subentry. Copy the views and use those entity ids.

## Reading the attributes

The tables are drawn from attributes that hold rows already added up, such as `rows` on **Bill so
far** and on **Savings this bill period**, so a card of your own can show them as they are. See
the [features page](../features.md) for what each attribute holds.

Without a house consumption meter there is no **Savings this bill period**, so the Savings and
Efficiency pages show a message.
