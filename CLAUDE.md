# Utility Tariffs

Rules for AI assistants working in this repo. `AGENTS.md` is a symlink to this file. The detailed
rules are in `.claude/rules/`. Keep this file under 150 lines and put detail in a rule file.

## What this is

A Home Assistant custom integration, distributed through HACS, that gives the current tariff of
any supplier as entities: prices, rate bands, cheapest and dearest windows, and (with the
user's own energy sensors) the bill so far, savings, and the cheapest plan for the usage.
Electricity only to start. It is a separate integration from `macuistin/givenergy_inverter_manager`
and shares code with it.

## All tariff maths lives elsewhere

`macuistin/utility-tariffs` is the only source of tariff, price, window, ranking, savings and
billing code. It is installed as the package `utility_tariffs_lib` (`.tariff`, `.tariffranking`,
`.tariffstore`, `.timeutil`), limited in `manifest.json` `requirements` to a range of it on PyPI
(`utility-tariffs-lib>=X.Y.Z,<1.0`), because Home Assistant keeps one copy of a package for every
integration and two exact pins make each put its own version back. If the integration needs engine behaviour that is not there,
open an issue and a pull request in `macuistin/utility-tariffs` first, then move the floor. No local patch, even a temporary
one. To move the floor, change `X.Y.Z` in `manifest.json` and the `==X.Y.Z` line in
`requirements-test.txt` and `tests/requirements-floor.txt` together (`tests/test_library_pin.py`
checks they match). Home
Assistant glue (cache files, timers, repairs, storage, entities) is written here.

Device tracking is shared with the GivEnergy integration, so it also comes from packages of
`utility-tariffs`, each with its own range and floor: `utility_devices_lib` (the arithmetic) and
`utility_ha_lib` (the device list, grouping, readings, weather, the Energy dashboard's settings and
loading the dashboard script). `device_{costs,runs,types,advice,cars,groups,looks,weather,prefs}.py`
and `energy_prefs.py` only re-export them, adding what belongs to this integration. Change the
code in the library.

## Layout

| Path | Role |
| --- | --- |
| `custom_components/utility_tariffs/` | The integration: `config_flow.py` (country, supplier, plan, area), `coordinator.py` (the tariff and two days of prices, read nightly), `sensor.py`, `entity.py` |
| `custom_components/utility_tariffs/{__init__,lifecycle,stale_library}.py` | `lifecycle.py` sets the entry and its tariffs up. `__init__.py` only imports it. When the library in memory is older than the floor (another integration loaded it before the upgrade), that import fails and `stale_library.py` raises a repair asking for one more restart. `__init__.py`, `const.py` and `stale_library.py` never import the library |
| `custom_components/utility_tariffs/helper/` | Home Assistant glue meant to be shared with the GivEnergy integration: no domain or constants of its own, no tariff maths. Cache access first, then updater and slot storage |
| `custom_components/utility_tariffs/{meter,accountant,energy_store,bill,bill_sensor}.py` | The bill from the user's own meters: `meter.py` reads a rising kWh sensor into rises, `accountant.py` books them every minute into the slot history, `energy_store.py` saves it per entry, `bill.py` prices the period with `price_period`, `bill_sensor.py` shows it. Only when an import meter is set in the options. `savings.py` and `savings_sensor.py` add the saving from `utility_tariffs_lib.tariff`'s `definition_savings`, when a house meter is set too |
| `custom_components/utility_tariffs/energy_prefs.py` | The only file that reads or writes the Energy dashboard's settings. Home Assistant 2027.1 renamed them, and drops an update with an old name without an error, so ask `energy_prefs` and never `EnergyManager.data`. `fixed_cost_check.py` raises the notice when a fixed cost there repeats the standing charge in our cost |
| `custom_components/utility_tariffs/slot_length.py` | Whether use is kept by the half hour or the quarter hour (`use_slot_seconds`). One history holds days of both, so read `day.slot_seconds` or `day.slot_start(index)`, and take `day.by_slots_of(1800)` where half hours are enough. Never multiply an index by 1800. The marks of a backfill always count half hours |
| `custom_components/utility_tariffs/history_meter.py` | A meter that is only a statistic, with no sensor (Opower). It is kept in the same option as a sensor, told apart by the colon in its id. `EnergyAccountant.live` is false when one is set: every meter is then read from its statistics each hour, because a half hour booked live is never filled afterwards |
| `custom_components/utility_tariffs/{pair,pair_bands}.py` | A home on a network plan and a supply plan. `pair.py` adds the prices of the two plans slot by slot. `pair_bands.py` gives the bands of the plan or of both plans together, so anything that asks for a band or its price asks here and never `data.definition` alone |
| `custom_components/utility_tariffs/{peak,peak_sensor,peak_meter,device_peak}.py` | A charge on the highest power. `peak.py` asks the library, `peak_sensor.py` shows it. `peak_meter.py` keeps the meter's own peak of each month in the energy store and gives it to `coordinator.data.month_peaks`, which `plan_rules` passes to every bill. Nothing read in the first hour of a month counts, because the sensor can still show the old month |
| `custom_components/utility_tariffs/{payback,payback_sensor}.py` | The day solar and a battery have saved what they cost, from the last 365 days (`rolling.py`), worked out once a day in a worker thread |
| `custom_components/utility_tariffs/{plan_reader,plan_repairs}.py` | Lifted out of the coordinator. `plan_reader.py` reads what the store holds besides today's prices (plans followed before, earlier and later revisions, the country's status, a feed's published prices). `plan_repairs.py` raises and clears the repairs about the plan. The coordinator keeps the timers and puts `TariffData` together |
| `custom_components/utility_tariffs/{utility_steps,utility_flow,units,estimate,estimate_sensor}.py` | Custom utilities, each a subentry of type `custom`, so look a tariff up by subentry where there can be several. `estimate.py` and `estimate_sensor.py` price a typical use with the library's `estimate_period`, for gas and custom utilities with no meter |
| `custom_components/utility_tariffs/{gas_energy,typed_unit}.py` | `gas_energy.py` holds the kWh in a cubic metre of gas from each day (`gas_figures` in the options, with `kwh_per_m3` always the newest, for older versions). `EnergyStore.count_gas` counts the saved use again when a figure changes. `typed_unit.py` turns own gas rates typed per MJ into the kWh they are saved in, and back for the pages |
| `custom_components/utility_tariffs/priced.py` | The bill so far, the last bill, the saving and the price of the next kWh on a tier table (`import_price_now`) and the step reached (`tier_now`, `tier.py`), priced once for each refresh (`TariffCoordinator.once`). A sensor reads these and never calls `bill_so_far`, `saving_so_far` or the like itself |
| `custom_components/utility_tariffs/{plan_memory,bill_days}.py` | `plan_memory.py` holds the plans followed before the current one (`past_plans` in the subentry, written by the reconfigure flow's `switch_day` step) and says which plan prices a day. `bill_days.py` gives what each day added to a bill or a saving |
| `custom_components/utility_tariffs/{bill_period,bill_ends,bill_date_commands}.py` | `bill_period.py` turns the options into the start and end of a bill, so ask `bill_bounds` and never work out a date elsewhere. `bill_ends.py` keeps the last days the user gave (`bill_ends` in the subentry) and says when to ask for one. `bill_date_commands.py` holds the websocket commands of the dates card |
| `custom_components/utility_tariffs/{in_force,projection}.py` | `in_force.py` says which plan, at which prices, is in force on a day of a bill, for each plan of a pair. The days, the forecast, the saving and the bill check all ask it. `projection.py` is where the bill is heading |
| `custom_components/utility_tariffs/{insights,insight_sensor,dashboard,strategy}.py` | `insights.py` reads four weeks of half hours for the ways to pay less and how the home uses energy, `insight_sensor.py` shows them (ask `ways_to_save`, which adds `spare_load.py`: more connected load paid for than used). `dashboard.py` builds the bundled dashboard, a tab for each tariff, from the `dashboard_*.yaml` files, and `strategy.py` serves it to the script in `frontend/` |
| `custom_components/utility_tariffs/tile.py`, `frontend/utility-tariffs-tile.js` | The tariff tile card and its breakdown (`docs/tile.md`). `tile.py` answers the websocket command `utility_tariffs/tiles` with what the card cannot read from an entity: prices rated low to high, the power from the meters, today's cost and the best times. The strategy script loads the card script, so there is one resource. `tests/test_tile.py` runs the card's wording in node, and nothing tests its drawing: check a change in a browser (`.claude/rules/dashboard.md`) |
| `custom_components/utility_tariffs/{board,past_bills,select}.py`, `frontend/utility-tariffs-dashboard.js`, `frontend/words/` | The card the bundled dashboard is drawn with. `board.py` answers `utility_tariffs/board` and `board_days` with what no entity holds: each whole bill line by line (`past_bills.py`) and the plans compared over 1, 3, 6 and 12 bills (`plan_ranker.py`, the range chosen in `select.py`). The dashboard script imports the tile script and adds its words to the same table. `words/<language>.json` holds both |
| `custom_components/utility_tariffs/live_power.py` | The power sensors of the Energy dashboard for the live picture, or None unless every source has one. A picture only: a bill never reads them |
| `frontend/utility-tariffs-power.js` | The picture at the top of the dashboard: the power of the home live and in the replay of today, and the page icons. It reads the recorder from the browser, so nothing is stored. `tests/test_dashboard_power.py` runs it in node |
| `custom_components/utility_tariffs/{device_costs,device_prices,device_prefs,device_groups,device_book,device_commands}.py` | What each device cost (`docs/features.md`). `device_costs.py` is the arithmetic, with no Home Assistant import: each hour a device gets the home's own mix of solar, battery and grid. `device_prices.py` prices the half hours, `device_prefs.py` reads and writes the Energy dashboard's list of devices and its grid costs, `device_groups.py` groups the sensors by Home Assistant device and suggests which to count, `device_book.py` puts a range together and `device_commands.py` holds the websocket commands `utility_tariffs/devices`, `devices_list` and `devices_change`. The devices, the rest of the home and the fixed charges must add up to the bill (`tests/test_device_costs.py`, `tests/test_devices.py`) |
| `custom_components/utility_tariffs/{device_runs,device_sensor}.py` | `device_runs.py` finds each run of a device in its 5-minute statistics and prices it at the home's mix of each hour, with no Home Assistant import. The websocket command `utility_tariffs/device_runs` gives them to the card. `device_sensor.py` makes three sensors for each device, off by default, follows the Energy dashboard's list and reads every ten minutes only while one is on |
| `custom_components/utility_tariffs/{device_types,device_looks,device_cars,device_advice,device_diary,device_peak,device_weather}.py`, `frontend/utility-tariffs-devices.js` | What a device is and what to say of it. `device_types.py` holds each kind: its icon, readings, guess words and which advice fits. `device_looks.py` finds the readings and cars, or takes the ones chosen (`looks` in `.storage/utility_tariffs.devices`). `device_cars.py` gives each charge to a car. `device_advice.py` prices past runs again at other times. `device_diary.py` gathers it for the commands `device_more` and `device_ways`. Types, cars and advice have no Home Assistant import. A car never adds to the bill, and a saving always comes from the home's own runs |
| `custom_components/utility_tariffs/day_class_forecast.py` | The chance of each day class for days not announced yet, from a publisher named in `SOURCES`. An estimate: nothing that prices anything may read it |
| `custom_components/utility_tariffs/{use_advice,use_setup,use_diary,use_commands}.py`, `frontend/utility-tariffs-uses.js` | What water, gas, oil and other heat went on, and how to use less. `use_advice.py` is the arithmetic, with no Home Assistant import. `use_setup.py` guesses the boiler and the tank and keeps what was chosen (`.storage/utility_tariffs.uses`, by tariff key). `use_diary.py` reads the last 10 days for the commands `uses`, `uses_choices` and `uses_change`. Water devices are the Energy dashboard's |
| `custom_components/utility_tariffs/{solar_surplus,solar_forecast,solar_sensor,solar_answer}.py`, `frontend/utility-tariffs-solar.js` | The solar energy to spare. `solar_surplus.py` is the arithmetic (usual use, battery, best time for a job), with no Home Assistant import. `solar_forecast.py` reads the forecasts chosen on the Energy dashboard every 15 minutes. An estimate: never read by a bill, a price or the ranking |
| `custom_components/utility_tariffs/{payment,year_ahead,year_commands,year_sensor}.py`, `frontend/utility-tariffs-year.js` | The next 12 months and a fixed monthly payment. The library forecasts (`cost_ahead`) and checks (`check_instalments`). `year_ahead.py` gives it the prices of each day and keeps the answer for the day (`YearKeeper`), because a year takes seconds to price: ask it, never call the library from a sensor. `payment.py` holds the option `payment`, written by the card alone. Its sensors exist only while a payment is set |
| `custom_components/utility_tariffs/{budget,budget_commands,budget_sensor}.py` | The most meant to be spent on one bill (option `budget`, written by the card alone). Its sensor exists only while one is set. It reads the bill and the pace from `priced.py` |
| `custom_components/utility_tariffs/{price_windows,price_window_actions}.py` | Hours a supplier announced at another price (`price_windows` in the subentry), stated with `set_price_window`. The library prices them. Ask for prices through `windowed` and never `price_timeline` alone, and for a bill through `plan_rules`, or the hours are missed. `windows_of` says what each plan of a pair is to charge |
| `custom_components/utility_tariffs/plan_saved.py` | The last ranking of plans, saved for each tariff so a restart does not lose it. It is given back only for the same settings and the same last bill. A field added to `PlanRanking` needs a default, or the saved one is dropped once |
| `custom_components/utility_tariffs/pair_sensor.py` | The band and price of each plan of a pair, from `network_slots` and `pair.slots` |
| `CHANGELOG.md`, `scripts/release_notes.py`, `.github/workflows/release.yml` | The maintainer runs the Release workflow from main (Actions > Release > Run workflow). It tags `vX.Y.Z` from the `manifest.json` version, uses that version's `CHANGELOG.md` section as the notes and refuses a rerun or a red commit. Raise the version in `manifest.json` and `pyproject.toml` and add the section in a PR first. Never run it or push a tag yourself. A new version also needs a new `SERVICE_APP_KEY` in `const.py` (`tests/test_service_key.py`) |
| `tests/` | Unit tests. `tests/support/` holds what tests share: `fixtures.py` and `building.py` (a small store on disk), `fuel.py` (follow a fuel, read its options, coordinator and states), `meters.py` (set a meter, pass a minute, book energy) and `manual.py` (the typed-in tariff pages). A test file never imports from another test file: put a shared helper in `tests/support/`, a shared fixture in `conftest.py`. The library's own tests run in its repository |
| `.github/workflows/` | `tests.yml`, `hassfest.yml`, `hacs.yml` |

## Commands

The code uses Python 3.14 syntax. Make the virtualenv with `uv venv --python 3.14 .venv`, then
`uv pip install -r requirements-test.txt`. Every test runs on a real Home Assistant through
`pytest-homeassistant-custom-component`, so there are no stubs. `tests/requirements-floor.txt` is the
minimum Home Assistant in `hacs.json`. `strings.json` and `translations/en.json` stay identical.

```bash
ruff check custom_components tests
mypy --follow-imports=silent custom_components/utility_tariffs
bandit -q -r custom_components/utility_tariffs -c .bandit.yaml
python -m pytest tests -q
```

Run the first four before pushing. Say plainly which checks you ran. CI also fails under 95% coverage
(`fail_under` in `pyproject.toml`): `python -m pytest tests -q --cov` measures it.

## Working agreements

- Docs, strings and rules follow `.claude/rules/docs-and-style.md` (UK English, generic, no
  maintainer or household details, Conventional Commits, stacked PRs with merge commits).
- Python limits are in `.claude/rules/python-style.md`. The bill dashboard's rules are in
  `.claude/rules/dashboard.md`.
- Search the existing constants before adding a config option, constant or entity. Say so in the
  pull request when you add one.
- Tests drive behaviour. Do not read a source file and assert a string in it.
- Never rebase, amend or force-push a branch with an open PR. Never merge a PR or cut a release
  unless the maintainer asks.
- Improve these instructions as you work. When a task costs you time on something the next
  session should already know, add it to this file or a rule in the same PR.
