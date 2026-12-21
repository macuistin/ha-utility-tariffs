# Utility Tariffs

### Know what your energy bill will be before it arrives. In 80 countries, on your supplier's real tariff, or your own.

**English** · [Deutsch](README.de.md) · [Español](README.es.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/utility_tariffs/brand/dark_logo.png">
  <img src="custom_components/utility_tariffs/brand/logo.png" alt="Utility Tariffs logo" width="238">
</picture>

[![Marketplace][hacs-badge]](https://github.com/hacs/integration)
![Installs][analytics-badge]
[![Release][release-badge]](https://github.com/macuistin/ha-utility-tariffs/releases)
[![Commit activity][commits-badge]](https://github.com/macuistin/ha-utility-tariffs/commits/main)
[![Licence][licence-badge]](LICENSE)

[hacs-badge]: https://img.shields.io/badge/Marketplace-Default-41BDF5.svg
[analytics-badge]: https://img.shields.io/badge/dynamic/json?color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.utility_tariffs.total
[release-badge]: https://img.shields.io/github/v/release/macuistin/ha-utility-tariffs
[commits-badge]: https://img.shields.io/github/commit-activity/y/macuistin/ha-utility-tariffs
[licence-badge]: https://img.shields.io/github/license/macuistin/ha-utility-tariffs

- **Your bill so far, as your supplier will print it:** standing charge, tiers and bands, day and
  night rates, levies, taxes, export credit and your bill dates.
- **Your real tariff in two minutes:** pick your country, supplier and plan from a maintained tariff
  store. Rates update themselves each night.
- **Are you on the right plan?** Your last bill is priced again under every other plan, and you see
  what the cheapest would have saved.
- **Dynamic tariffs, half hour by half hour:** a plan on a half-hourly price feed, such as Agile
  Octopus, is priced from the published prices. You get the cheapest window, a price rating and
  low and high price alerts, and tomorrow's prices as soon as they are published.
- **Your own tariff if yours is not listed:** type in your own rates, or add any utility priced per kWh, cubic
  metre, litre or kilogram, with price changes from the day you set.

**Install:** search for **Utility Tariffs** in the Marketplace (HACS). [Quick install](#quick-install) has the steps.

[hacs-button]: https://my.home-assistant.io/badges/hacs_repository.svg
[hacs-link]: https://my.home-assistant.io/redirect/hacs_repository/?owner=macuistin&repository=ha-utility-tariffs&category=integration
[add-button]: https://my.home-assistant.io/badges/config_flow_start.svg
[add-link]: https://my.home-assistant.io/redirect/config_flow_start/?domain=utility_tariffs

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/bill-dashboard-light.png">
  <img src="docs/images/bill-dashboard.png" alt="The bill dashboard: the bill so far, the price right now and a tile for each page" width="640">
</picture>

This is the [bill dashboard](#the-bill-dashboard) that comes with the integration. The pictures on
this page show sample meter readings priced on published tariffs.

## Why use it

- **It follows your real tariff.** Pick your country, supplier and plan from a maintained tariff
  store with plans in 80 countries. It holds the structure of the plan, not one flat
  price: standing charge, tiers, bands, levies and taxes.
- **It prices the whole bill.** Not a wholesale price: the price you pay, with your supplier's bill
  dates, so the bill so far matches the bill you will get.
- **You can define your own.** Type in a tariff the store does not hold, for electricity or gas, or
  add a utility of your own priced per kWh, cubic metre, litre, kilogram or item. Add price changes
  with the day each starts, and earlier days keep the price they had.
- **It keeps itself current.** Price changes are read from the store each night, so a new rate or
  tax does not wait for you to edit a number.
- **It needs no particular hardware.** Prices work on their own. For the bill, give it any energy
  sensor in kWh that only ever rises.

## The bill dashboard

Add a dashboard, choose **Utility Tariffs** under Community dashboards, and it is there. Nothing is
pasted and no card needs installing. There is a tab for each tariff you add, electricity or gas.
A tab shows the bill so far with where it is heading, the price right now, and a tile for each page
behind it. The pages below are the electricity ones; the gas tab has those that apply to gas.

| Page | What it answers |
| --- | --- |
| This bill | What has each line of the bill cost, where is it heading, and how does it compare with the last bill, day by day and bill by bill? |
| Save money | What could I do to pay less, and what is each change worth a month? |
| Savings | What did solar and the battery take off the bill? |
| Best time | When is electricity cheapest today, and what does a wash or a charge cost now and then? |
| Tariff history | How have my rates changed, and when is the next change? |
| Efficiency | What does a unit really cost me, where did the energy come from, and what is always on? |
| Plan | Where does my plan stand, and what would my last bill have been on the next one? |

![The Save money, Savings, Best time, Tariff history and Efficiency pages](docs/images/bill-dashboard-pages.png)

<p align="center">
  <img src="docs/images/bill-dashboard-this-bill.png" alt="The This bill page, line by line, day by day and bill by bill, and the Plan page" width="640">
</p>

It follows a light or a dark theme, stacks into one column on a phone, and shows its words in
Danish, Dutch, English, French, German, Irish, Italian, Polish, Portuguese or Spanish, whichever Home
Assistant is set to. A page that needs a meter you have not set, or more history, says so. The
[dashboard page](docs/examples/README.md) has the detail and a copy you can paste and change.

![The same pages in a light theme](docs/images/bill-dashboard-pages-light.png)

## Are you on the right plan?

Each night your last whole bill is priced again under every other plan in your country and area,
from the energy your own meters recorded. **Plan rank** says where your plan stands and
**Cheapest plan saving** says what the cheapest would have saved.

<p align="center">
  <img src="docs/images/cheapest-plans.png" alt="The cheapest plans card: your plan ranked against the others, with the bill each would have given" width="420">
</p>

## Half-hourly prices

A plan on a half-hourly price feed, such as Agile Octopus, is priced from the published prices.
Tomorrow's prices appear when they are published, and nothing is guessed before that. The cheapest
and dearest windows, the price rating and the low and high price alerts work on any tariff.

![Today's half-hourly import price on a dynamic tariff, with the price now, its rating and the cheapest window](docs/images/dynamic-prices.png)

## Real costs in the Energy dashboard

The import and export price sensors work as the price entities of the Energy dashboard. With an
import meter set, the integration also writes cost and export credit statistics that include the
standing charge.

![The Energy dashboard with the import cost and the export credit from the tariff](docs/images/energy-dashboard-costs.png)

## What you get

| | |
| --- | --- |
| **Prices** | Import and export price now, rate band, next change, rating from very low to very high |
| **Dynamic tariffs** | Plans on a half-hourly price feed, such as Agile Octopus, are priced from the published prices, with a price spike sensor and the cheapest window |
| **Windows** | Cheapest and dearest stretch of a length you choose, and a `find_window` action for a load of a given power |
| **Forecast** | Prices known for the next 48 hours, upcoming revisions, low and high price alerts |
| **Bill** | The bill so far from your own meters, lined up with your supplier's bill dates, line by line, and an HTML bill summary |
| **Savings** | What solar and a battery saved this bill period |
| **Cheaper plans** | Your last bill re-priced under every other plan in your country and area |
| **Gas** | One gas plan beside your electricity plan, with its own price, bill and device |
| **Energy dashboard** | Price entities, and cost and compensation statistics with the standing charge in them |
| **Your own tariffs** | Flat, day and night, peak and timed rates typed in for a plan the store does not hold, and utilities of your own priced per kWh, cubic metre, litre, kilogram or item, each with its own dated price changes, bill and dashboard tab |
| **Works offline** | Tariffs and prices are held on disk, so sensors keep moving when the store cannot be reached |

<p align="center">
  <img src="docs/images/entities.png" alt="Some of the price, rate band and window sensors on the device page" width="360">
</p>

## Things you can do with it

Run a load in the cheapest window:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.electricity_tariff_cheapest_window_active
    to: "on"
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.dishwasher
```

Warn when the price is high:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.electricity_tariff_import_price_rating
    to:
      - high
      - very_high
actions:
  - action: notify.notify
    data:
      message: Electricity is dear right now.
```

More ideas:

- Charge a battery or a car on the cheap rate and hold it for the dear one.
- Send the bill summary at the end of each bill period with the `utility_tariffs.bill_summary` action.
- Check each month whether another plan would have cost less.

Your entity ids start with the name of your tariff's device. The [features page](docs/features.md)
has more.

## Quick install

1. In the Marketplace, search for **Utility Tariffs**, download it and restart Home
   Assistant.
2. Open Settings, Devices & services, Add integration, and choose **Utility Tariffs**.
3. Pick electricity or gas, then your country, supplier and plan, or type in your own rates.
4. Optional: choose your energy meters, for the bill, the savings and the plan ranking.

Shortcuts, if you prefer a button:

[![Open the repository in the Marketplace][hacs-button]][hacs-link]
[![Add the integration][add-button]][add-link]

<p align="center">
  <img src="docs/images/setup-4-plan.png" alt="The supplier and plan list during setup, with a search box" width="420">
</p>

Home Assistant needs internet access to read the tariff store. The [setup guide](docs/setup-guide.md)
shows every step.

## Coverage, and how to help

The store holds plans in 80 countries for electricity and about a dozen for gas, and it
is still growing. Coverage is uneven: some countries have every supplier, others one regulated
tariff. Sync jobs keep the rates current, but suppliers change their pages and a source can break.

**Electricity:** Albania, Andorra, Argentina, Armenia, Australia, Austria, Azerbaijan, Bahrain, Belgium, Bermuda, Bosnia & Herzegovina, Brazil, Bulgaria, Cameroon, Canada, Chile, Colombia, Croatia, Cyprus, Denmark, Dominican Republic, Ecuador, Estonia, Ethiopia, Finland, France, Georgia, Germany, Ghana, Greece, Hungary, Iceland, India, Ireland, Israel, Italy, Japan, Kenya, Kosovo, Latvia, Liechtenstein, Luxembourg, Malaysia, Malta, Mauritius, Moldova, Monaco, Montenegro, Namibia, North Macedonia, Norway, Oman, Pakistan, Peru, Philippines, Poland, Portugal, Romania, Rwanda, San Marino, Senegal, Serbia, Singapore, Slovakia, Slovenia, South Africa, South Korea, Spain, Sri Lanka, Switzerland, Taiwan, Tajikistan, Trinidad & Tobago, Türkiye, Uganda, United Kingdom, United States, Uruguay, Vietnam, Zambia.

**Gas:** Australia, Canada, Croatia, Denmark, Hong Kong SAR China, Ireland, Mexico, Poland, Portugal, Singapore, Spain, United Kingdom.

<a href="https://powercompare.org"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/powercompare-logo-dark.png"><img src="docs/images/powercompare-logo.png" alt="powercompare" height="32"></picture></a>

To see what is available before you install, browse the same data on
[powercompare.org](https://powercompare.org), a separate site, country by country.

**Is your supplier missing, or does a rate look wrong?** Please
[tell us](https://github.com/macuistin/ha-utility-tariffs/issues/new?template=tariff-source.md).
That report is the most useful help the project can get. Until your plan is there, type in your
own rates.

> **Note on the data.** The tariff data comes from a maintained tariff store. It is gathered by the methods
> that store uses, and each source has its own way of being read. Some sources will need updating over
> time and may change significantly. We will try to keep on top of as many as we can. The list is
> not exhaustive, because not every tariff is easy to gather. We will try to add more over time.
>
> **No manually entered tariffs in the store.** A tariff typed in by hand goes out of date without
> notice, so the store holds only tariffs that a source reads from a published page, file or feed.
> That is why this integration lets you type in your own rates for your own use. To ask for a
> supplier or to give feedback, [suggest a source](https://github.com/macuistin/ha-utility-tariffs/issues/new?template=tariff-source.md).

![How it works: the maintained tariff store and your optional energy meters feed Utility Tariffs, which gives prices, the bill and cheaper plans](docs/images/how-it-works.png)

## Documentation

| Page | Covers |
| --- | --- |
| [Installation](docs/installation.md) | Install, set up a plan, remove |
| [Setup guide](docs/setup-guide.md) | Step by step setup and reconfigure, with pictures |
| [Configuration](docs/configuration.md) | Options, bill dates, your own rates, changing plan |
| [Features](docs/features.md) | Bill so far, savings, cheaper plans, Energy dashboard, bill summary |
| [Energy dashboard](docs/energy-dashboard.md) | Which cost and compensation statistics to pick, and common mistakes |
| [Entities and actions](docs/entities.md) | Every sensor, the price forecast and the actions |
| [Voice and AI assistants](docs/voice.md) | Ask Assist about the bill, savings and cheapest plan |
| [Example dashboard](docs/examples/README.md) | The bill on one page with a page behind each figure, to paste in, using standard cards |
| [The tariff store](docs/tariff-store.md) | Where prices come from, how tariffs are kept current, the file format |
| [Privacy](docs/privacy.md) | What the integration sends when it reads the store, and what it never sends |
| [Troubleshooting](docs/troubleshooting.md) | Common problems, known limitations, reporting a bug |

## How it is built

I built a store of tariffs from around the world and update it every day. To use them I built my
own billing engine, which prices a bill the way a supplier does. This repository is the Home
Assistant part that puts the results in your home. When I saw the data I had collected, I put it on
[powercompare.org](https://powercompare.org) so that you can browse the same data there.

## Licence

MIT. See `LICENSE`.
