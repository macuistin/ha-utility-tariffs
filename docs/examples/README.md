# Example dashboard: the bill on one page, with a page behind each figure

[`bill-dashboard.yaml`](bill-dashboard.yaml) is a dashboard you can paste in. Its front page
shows the bill so far with where it is heading, what the home costs at this moment with today's
prices as a strip, and five tiles. Each heading and tile opens a page of its own.

![The front page on a wide screen](../images/bill-dashboard.png)

| Page | What it shows |
| --- | --- |
| This bill | The bill so far against the last bill, line by line, and a chart of each day |
| Save money | Ways to pay less found in the last four weeks, the biggest first, and what is already right |
| Savings | What solar and the battery saved, as steps from the bill without them to the bill paid, and each day's saving |
| Best time | Today's prices round a clock, the cheapest hours, and what a load costs now and at the cheapest price |
| Tariff history | Each rate over time, the next price change and each change the store holds |
| Efficiency | What each kWh used really cost, where the home's energy came from, the load that is always on, and when the grid costs most |
| Plan | Your plan ranked against the others |

![The Save money, Savings, Best time, Tariff history and Efficiency pages](../images/bill-dashboard-pages.png)

On a phone each page stacks into one column:

<p align="center">
  <img src="../images/bill-dashboard-phone.png" alt="The front page on a phone" width="300">
</p>

The pictures use sample meter readings priced on a published plan.

It needs one Marketplace card, [`apexcharts-card`](https://github.com/RomRider/apexcharts-card), for the
daily chart on the This bill page. Every other card is a standard one. The rings, bars and charts
are pictures the markdown card draws from the sensors, so nothing else needs installing. Without
`apexcharts-card` that one card shows an error and the rest still works.

A page that needs more history says so. **Save money** and most of **Efficiency** need a week of
recorded energy. Nothing is estimated before that.

## Add it with no setup

Make a new dashboard (Settings, Dashboards, Add dashboard) and choose **Utility Tariffs** under
Community dashboards. Or make a blank dashboard, open its raw configuration editor and use this:

```yaml
strategy:
  type: custom:utility-tariffs
```

The integration builds the dashboard each time it opens, with the entity ids your install really
has, so a renamed device or entity still works and nothing is pasted. It shows the first
electricity tariff. If the page says the strategy timed out, reload it once. To change the cards,
paste the YAML below instead.

## Paste it instead


1. Open your dashboard, choose **Edit**, then the three dots, then **Raw configuration editor**.
2. Replace the whole contents with this file. To keep your other views, paste every item under `views:` after your own. The pages open each other by their `path`, so keep the paths as they are.
3. The entity ids use `electricity_tariff`, the name a new tariff's device gets. If you renamed the device, replace `electricity_tariff` in each entity id with its name.

Set an import meter in the options first. The saving needs a house consumption meter too.

## What it reads

| Card | Entities and attributes it reads |
| --- | --- |
| This bill: spend so far, the day of the period, the projection and the move against the last bill | **Bill so far** (`days_priced`, `days_in_period`, `projected_bill`) and **Last bill** |
| Ways to save | **Possible saving a month** and its `ways` attribute, **Cheapest plan saving**, **Plan rank** and **Cheap electricity used this bill period** |
| Right now and Best time | **Cost rate**, **Import price** (`raw_today`, `raw_tomorrow`), **Import rate band**, **Next import price**, **Next price change**, **Cheapest window start** and **end** |
| Savings: the steps, the tiles and each day | **Savings this bill period** (`bill_without_system`, `bill_so_far`, `daily`, `lines`), **Savings share**, **Battery savings**, **Solar savings** and **Export credit this bill period** |
| Tariff history | **Tariff price changes** (`revisions`, `changes`) and **Next tariff change** |
| Efficiency | **Cost per unit used this bill period** (`sources`, `daily_kwh`, `daily_use`, `always_on_w`, `always_on_cost`, `week`, `dearest_hour`) |
| Cheapest plans, each a bar on the scale of the dearest | **Plan rank** (`top_plans`, `plans_compared`, `period_start`, `period_end`) and **Cheapest plan saving** |

Gas has its own bill and plan sensors under the gas subentry. Copy the views and use those entity ids.

## Reading the attributes

The line table and the daily chart reads attributes that hold lists. A line with `included: true`
is a tax already inside the prices, so the table leaves it out of the rows and the total and
shows it underneath. A day with no recorded house load is left out of the chart. See the
[features page](../features.md) for what each attribute holds.

Without a house consumption meter there is no **Savings this bill period**, so the Savings and
Efficiency pages show a message. **Bill so far** has a `lines` attribute with `paid` only.
