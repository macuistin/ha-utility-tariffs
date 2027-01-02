# Changelog

Each release has a section here. The release workflow publishes the section for the version in
`manifest.json` as the release notes, so write it before you run the workflow.

## 1.12.2b4

A test version that offers district heating in every home, with two fixes.

**Changed**

- **Heating is offered in every home.** Before, it showed only where your home's country had district heating plans. You pick the country from the ones that have them.

**Fixes**

- **A tariff file replaced on the service no longer leaves the store offline.** The list of files is now read again.

- **A price change in the middle of a bill no longer starts your price steps again.** The kWh before the change now count towards the next step, so a bill on a tiered plan reaches it when it should. Thank you to [@BluThunder2k](https://github.com/BluThunder2k) for finding and reporting it ([#443](https://github.com/macuistin/ha-utility-tariffs/issues/443)).

## 1.12.2b3

A test version with a fix for plans that end.

**Fixes**

- **A plan that ends is followed on in more places.** When the plan that takes over is sold by area, your area is now found from the one you were on. Before, you stayed on the old prices unless you had picked a region. The name of the new plan no longer says its area twice.

**Changed**

- **Requests to the tariff service now say they come from this integration.** They carry a public key that is the same in every home on one version, so it says nothing about you. See [the tariff store page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/tariff-store.md#data-updates).

## 1.12.2b2

A test version with Energy dashboard setup, district heating and translation fixes.

**Added**

- **A district heating plan can charge for each kW you are connected for.** Heating now has **Connected load (kW)** on its Bills page, as electricity does. Set it from your bill, or that plan shows prices and no bill.
- **Set up the Energy dashboard from Configure.** Pick Electricity, Gas or Water, then **Energy dashboard**. It shows what would change and saves it when you say so. With an import meter your grid, gas or water connection takes the cost statistics. Without one it takes the price sensors, and on Home Assistant 2027.1 the standing charge as a fixed cost. See [the guide](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/energy-dashboard.md).

**Fixes**

- **The standing charge can be a fixed cost in Home Assistant 2027.1.** Its unit is now `EUR/day` (your currency), not `EUR/d`, which the Energy dashboard refused. Check any template of your own that reads the unit.
- **The standing charge sensor holds both plans** of a network plan and a supply plan. It showed the network plan's alone.
- **Italian: the pages of a utility of your own are translated.** They were still in English, with their sensors and a few fields of the other pages. The standing charge and the monthly charge now have one Italian name each on every page. Thank you to [@drake69](https://github.com/drake69) ([#432](https://github.com/macuistin/ha-utility-tariffs/pull/432)).
- **The lines of a bill with typed-in rates are in your language.** Standing, Levy, VAT, Saving and the export payment were shown in English on the tile and the dashboard, whatever the language. The monthly charge is now called that, and no longer Levy. The export payment is now called Export, and no longer Credit or Export Export. Thank you to [@drake69](https://github.com/drake69) ([#433](https://github.com/macuistin/ha-utility-tariffs/pull/433)).

## 1.12.2b1

A test version with fixes to the tile and its popup.

**Fixes**

- **The popup's close button can be reached on a phone.** It no longer sits under the status bar.
- **The popup stays still while today is played back.** It no longer jumps or scrolls back to the top.
- **You can see when your battery is powering the home.** The tile and the popup say how much it gives and its share of what you use, and the popup shows the moving picture from the dashboard.

## 1.12.1

This release fixes bills that stayed empty on plans with contracted power, a Spanish bill that came out too high, a picture that went quiet after a restart, and device readings that picked the wrong sensor.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Fixes**

- **Plans that charge for your contracted power now show a bill.** In Spain, Italy, Andorra, Greece, Lithuania and a few other countries, the connected load you typed did not reach the plan, so the bill, the saving and the plan comparison stayed empty. Check that **Connected load (kW)** in your bill settings is the power on your contract.
- **Solar export in Spain, on a bill where the price changed part of the way through.** The limit on what your export can earn is now shared by the whole bill. Each part used to have its own limit, so a sunny part could lose credit and the bill came out too high. Thank you to Hemaniaco, whose work on their own bills led me to this one.
- **The picture no longer says 0 W after a restart.** When power is worked out from your energy meters, it is now unknown until a meter has moved twice, for up to 30 minutes. It used to show 0 W and **Your home is quiet**. **Cost rate** is unknown for the same time.
- **Each socket of a power strip shows its own power.** They all showed the power of the first one.
- **A plug's status is the plug**, not its child lock or its status light.
- **The distance a car drove comes from its real odometer.** Another distance sensor on the car could be used, which left out the cost for each 100 km.

**Added**

- **Paying for more power than you use.** On a plan that charges for each kW you are connected for, as in Spain and Italy, **Ways to pay less** says so when your home never comes near it, and what one kW less saves each month. It needs the connected load in your bill settings and 90 days of readings. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#ways-to-pay-less).

**Changed**

- **Battery energy with no known cost is now said.** What was in the battery before your history starts, or went in while a meter was not recording, used to count as free without a word. It still counts as free, and **What each device cost** now says how many kWh there were.

## 1.12.0

This release says what each device in your home cost, shows your home's power live and as a replay of today, adds district heating, and gives you a budget, a year forecast and simpler settings. Tell me if a price, a bill or a translation looks wrong.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.
- On a network plan and a supply plan, the hourly import cost for the Energy dashboard was too low: it left out the energy price of the supply plan. The whole history is written again when Home Assistant starts, so past days on that dashboard go up to what they really cost.

**Added**

- **What each device cost.** The dashboard's **Your home** page starts with the cost of each smart plug or other device meter: today, over 7 days, over any bill, or over your last 12 bills. Each kWh is priced when it was used, with solar free and battery energy at what filling the battery cost. Tap a device for what powered it and the last five times it ran. The devices, the rest of the home and the fixed charges add up to your bill. Past costs are there at once. It needs an import meter. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#what-each-device-cost).
- **Choose, name and hide devices on the dashboard.** **Choose devices** has one choice for each device: Add or Leave out. The list is shared with the Energy dashboard, so what you change here changes there too. Only an administrator can change it. A button on the same page uses your plan's costs in the Energy dashboard.
- **Sensors for each device**, for its cost today, on this bill and on its last run. They are off, so turn on the ones you want. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#sensors-for-a-device).
- **Your cars, inside their charger.** Add the battery level of each car to the charger, and it says which one is charging, what each took and cost, and the cost for each 100 km or 100 miles when the odometer is known. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#cars-and-their-charger).
- **When to run a device.** A device that ran at a dearer time says when to start it and what that would have saved. **What your devices could save** lists them all, with other things to watch for, such as a fridge that uses more than it did.
- **Your home's power in the picture.** The top of the dashboard shows what the grid, solar, the battery, the car, hot water and heating are giving or using right now. Press play and today runs in 5-minute steps, with the cost so far. It reads what Home Assistant has already recorded. See [the dashboard page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/examples/README.md#play-today-back).
- **District heating.** Homes in Estonia and Latvia can follow their heat network's price, with a heat meter, bills and a tab of its own. Heating is offered only where the store has plans for your country. See [the configuration page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/configuration.md#district-heating).
- **A budget for each bill.** Give an amount on the Bills page and it says whether this bill is heading over or under it. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#a-budget-for-each-bill).
- **Your year ahead.** The Bills page says what the next 12 months are likely to cost, with a low and a high. Give your fixed monthly payment and it says whether that covers it. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#the-year-ahead).
- **Why a bill changed.** An earlier bill says what moved it from the one before, in amounts that add up to the difference.
- **A reminder before your contract ends.** Type in the day under **Contract ends on**. See [the configuration page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/configuration.md#when-your-contract-ends).
- **When solar and the battery pay for themselves.** Type what each cost and the day it was installed, and a sensor gives the day it is forecast to have paid for itself. It stays unknown until a year is recorded. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#when-solar-and-a-battery-pay-for-themselves).
- **Solar to spare.** With a solar forecast on the Energy dashboard, a card shows what your panels will have to spare today and tomorrow, and whether to use it now, use it later or sell it. The action `get_solar_surplus` gives the same to an automation.
- **When selling pays most.** On a plan with export prices by time of day, new sensors give the export band now, the next export price, and the best time to sell.
- **Whole bills in Flanders.** Choose your region, your Fluvius area and your supplier's plan. The price and the bill are the two together, with the capacity charge. **Peak demand today** and **Peak demand this month** show the peaks it is charged on, and your smart meter's own monthly peak can be used.
- **Free hours and other offers.** State hours that are free, cheaper or dearer with the action `set_price_window`, and the price, the cheapest hours, the costs and the bill follow. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#free-hours-and-other-offers).
- **Bills by the quarter hour.** On a plan whose price changes every quarter hour, as day-ahead prices in most of Europe do, your use is now kept and billed by the quarter hour. Use recorded before the update stays as it was.
- **Bills that end early or late, or are counted in days.** Tap a bill under **Your bill dates** to give its real last day, or say that your supplier bills every 28 days, or any number from 20 to 366. The actions `set_bill_end` and `remove_bill_end` do the same.
- **A bill without a meter sensor.** Opower and similar integrations write your use as a history and make no sensor. The **Energy meters** page now takes that history, for electricity, gas and water.
- **Gas as your bill prints it.** Own gas rates can be typed per MJ, and a gas meter that counts volume can be set with the heating value and the correction factor of your bill. **Gas price per m³** is a new sensor.
- **What used your water, gas or oil.** Water devices show what they took and cost, and the page says when water runs all night. Heating and hot water are split by when your boiler did each. An oil tank says how long it lasts and when to order. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#what-used-your-water-gas-or-oil).
- **A week of prices.** The `forecast` list of the price sensors runs 7 days ahead on a plan with fixed prices, not 48 hours. The **Import price** and **Export price** sensors also have a `currency` attribute, so HAEO should read them directly.
- **Automation triggers for the cheapest and dearest time of the day.** Choose **Utility Tariffs** in the automation editor and set how long the stretch is.
- **A forecast of the Tempo colours.** On EDF's Tempo plans, a **Day class forecast** sensor gives the likely colour of the days not announced yet. It is off until you turn it on, and it is an estimate from Open DPE (CC BY 4.0). Prices and bills use only the official colours.
- **Each plan of a pair by itself.** A home on a network plan and a supply plan has the band and the price of each, beside the two added.
- **A note where plans hold the whole bill.** **Tariff summary** has it as `whole_bill`.
- **A notice when a standing charge is counted twice**, in Home Assistant 2027.1's fixed costs and in this integration's import cost.

**Changed**

- **Simpler settings.** Configure opens on a row for each tariff you follow, with a row to add each of the others. Every tariff opens the same three choices: **Plan**, **Bills** and **Meters**. A page's button reads **Save and go back**, and every menu has a **Back** row. Nothing was removed and no setting changes.
- **Settings on the dashboard are for administrators.** Someone who is not an administrator still sees every figure.
- **The projected bill counts days with nothing recorded yet**, up to today, at the recent pace. It used to count them as days with no use.
- **Half-hourly prices have a second place to come from.** When the tariff store cannot be reached, they are read from a copy on the maintained service.
- The picture at the top of an electricity tariff is taller, to make room for the power, and each page has an icon. The tariff tile and the classic look do not change.

**Fixes**

- **Ready for Home Assistant 2027.1**, which keeps the settings of the Energy dashboard in a new form. Without this update your meters are no longer suggested there.
- **Your grid meters are suggested again** on Home Assistant 2026.5 and later.
- **The price on a plan that follows a price feed was too low** when the plan also charges its own rate, energy tax or network charge for each kWh, as Irish and Dutch dynamic plans do. Your bill was right already.
- **A network plan and a supply plan are added everywhere.** The hourly import cost, the cheap electricity sensors, the ways to pay less, **Tariff price changes** and the price of the next kWh followed the network plan alone.
- **The capacity charge in Flanders** was worked out on the peak of the month alone. It is now the average of the last 12 months, each at least 2.5 kW.
- **Export counts when plans are compared.** A plan that lists no export price was paid nothing, or your flat rate all day. It now gets your own export prices, by time of day too, which can change which plan is cheapest.
- **The lines of other plans cover your bill.** With rates typed in and a bill that does not start on the 1st, they covered the wrong days.
- **The comparison of plans no longer disappears after a restart.** The last one is kept until the new one is ready, and plans that cannot be read are tried again after 15 minutes.
- **Cost rate is more accurate**, because the power comes from the moment a meter steps. A meter that counts in steps of 0.1 kWh could read far too high.
- **Charts fit a tablet.** One chart could fill the screen.

The new words are in all ten languages. The translations were not written by native speakers, so tell me about a wrong one.

## 1.12.0b9

This beta adds district heating, makes the settings simpler, gives you a way back in them and keeps the dashboard's settings for administrators. Tell us if something does not look right.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **District heating.** Homes in Estonia and Latvia can follow their heat network's price, with a heat meter, bills and a tab of its own. Heating is offered only where the store has plans for your country. See [the configuration page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/configuration.md#district-heating). The translations were not written by native speakers, so tell us about a wrong one.

**Changed**

- **Simpler settings.** Configure now opens on a row for each tariff you follow, with a row to add each of the others. Every tariff opens the same three choices: **Plan**, **Bills** and **Meters**. Battery and payback are under the electricity meters, and the selling price and the cheap and dear windows are under the plan. Nothing was removed and no setting changes.
- **Back where you came from.** In Configure, a page's button now reads **Save and go back**. Each page returns to the menu it was opened from, not the first page, and every menu has a **Back** row. The price changes menu of your own utility has a **Back** row.
- **Settings on the dashboard are for administrators.** Someone who is not an administrator sees every figure, but no longer the choice of how many bills the plans are compared over, the list of meters still to choose, or the note that asks for a meter. The other settings were hidden already.
- **Half-hourly prices have a second place to come from.** When the tariff store cannot be reached, the prices of a price-feed tariff are read from a copy on the maintained service, as your tariff already was. There is nothing to set up.

**Fixes**

- **Charts fit a tablet.** On a tablet, one chart could fill the screen. Two cards now sit side by side, as on a computer, and a chart no longer grows past a readable size. Phones and computers look the same as before.

## 1.12.0b8

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **A budget for each bill.** Give an amount on the Bills page and it says whether this bill is heading over or under it. A sensor shows what is left, for your own warnings. Nothing changes until you set one. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#a-budget-for-each-bill). The translations were not written by native speakers, so tell us about a wrong one.
- **Live power from your power sensors.** When the grid, solar and battery each have a power sensor in Home Assistant's Energy settings, the picture of your home reads those. All figures are then of the same moment, also right after a restart. There is nothing to set here.

**Fixes**

- **The power figures in the picture add up.** Without power sensors, each energy meter shows its power some minutes late, so the grid and the battery could give more than the home used. The home now shows what the grid, solar and the battery give together.
- **The car and the heaters are taken off the home's figure.** While the picture labels a charger, hot water or heating, the home's label is **Rest of home**, so nothing is counted twice when you add the labels up.
- Routers, servers, switches, ventilation, fans and lights that work on a few watts say **On**, not **Standby**.
- The battery in the picture now says **Discharging** while it gives power. It said so only while it charged.

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.12.0b7

This beta says what your next year is likely to cost and whether your monthly payment covers it, gives price planners a week of prices and adds ready-made automation triggers. Tell us if something does not look right.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **A week of prices.** The `forecast` list of the price sensors runs 7 days ahead on a plan with fixed prices, not 48 hours, so a planner or a chart can look further.
- **Prices for HAEO.** The **Import price** and **Export price** sensors have a `currency` attribute, so HAEO should read their price lists directly. Tell us if it does not.
- **Automation triggers for the cheapest and dearest time of the day.** Choose **Utility Tariffs** in the automation editor and set how long the stretch is. There is nothing else to set up.
- **Why a bill changed.** An earlier bill on the Bills page now says what moved it from the one before: a longer or shorter bill, more or less use a day, the price of each kWh, standing charges, your highest power and what selling paid. The amounts add up to the difference. There is nothing to set up.
- **Your year ahead.** The Bills page says what the next 12 months are likely to cost, from what you used on the same days last year, with a low and a high. With no year of history it uses your last four weeks and says so.
- **Does your fixed monthly payment cover it?** Give the amount, the day it is taken and the day your supplier settles. The dashboard says whether it is about right, what would cover it, and what you will owe or be owed on that day. Nothing changes until you set one. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#the-year-ahead).
- **A reminder before your contract ends.** Type in the day under **Contract ends on**, on the page with the bill dates. A sensor shows it, a repair reminds you 30 days before or as many as you choose, and another says so once it has passed. See [the configuration page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/configuration.md#when-your-contract-ends).

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.12.0b6

This beta gives homes in Flanders a whole bill, with the capacity charge worked out as the network does. Tell us if your peaks or your bill differ from what your network or your meter says.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **Whole bills in Flanders.** Choose your region, your Fluvius area and your supplier's plan. The price and the bill are the two together. A supplier's plan gets its green-power contribution and excise duty when the store next reads its price card, and is a little low until then.
- **Peak demand today** and **Peak demand this month**, on a plan that charges for your highest power. Each says how much energy the peak took and when it was.
- **Your meter's own monthly peak.** On a plan that averages the peaks of several months, choose the sensor of your smart meter that gives it, on the Energy meters page. The bill then uses the quarter hours your network bills. The sensor of DSMR Smart Meter and of HomeWizard is filled in for you.
- **Gas price per m³**, on a gas plan priced per kWh, once the energy in 1 m³ of gas is filled in on the Gas meter page.
- **Bills by the quarter hour.** On a plan whose price changes every quarter hour, as day-ahead prices in most of Europe do, your use is now kept and billed by the quarter hour. Until now each half hour took the average of its two prices. It starts by itself, and the use recorded before it stays as it was.
- **Free hours and other offers.** When your supplier announces hours that are free, cheaper or dearer, state them with the action `set_price_window`, by hand or from an automation. The price, the cheapest hours, the costs and the bill follow, and the bill shows what the offer was worth. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#free-hours-and-other-offers).

**Fixes**

- **The price on a plan that follows a price feed was too low** when the plan also charges its own rate, energy tax or network charge for each kWh, as Irish and Dutch dynamic plans do. The price sensor, the forecast, the tile and the costs of your devices now hold the whole price. Your bill already did.
- The capacity charge in Flanders was worked out on the peak of the month alone. It is now the average of the last 12 months, each at least 2.5 kW, as the network bills it. The peak demand warning's `extra_cost` counts what a peak adds to later bills too, and `extra_cost_this_bill` is this bill's part.
- **The home no longer uses less than its car.** A meter that counts in steps of 0.1 kWh read as exactly 6.0 kW when it stepped once in a minute, whatever the real power. The power now comes from the moment of each step. The picture also counts what your devices draw right away, while the meters catch up. **Cost rate** is more accurate for the same reason.
- The labels of the grid, solar, the home and the battery stay in the picture after a restart. They went until each meter had moved.
- On a phone, the solar label no longer touches the text above it, and the battery is not covered by its label.
- **The comparison of plans no longer disappears after a restart.** It was worked out again each time, which can take minutes, and until then the Plan page said a whole bill had to be recorded first. The last comparison is now kept and shown until the new one is ready. When there is none yet, the page says it is being worked out and shows it as soon as it is done.
- When the plans cannot be read, they are tried again after 15 minutes, not the next night.

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.12.0b5

This beta says what your water, gas and heating oil went on, how long the oil tank lasts, and how to use less. Tell us if heating and hot water are split wrong, if your boiler was not found, or if advice makes no sense for your home.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **What used your water.** Water devices of the Energy dashboard, such as a shower or a garden tap with its own meter, show what they took and cost over the last 10 days, and how much each time. The rest of the home has its own line.
- **Water that never stops at night.** When water runs in every hour of three nights in a row, the page says how much, and what it costs a month.
- **Heating and hot water apart**, for gas, heating oil, LPG and heat counted in kWh. One meter counts them all, so its use is split by when your boiler was doing each. The boiler is found by itself when its entities say what they are, and an administrator can choose them under **Set up your boiler**.
- **How long the oil tank lasts**, from its level sensor, and when to order. It also says when the tank falls while the burner is off, which can be a leak.
- **Ways to use less heat.** A boiler that sends its water out hotter than it needs to, a home that takes more than the weather explains, and whether the boiler or an electric heater is cheaper for a hot water tank. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#what-used-your-water-gas-or-oil).

- **Your charger, cars, hot water and heating in the picture** at the top of the electricity dashboard, live and as you play back the day. The charger shows which car is charging and how full each one is. An immersion or other electric water heater, and heat pumps and electric heaters, light up while they run and say what they draw. They come from the devices you chose. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#devices-in-the-picture).
- **A notice when a standing charge is counted twice.** Home Assistant 2027.1 has fixed costs in the energy settings. Our import cost already has your standing charge in it, so a repair asks you to check a fixed cost for the same energy.
- **Solar to spare.** Choose a solar forecast for your panels on the Energy dashboard, and a card shows what they will have to spare today and tomorrow, after what you usually use and what the battery takes. It says whether to use it now, use it later or sell it, from your own prices. **Best time to run something** counts the sun too. There are sensors for automations, and the action `get_solar_surplus` gives the best time for a load of any size. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#solar-to-spare).
- **When selling pays most.** On a plan with export prices by time of day, new sensors give the export band now, the next export price, and the best time to sell. They are off on a plan with one export price.
- **Each plan of a pair by itself.** A home on a network plan and a supply plan has the band and the price of each, beside the two added.
- **Two new kinds of device**: ventilation that is always on, and an internet box, network or server. Neither is told to switch off at the plug.

**Fixes**

- **Ready for Home Assistant 2027.1.** It keeps the settings of the Energy dashboard in a new form. Without this update, on 2027.1 your meters are no longer suggested, your devices and water devices disappear from the costs, and a device you add or **Use my plan's costs** is not saved. Your Energy dashboard itself is not affected.
- A battery that counts its energy for each direction, such as from solar and to the home, is no longer offered as a device.
- A device whose plug or switch said off while it drew power showed "Off · 327 W". The power now decides whether it is on. A washing machine that waits with its plug on says "Standby".
- An amount under **What your devices could save** no longer breaks over two lines on a phone.

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.12.0b4

This beta knows what each device is. It shows what matters for it, which car is charging and what each car cost, and when to run a device to pay less. Tell us if a device is guessed wrong, if a charge went to the wrong car, or if advice makes no sense for your home.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **An icon and a live line for each device.** Hot water shows its temperature, a washing machine the time left, a heat pump the room and its target. The kind is guessed from the name. Change it, or pick another sensor, by opening the device under **Choose devices**.
- **Your cars, inside their charger.** Add the battery level of each car to the charger, and it says which one is charging or plugged in, what each took and cost, and the cost for each 100 km or 100 miles when the odometer is known. Only the charger counts in the bill. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#cars-and-their-charger).
- **When to run a device.** A device that ran at a dearer time says when to start it and what that would have saved, from your own runs and the prices of those days. A new card on **Your home**, **What your devices could save**, lists them all. Washing machines, dryers and dishwashers are only suggested for hours you are likely up, which you can change. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#when-to-run-a-device).
- **More to watch for.** A fridge that uses more than it did, a heat pump that starts too often, a hot water tank that cools quickly, a screen left on at night, and what ran together at the peak on a plan that charges for it.
- **The temperature of the hot water through the day**, with the times it was heated.
- **A bill without a meter sensor.** Opower and similar integrations write your use as a history and make no sensor, so there was nothing to choose as a meter. The **Energy meters** page now has a box for that history, for electricity, gas and water. The bill runs as late as your utility's figures, and each day is added when it comes. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#a-meter-with-no-sensor).
- **Gas rates per MJ.** Your own gas rates can be typed per MJ, as Australian and New Zealand bills print them. The sensors show the price per kWh.
- **The heating value of your gas.** A gas meter that counts volume can be set with the heating value and the pressure or correction factor of your bill, so you no longer work out the kWh in 1 m³ yourself. Give the first day of the bill as well, and the use since that day is counted again. See [the settings page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/configuration.md#a-gas-meter-that-counts-volume).
- **Bills that end early or late.** Open **Bills** on the dashboard and tap a bill under **Your bill dates** to give its real last day. That bill, the next one and the forecast follow it, worked out from the history you already hold. Give the bill's total as well and it is compared with your meter. The actions `set_bill_end` and `remove_bill_end` do the same. If your bills always start on the same day, nothing changes. See [the configuration page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/configuration.md#bills-that-end-early-or-late).
- **Bills counted in days.** For a supplier that bills every 28 days, or any number from 20 to 366, give the days in one bill and the first day of any bill on the Bills page under **Configure**.

**Changed**

- In the list of devices, the energy is now under the cost, to make room for what the device is doing.
- A device with no name of its own in the Energy dashboard shows its Home Assistant name instead of the sensor's.
- The projected bill now counts days with nothing recorded yet, up to today, at the recent pace. It used to count them as days with no use.

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.12.0b3

This beta puts a cost on each run of a device, says when solar and a battery pay for themselves, and compares plans fairly for a home that exports. Tell us if a run starts or ends at the wrong time, or if a plan is priced in a way you don't expect.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.
- On a network plan and a supply plan, the hourly import cost for the Energy dashboard was too low: it left out the energy price of the supply plan. The whole history is written again when Home Assistant starts, so past days on that dashboard go up to what they really cost.

**Added**

- **What each run cost.** Tap a device on **Your home** to see the last five times it ran, with the energy and the cost of each: a wash, a charge, a dinner. A run ends after half an hour of rest. A device that starts by itself all day, such as a fridge, is not listed.
- **Sensors for each device.** Every device in your costs has a sensor for its cost today, on this bill and on its last run. They are off, so turn on the ones you want on the page of the electricity tariff. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#sensors-for-a-device).
- **A forecast of the Tempo colours.** On EDF's Tempo plans, a **Day class forecast** sensor gives the likely colour of the days not announced yet, with the chance of each. It is off until you turn it on, and it is an estimate from Open DPE (CC BY 4.0). Prices and bills still use only the official colours.
- **When solar and the battery pay for themselves.** Type what each cost and the day it was installed under **Configure > Payback**, and a sensor gives the day it is forecast to have paid for itself. It uses the saving of the last 365 days, so it stays unknown until a year is recorded. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#when-solar-and-a-battery-pay-for-themselves).
- **A note where plans hold the whole bill.** In a country where only some suppliers or areas are missing, the plan page now says that each plan listed holds every charge on the bill. **Tariff summary** has it as `whole_bill`.

**Fixes**

- **Your grid meters are suggested again.** On Home Assistant 2026.5 and later, setup did not suggest the import and export meters you chose in the Energy dashboard.
- **A network plan and a supply plan are added everywhere.** The hourly import cost, the cheap electricity sensors, the ways to pay less and **Tariff price changes** followed the network plan alone. So did the price of the next kWh on a plan with price steps.
- **Export by time of day counts when plans are compared.** A plan that lists no export price was priced at your export rate for the rest of the day. It now gets your timed export prices too, which can change which plan is cheapest.
- **Export is paid on every plan compared.** A plan that lists no export price was meant to get yours and was paid nothing, so it looked dearer than it is for a home that exports.
- **The lines of other plans cover your bill.** With rates typed in and a bill that does not start on the 1st, the bill line by line on another plan covered the wrong days.

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.12.0b2

This beta plays today back on the dashboard, with the power of your home and the battery's level, and makes choosing devices simpler. Tell us if a power looks wrong, or if a device was added with the wrong sensor.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **Power in the picture.** The top of the dashboard shows what the grid, solar, the battery and the home are using or giving right now, the battery's level, and a line on what is running your home. A part with no meter is left out.
- **A replay of today with the power and the battery.** Press play and the day runs in 5-minute steps: the power and the way it flows, the battery filling and emptying, the cost an hour and what you had spent by then. It reads what Home Assistant has already recorded, so today is there at once. Without 5-minute statistics for the import meter it stays hour by hour. See [the dashboard page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/examples/README.md#play-today-back).
- **An icon for each page** of the dashboard.
- **Leave a device out for good.** A device you don't want a cost for goes under **Left out** on **Choose devices** and is not offered again. You can add it back at any time.

**Changed**

- **Choose devices has one choice for each device: Add or Leave out.** A smart plug with several energy sensors is now one row, with its room. Adding it picks the sensor that looks like its running total, and the device opens so you can check. Tap a device in your costs to rename it, tick other sensors, say it is measured inside another device, or leave it out. Devices you added or hid before stay as they are.
- The picture at the top of an electricity tariff is taller, to make room for the power. On the Overview page, the line under the headline says what is running your home. When the rate ends is on the Prices page. The tariff tile and the classic look do not change.

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.12.0b1

This beta shows what each device in your home cost. Tell us if a cost looks wrong, or if the devices and the rest of the home do not add up to your bill.

**Upgrading**

- Restart Home Assistant after updating, then reload the dashboard. Your settings and history are kept.

**Added**

- **What each device cost.** The dashboard's **Your home** page now starts with the cost of each smart plug or other device meter: today, over 7 days, over any bill, or over your last 12 bills. Each kWh is priced when it was used, with solar free and battery energy at what filling the battery cost. Tap a device to see what powered it and when it ran. The devices, the rest of the home and the fixed charges add up to your bill. Past costs are there at once, as far back as your meters and the device's statistics go. It needs an import meter, and a meter for the whole home adds the rest of the home, solar and the battery. The classic look does not have it. See [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#what-each-device-cost).
- **Choose, name and hide devices on the dashboard.** **Choose devices** lists the energy sensors in your home. The list is shared with the Energy dashboard, so what you add or rename here changes there too, and devices you set up there are already here. Only an administrator can change it.
- **Use my plan's costs in the Energy dashboard.** One button on the same page picks this integration's cost and compensation statistics for your grid connection. It asks before it replaces a cost you chose.
- **Costing most today.** The Overview page names the three devices that cost most today.

The new words are in all ten languages. The translations were not written by native speakers, so tell us about a wrong one.

## 1.11.0

This release adds a tariff tile and a new look for the bundled dashboard, a bill for plans on a half-hourly price feed, water tariffs, price steps for your own utilities and a warning before a peak raises your bill. Tell us if a price, a bill or a translation looks wrong.

**Upgrading**

- Restart Home Assistant after updating. Your settings and history are kept.
- **The bundled dashboard changes its look.** Reload the page after updating. To keep the earlier one, open **Edit dashboard** and choose **Classic look**. A copy you pasted does not change.

**Added**

- **A tariff tile for any dashboard.** Add the **Utility Tariffs tile** card to see what a tariff is costing you right now, or for gas and water what today has cost. Tap it for the detail: prices today and tomorrow, the cost of each hour, this bill and the last one. See [the tile page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/tile.md).
- **A new look for the bundled dashboard.** What you are paying right now is on top, then pages for prices, your home, your bills and your plan. Every earlier bill opens line by line and day by day, and the bill by bill chart shows what each would have cost without solar and a battery. Every chart shows its values when you point at a bar or tap it, and the arrow keys work too. Page addresses you saved still work. See [the dashboard page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/examples/README.md).
- **The tile and the new dashboard speak ten languages.** Danish, Dutch, French, German, Irish, Italian, Polish, Portuguese and Spanish join English. They follow the language of the user. The translations were not written by native speakers, so tell us about a wrong one.
- **A bill for plans on a half-hourly price feed**, such as Agile Octopus. **Bill so far**, **Last bill**, the savings and today's cost are priced half hour by half hour from the published prices. Energy whose price is not published yet is left out and counted in the `half_hours_waiting` attribute. The bill is unknown while more than 48 half hours wait. A repair tells you when prices are more than an hour late.
- **Water tariffs.** Pick water as a service, then your country, supplier and plan from the tariff store. It has its own device, one meter in m³ or litres, and a tab on the bundled dashboard. Stepped prices and bills of two months or longer are followed. Water plans are not ranked against each other, and the Assist tools answer for electricity and gas only.
- **Price steps for a utility of your own.** A price can now change with how much is used in a bill, such as one price for the first 8 m³ and a lower one after that. Add the steps from the **Timed rates** menu, or on a price change with **Change the price steps of this price change**. `set_rates` takes them as `tiers` and `get_rates` gives them back. A utility has timed rates or price steps, not both. Contributed by [@drake69](https://github.com/drake69) in [#331](https://github.com/macuistin/ha-utility-tariffs/pull/331).
- **A warning before a peak raises your bill.** On a plan that charges for your highest power, **Peak demand warning** turns on while the half hour or hour in progress is heading for a new peak that costs money. It says how much, and what power to stay under until when. **Peak demand this bill period** shows the peak so far, and **Peak demand limit** sets a peak you accept. It needs an import meter that updates every minute or so. A plan with no such charge gets none of this.
- **Blueprints.** Three ready-made automations charge the car, heat the water or run an appliance in the cheapest hours of your electricity plan, and a fourth sends the peak warning. Import one from [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#cheapest-hours-blueprints).
- **Plans compared over up to a year.** Plans are priced over your last 3, 6 and 12 bills too, as your history holds them. **Compare plans over** sets which range the dashboard, the tile and the repair about a cheaper plan use. It starts on the longest one, so the repair may name another plan than before. **Plan rank** and **Cheapest plan saving** still use the last bill.
- **Cost and saving over 30 days, 365 days and today.** New sensors price the recorded history, with `days_covered` and `coverage` so a short history is never passed off as a full one. The 30-day cost and saving are on by default. The others are off until you enable them.
- **Pick your selling tariff.** Where the store holds export tariffs for your country, the Electricity tariff page has a **Selling price** page: choose what you are paid for exported power, and the day that contract started. It is not offered for your own rates or for a plan made of a network and a supply part.
- **Edit your own rates without typing them again.** Configure, Tariff has **Edit my rates**, and the form starts from the rates you have. The timed rates are listed, and each can be changed or removed. The **Timed rates** menu also has **Timed export prices**, for an export price that changes by time of day.
- **A price when a plan has just run out.** When the store holds no price for today and no plan took over, the last price is shown for up to 31 days. It is marked: Tariff status says the plan is no longer offered, a repair is raised, and the price sensors carry `out_of_date` and `last_priced_day`.

**Changed**

- **Tariffs are read through a maintained service.** The files come from the service first and from the store when the service cannot give them, so a service that is down changes nothing. The nightly read is spread over an hour from five past midnight, and saved files nobody has needed for a month go once the folder is over 100 MB.
- **One entry only.** Home Assistant offers the integration once. Extra utilities are still added inside that entry. An install that already has one is not changed.
- **Changed own rates ask for their first day.** Days before it keep the old rates. If you are only correcting a mistake, say so and the new rates apply to every day.
- **A new icon and logo**, and the integration is listed under Energy prices and Meters and monitoring.

**Fixes**

- **A price that steps with the units used is right day by day.** Each day was priced as if the bill started again that morning, so every day cost the first step's price, and the forecast stayed on the step reached. A day now costs what it added to the bill, and the forecast goes through the steps still to come.
- **A price change inside a bill counts from its own day in the savings, in the cheap electricity used this bill period and in `check_bill`.** They priced the whole period at the latest prices, while the bill did not.
- **A gas meter in cubic metres can be used.** Choose a sensor in m³, ft³ or CCF and fill in the energy in 1 m³ of gas, from your bill. A meter already in kWh needs no change.
- **Typed-in gas and water rates can be priced per m³.** Gas asks whether your price is per kWh or per m³. Water is per m³, where it used to be taken as per kWh. Own water rates saved earlier are now read as per m³. If you change between a price per kWh and one per m³, energy used before the change is left out of the bill so far.
- **Meters in ft³, CCF, gallons, MJ and GJ are read.**
- **The cost of each unit used says m³ for water.** It was labelled per kWh. Home Assistant may ask you to confirm the changed unit in its statistics.
- **A moved price change keeps its own prices.** Changing the start day of a price change of a utility of your own used to replace its timed rates with those in force on the new day. Contributed by [@drake69](https://github.com/drake69) in [#331](https://github.com/macuistin/ha-utility-tariffs/pull/331).
- **The region list only offers regions with a plan.** Choosing a region with no plan used to end the setup.
- **Plans closed to new customers are no longer suggested** in **Plan rank**, **Cheapest plan saving** and the repair that names a cheaper plan. If you are on such a plan you keep it, and you can still choose it in setup.
- **Configure now saves changed own rates.** It used to drop them without a message.
- **Changing plan twice from the same day keeps the plan from before that day.**

## 1.11.0b8

This beta gives plans on a half-hourly price feed a bill, puts right the daily costs and the forecast of a price with steps, and shows the value of every bar on the dashboard. If you are on such a plan, compare the last bill with your supplier's and say if a figure looks wrong.

**Added**

- **Choose the look of the bundled dashboard without YAML.** **Edit dashboard** now opens a form with **New look** and **Classic look**. Before, it only offered to take control, which stops the dashboard following your tariffs. **Take control** is still there, under the three dots of the form.
- **Every chart shows its values.** Point at a bar or tap it to see its day or hour and the amount, on the bundled dashboard and in the tile's breakdown. The arrow keys work too. The charts of days and hours have a scale beside them.
- **Saved each day marks the best and the worst day**, each with its amount.
- **A bill for plans on a half-hourly price feed**, such as Agile Octopus. **Bill so far**, **Last bill**, the savings and today's cost are priced half hour by half hour from the published prices, and the dashboard shows the bill pages for these plans. Energy whose price is not published yet is left out and counted in the new `half_hours_waiting` attribute, and `complete` says whether any is waiting. The bill is unknown while more than 48 half hours wait. A repair tells you when prices are more than an hour late.

**Fixes**

- **A price that steps with the units used is right day by day.** Each day was priced as if the bill started again that morning, so every day cost the first step's price, and the forecast stayed on the step reached. A day now costs what it added to the bill, and the forecast goes through the steps still to come. The dashboard and the tile show the forecast and the days of such a bill again.
- **A price change inside a bill counts from its own day in the savings, in the cheap electricity used this bill period and in `check_bill`.** They priced the whole period at the latest prices, while the bill did not.
- **Today, hour by hour names whole hours.** A bar said 10:01 to 11:01.
- **The tile draws the last bill once.** Its bar was there twice among the earlier bills.

## 1.11.0b7

This beta gives the bundled dashboard a new look, compares plans over up to a year, and brings back the prices and tiles of a half-hourly tariff with a meter. Tell us if a figure on the new dashboard looks wrong, or if a translation reads badly.

**Added**

- **A new look for the bundled dashboard.** It matches the tariff tile: what you are paying right now on top, then pages for prices, your home, your bills and your plan. Every earlier bill opens line by line and day by day, and the bill by bill chart shows what each would have cost without solar and a battery, with what selling paid you. You get it after updating and reloading the page. Page addresses you saved still work. To keep the earlier look, add `look: classic` under `type` in the dashboard's YAML. A copy you pasted does not change. See [the dashboard page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/examples/README.md).
- **Plans compared over up to a year.** Plans are now priced over your last 3, 6 and 12 bills too, as your history holds them. **Compare plans over** sets which range the dashboard, the tile and the repair about a cheaper plan use. It starts on the longest one, so the repair may name another plan than before. **Plan rank** and **Cheapest plan saving** still use the last bill.
- **The tile and the dashboard speak ten languages.** Danish, Dutch, French, German, Irish, Italian, Polish, Portuguese and Spanish join English. They follow the language of the user. The translations were not written by native speakers, so tell us about a wrong one.

**Fixes**

- **A tariff with half-hourly prices and a meter works again.** The price sensors were missing and no tariff tile was shown when an import meter was set on such a tariff. The prices and tiles are back. Its bill is not worked out yet, so those sensors are unknown.
- **The tile waits for the meter.** After a restart it said nothing was being used until the meter moved. It now shows the price and says it is waiting.
- **The tile no longer guesses where a bill with price steps is heading.** The figure was too high, because each day was priced from the first step.
- **The lowest and highest price are marked on the right hour** in the tile's price chart when they fall late in the day.

## 1.11.0b6

This beta adds a tariff tile for your dashboard, price steps for your own utilities, own rates you can edit, gas and water priced per m³, a warning before a peak raises your bill, and blueprints that run things in the cheapest hours. Tell us if the tile shows a figure that looks wrong, or if a bill looks wrong after changing your own rates or their unit.

**Added**

- **A tariff tile for any dashboard.** Add the **Utility Tariffs tile** card to see what a tariff is costing you right now, or for gas and water what today has cost. Tap it for the detail: prices today and tomorrow, the cost of each hour, this bill and the last one. It is in English only for now. See [the tile page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/tile.md).
- **Price steps for a utility of your own.** A price can now change with how much is used in a bill, such as one price for the first 8 m³ and a lower one after that. Add the steps from the **Timed rates** menu, or on a price change with **Change the price steps of this price change**. The amounts are in the unit of the utility. `set_rates` takes them as `tiers` and `get_rates` gives them back. A utility has timed rates or price steps, not both. Utilities already set up are not changed. Contributed by [@drake69](https://github.com/drake69) in [#331](https://github.com/macuistin/ha-utility-tariffs/pull/331).
- **Blueprints for the cheapest hours.** Three ready-made automations charge the car, heat the water or run an appliance in the cheapest hours of your electricity plan, in time for when you need it. Import one from [the features page](https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/features.md#cheapest-hours-blueprints).
- **A warning before a peak raises your bill.** On a plan that charges for your highest power, **Peak demand warning** turns on while the half hour or hour in progress is heading for a new peak that costs money. It says how much, and what power to stay under until when. **Peak demand this bill period** shows the peak so far, and **Peak demand limit** sets a peak you accept. There is a blueprint that sends the warning. It needs an import meter that updates every minute or so. A plan with no such charge gets none of this.
- **Edit your own rates without typing them again.** Configure, Tariff has **Edit my rates**, and the form starts from the rates you have, in Reconfigure too. The timed rates are listed, and each can be changed or removed.
- **Export prices by time of day in your own rates.** After the main rates, the **Timed rates** menu has **Timed export prices**: add a price for certain hours, such as an evening price, and the export rate covers the rest of the day. Where two overlap, the highest applies.

**Changed**

- **Needs the tariff library 0.20.0**, which Home Assistant installs on the next restart.
- **The hours of a shape can be changed as you type its price.** The peak and off-peak shape used to add a peak from 17:00 to 19:00 without asking, and a second rate named Peak was then refused.

**Fixes**

- **A gas meter in cubic metres can be used.** The gas meter pages only took a sensor in kWh, so a meter that counts m³ (or ft³ or CCF) could not be picked. Choose it now and fill in the energy in 1 m³ of gas, from your bill, or 12.5 for Japanese city gas. Gas prices stay per kWh. A meter already in kWh needs no change.
- **Typed-in gas and water rates can be priced per m³.** Gas asks whether your price is per kWh or per m³. Water is per m³, where it used to be taken as per kWh and could not read a water meter. Own water rates saved earlier are now read as per m³. If you change between a price per kWh and one per m³, energy used before the change is left out of the bill so far, because it was counted in the other unit.
- **Meters in ft³, CCF, gallons, MJ and GJ are read.** Volumes are converted to the m³ or litres of the price, and MJ and GJ to kWh.
- **The cost of each unit used says m³ for water.** It was labelled per kWh. Home Assistant may ask you to confirm the changed unit in its statistics.
- **A moved price change keeps its own prices.** Changing the start day of a price change of a utility of your own used to replace its timed rates and price steps with those in force on the new day. It now keeps its own and only the day moves. Contributed by [@drake69](https://github.com/drake69) in [#331](https://github.com/macuistin/ha-utility-tariffs/pull/331).
- **A price change added before a later one matches its page.** The page starts from the latest prices, but the timed rates and price steps were taken from the day the change starts, so the two could be mixed. All of them now come from the latest prices. `set_rates` still copies the ones in force on its day.
- **The region list only offers regions with a plan.** In a country sold by region, such as Japan, choosing a region with no plan used to end the setup. Those regions are no longer listed, for water, gas and electricity. A country with no plan at all is not listed either. A plan you already follow is not changed.
- **Plans closed to new customers are no longer suggested.** A plan the supplier has stopped selling is left out of **Plan rank**, **Cheapest plan saving** and the repair that names a cheaper plan. If you are on such a plan you keep it, with its prices and its place in the ranking, and you can still choose it in setup.
- **Configure now saves changed own rates.** It used to drop them without a message.
- **Changed own rates ask for their first day.** Days before it keep the old rates. If you are only correcting a mistake, say so and the new rates apply to every day.
- **Changing plan twice from the same day keeps the plan from before that day.**
- **A rate with a name already used says so**, instead of only that the rates cannot be used.

## 1.11.0b5

This beta adds water tariffs and a selling price you can pick, and shows the last price when a plan has just run out. Tell us if a price or a bill looks wrong.

**Added**

- **Water tariffs.** Pick water as a service, then your country, supplier and plan from the tariff store. It has its own device, one meter in m³ or litres, and a tab on the bundled dashboard. Stepped prices and bills of two months or longer are followed. Set the month a two-month bill starts in on the Bills page. Water plans are not ranked against each other, and the Assist tools answer for electricity and gas only.
- **Pick your selling tariff.** Where the store holds export tariffs for your country, the Electricity tariff page has a **Selling price** page: choose what you are paid for exported power, and the day that contract started. It is not offered for your own rates or for a plan made of a network and a supply part. A price that changes with the age of the contract changes on its day.
- **A price when a plan has just run out.** When the store holds no price for today and no plan took over, the last price is shown for up to 31 days, after a restart and on a new setup too. It is marked: Tariff status says the plan is no longer offered, a repair is raised, and the price sensors carry `out_of_date` and `last_priced_day`.

## 1.11.0b4

This beta updates the tariff library. Nothing you see should change. Tell us if a price or a bill does.

**Changed**

- **Needs the tariff library 0.17.0**, which Home Assistant installs on the next restart. The library can now price by consumption tiers. The integration does not offer them yet.

## 1.11.0b3

This beta fixes three faults found in 1.11.0b2. Tell us if a bill or the history looks wrong after changing plan.

**Fixes**

- **Changing to a plan in another time zone and back keeps the energy history.** The days saved under one zone were dropped when a plan in another read them. They are now kept and come back with the zone.
- **The 30-day, 365-day and today costs show unknown, not an error, for a plan with a connected load charge and no load set.**
- **Home Assistant no longer warns about a blocking call at start-up** from reading the tariff library's version.

## 1.11.0b2

This beta reads tariffs through a maintained service, with the store behind it. Tell us if a plan or a price stops updating.

**Added**

- **Reads tariffs through a maintained service.** The files come from the service first and from the store when the service cannot give them, so a service that is down changes nothing. This needs the tariff library 0.16.0, which Home Assistant installs on the next restart.
- **Spreads the nightly read over an hour from five past midnight** for an installation that reads through the service, so installations do not all ask at five past midnight.
- **Keeps the saved tariff files small.** After the nightly read, files nobody has needed for a month go once the saved folder is over 100 MB. A deleted file is read again if it is asked for.

## 1.11.0b1

This beta adds cost and saving sensors over 30 days, 365 days and today, a new icon and logo, and a few Home Assistant listing changes. Tell us if a cost or saving over a window looks wrong, or if a short history is shown as a full one.

**Added**

- **Cost and saving over 30 days, 365 days and today.** New sensors price the recorded history over a window of days, with `days_covered` and `coverage` so a short history is never passed off as a full year. The 30-day cost and saving are on by default. The others are off until you enable them. Nothing changes in your setup.
- **Listed under Energy prices and Meters and monitoring.** The integration now says which categories it belongs to, so it is easier to find in the Home Assistant integration list and the Marketplace. Nothing changes in your setup.

**Changed**

- **One entry only.** The integration now declares `single_config_entry`, so Home Assistant offers it once. Extra utilities are still added as subentries inside that entry. An install that already has one entry is not changed.
- **New icon and logo.** The integration has a new mark: an open ring with a house in its opening, on teal. A second logo with white lettering is used on dark themes. Nothing changes in your setup.

## 1.10.1

This release prices a seasonal plan by the month of the bill where the utility bills that way, and follows announced events and day classes. It also adds day class sensors, energy and cost by band on the bill, a bill check against your meters, usage import from a CSV file and two price alert blueprints. Restart Home Assistant after the upgrade, with internet access once, so it installs the new tariff library.

**Added**

- **Day class sensors.** A plan whose prices depend on a class the supplier announces for each day (a colour, a critical-peak day) has Day class today and Day class tomorrow. They show the class, `standard` for a day with none, and unknown until the day is announced.
- **Energy and cost by band on the bill.** Bill so far has a `bands` attribute: the kWh imported and the energy cost in each band (for example peak, day and night), added over every part of the bill. A plan with a tier table shows the kWh and no cost.
- **Standing charge in the plan's own period.** The Standing charge sensor keeps its daily figure and now has `billing_period_months` and `per_billing_period`, the amount a full bill period carries. A plan billed monthly shows its monthly charge, a plan billed every two months shows the two-month charge.
- **Import usage from a CSV file.** The `import_usage` action fills half hours of your history from rows of `start,end,kwh` (and `flow`, import or export), such as a supplier's usage download or a few bills. Each row is spread evenly over the half hours it covers. A date alone starts at midnight and the end is not included, so one bill is `2026-10-01` to `2026-11-01`. Give the text as `csv`, or a `file` in a folder Home Assistant allows, such as `www`. Half hours the meter booked live are never touched, and a second import replaces the first. It needs an import meter set in the options.
- **Price alert blueprints.** A low price alert and a high price alert, for the automation editor. Pick the rating sensor, the ratings to act on and your own actions, with the price and a ready message to use in a notification. They are in `blueprints/automation/utility_tariffs/` and imported by address (see the features page).
- **Cheapest hours that need not touch.** The `find_cheapest_slots` action finds the cheapest (or dearest) slots that add up to a length of time in the next two days of prices. `mode: separate` takes the cheapest slots wherever they fall, such as the cheapest three hours of the night for a pool pump. `mode: continuous` takes one unbroken stretch. A minimum or maximum price, a latest end and a tie rule are optional. The answer lists each run to switch on and off, with the cost and average price. Translations are a first translation without a native reviewer.
- **Check a bill against your meters.** The `check_bill` action takes a bill's first day, last day and total (and the kWh it states, if you like) and prices the same days from your meters at your plan's prices, with the standing charge shared by those days. It returns both totals, the difference in money and percent, the difference in kWh and whether it is over the threshold you set (10% by default). With `notify` it also creates a notification. A bill the meter history covers by less than 95% of its time is returned unmatched with no figures, so a part month is never scaled by a guess. It prices under the plan you follow now.

**Fixes**

- **A seasonal price set by the month of the bill.** Some utilities charge a season's price on a whole bill by the month the bill is for, so a bill read in early December pays the winter price on its November days too. A plan the store marks this way is now priced like that in Bill so far, Last bill and the price of the next kWh on a tier table. Before, each day was priced by its own month, and a bill that crossed into the season came out lower than the utility's. The price now and the price charts still go by the day. Needs the tariff library 0.14.0, which Home Assistant installs with this update.
- **Plans priced by announced events or day classes.** A band that applies only during announced events was priced as an ordinary day. The prices and the bill now follow the store's announced events, so an event or a coloured day is priced at its own rate.

## 1.10.0

This release shows where your bill is on a tier table, prices the Energy dashboard cost by tier step, adds dated price changes for a utility of your own, and bills a network plan and a supply plan together. Tell us if a bill, a saving or a price looks wrong.

**Added**

- **Where your bill is on a tier table.** On a plan whose price steps with the kWh used in a bill, Import price and Bill so far say which step you are on, the kWh used, the kWh left before the next step and the price after it. It needs the import meter set in the options.
- **Dated price changes for a utility of your own.** A price change carries the day it starts, so earlier bills and prices keep the prices then in force. Open **Change this utility**, then **Prices over time**. The `set_rates`, `remove_rates` and `get_rates` actions do the same from an automation. A change can carry its own timed rates. The custom utility dashboard tab shows a **Price changes** card.
- **A network plan and a supply plan together.** Setup and Configure ask for the network plan, then the supply plan, with an area for each. The price sensors, the bill, the last bill, the savings and the Energy dashboard cost add the two plans. The cheap-share figure, the tier steps of the cost statistics and the **Tariff history** sensor still follow the network plan alone.
- **A Standing charge sensor, and `price_parts`.** The sensor shows the fixed charge for each day. Import price and Export price split the price into energy, levies, discounts and taxes.
- **Two repairs.** One warns when the whole home meter counts less than the import meter. The other finds one sensor saved as two energy meters.
- **The `source_url` attribute is back on the Tariff summary sensor.** It holds the page of the plan's country on powercompare.org.
- **Translations** of the dated price change pages into Danish, German, Spanish, French, Irish, Italian, Dutch, Polish and Portuguese. They are a first translation without a native reviewer.

**Changed**

- **Configure refuses one sensor for two meters.** The error names the sensor and keeps what you typed. Settings saved before stay as they are, so check them if your savings look wrong.

**Fixes**

- **A plan that ends is followed to the plan that took over** (`replaced_by`), from the day the old one ended. Earlier days keep the old plan. With no successor, a repair asks you to choose a plan.
- **A closed bill of a utility of your own is priced under the prices of each day,** so the total matches what you were billed.
- **The Energy dashboard cost follows a tier table.** Each kWh is priced at the step it fell in, and the history is repriced the next time it is written.
- **A saved tariff file that no longer passes no longer stops setup.**
- **The unpriced energy in the cost statistics is counted once.** Two writes that overlapped could count the same energy twice in the warning and in the diagnostics. Nothing to do on upgrade.

## 1.10.0b5

This beta prices a closed bill under the prices of each of its days, lets a dated price change carry its own timed rates, adds the savings of a network plan and a supply plan together, and follows an ended plan to the plan that took over. Tell us if a bill that crosses a price change still totals wrongly, or if a pair of plans shows a wrong saving.

**Fixes**

- **A plan that ends is followed to the plan that took over.** When the store says a plan has ended and names the plan that took over (`replaced_by`), your tariff moves to that plan from the day the old one ended, in the same area. Earlier days keep the old plan, as after Reconfigure, and a repair names both plans. Several ended plans can name the same one. With no successor, or no area that fits, nothing changes and the repair asks you to choose a plan, as before. Nothing to do on upgrade.
- **A closed bill of a utility of your own is priced under the prices of each day.** When a dated price change fell inside the last bill, or inside an earlier bill, the Last bill sensor priced the whole bill at today's prices. It now prices each day under the set of prices in force on it, so the total matches what you were billed. The saving and cheap-share figures still use today's prices for the whole period, as the changelog of 1.8 says. Nothing to do on upgrade.

**Changed**

- **The savings and the cost statistics follow a network plan and a supply plan together.** Where you follow a pair of plans, the saving this bill period, its solar and battery parts and the saving on each day of the bill are the savings on each plan added, and the Energy dashboard cost adds the supply plan's standing charge to the network plan's. The cheap-share figure, the tier steps of the cost statistics and the **Tariff history** sensor still follow the network plan alone. Nothing to do on upgrade. Part of #126.
- **The dated price change pages, errors and actions are translated** into Danish, German, Spanish, French, Irish, Italian, Dutch, Polish and Portuguese, with the repair that says a plan moved to its successor. They are a first translation without a native reviewer, so tell us where a phrase reads badly. The rest of the pages of a utility of your own are still in English. Nothing to do on upgrade. Part of #153.

**Added**

- **Timed rates in a dated price change.** The `set_rates` action accepts `periods`, a list of timed rates that replaces those of the change. Left out, a new change copies the timed rates in force that day, and an empty list clears them. The **Add a price change** and **Edit a price change** pages have a switch, **Change the timed rates of this price change**, that opens a menu to add a timed rate or remove them all. Nothing to do on upgrade. Part of #153.

## 1.10.0b4

This beta adds dated price changes for a utility of your own, and bills a network plan and a supply plan together. Tell us if a price change does not take effect on its day, or if a pair of plans bills a wrong total.

**Added**

- **Dated price changes for a utility of your own.** A price change carries the day it starts, so bills and prices before it keep the prices then in force. Open **Change this utility**, then **Prices over time**, to add, edit or remove a change. A change can start in the past, today or the future, and a utility holds up to 100. A change up to today rebuilds the price statistics, the cost statistics and the bill from its first affected day, with no reload. Setup also offers **Add a later price change**. Three actions do the same from an automation: `set_rates`, `remove_rates` and `get_rates`. They refuse a plan followed from the store. **Change this utility** now opens a menu first. Nothing to do on upgrade: a utility keeps its prices as its first prices. Part of #153. The price sensor of such a utility has a `price_changes` attribute, and the custom utility dashboard tab shows a **Price changes** card with a table of them, drawn with a standard card.

**Changed**

- **The bill so far, the last bill and the days of a bill add the supply plan to the network plan.** Where you followed a network plan and a supply plan, each plan is billed on its own, with its own price changes and discounts, and the totals are added. Both plans bill the days you set in Configure, else the supply plan's. The lines of both plans show in the bill. The savings, the insights and the Energy dashboard cost still follow the network plan alone.

**Changed**

- **The price sensors add the supply plan to the network plan.** Where you followed a network plan and a supply plan (Norway, Denmark and the like), Import price, Next price change, the cheapest window and the price lists now hold the two prices added, from the two plans' rates and revisions. The rate band names show both plans' bands when the supply plan has more than one. The sensors for each rate band are not made for a pair, because a band has two rates. The bill, the savings and the Energy dashboard cost still follow the network plan alone. A plan with one plan is unchanged.

**Added**

- **A warning when the whole home meter counts less than the import meter.** A home uses at least what it imports, so a home meter that counts clearly less over the last whole days is probably the wrong sensor, and the savings are wrong. The warning is a repair that names the sensor and points to Energy meters in Configure. It clears once the home meter counts what the home used. It needs three whole days with both meters, and is not raised for a home with a battery charge meter. Nothing to do on upgrade unless it appears.
- **A supply plan page in countries that sell the network and the supply apart.** Setup and Configure now ask for the network plan first, then the supply plan, and an area for each where the plan has areas. Both are saved. They are not priced together yet, so the bill and the prices still follow the first plan alone. A plan that is a whole bill, and every plan already followed, are unchanged.
- **A Standing charge sensor.** It shows the fixed charge for each day, with tax and discounts applied, and zero for a plan with none. It needs no meter. Nothing to do on upgrade.
- **The Import price and Export price sensors show `price_parts`.** It splits the price into energy, levies, discounts and taxes. It is left out on a price feed and on a tier table.
- **A repair for one sensor saved as two energy meters.** Configure already refuses it. This finds an install saved before it did. The repair names the sensor, says to open Energy meters and Battery in Configure, and clears itself once each meter has its own sensor. Nothing to do on upgrade unless the repair appears.

## 1.10.0b3

This beta mends a setup that fails with "source: needs an id and an https url". Tell us if a plan still fails to load. It needs tariff library 0.12.2, which Home Assistant installs by itself.

**Fixes**

- **A saved tariff file that no longer passes no longer stops setup.** The integration keeps a copy of the files it reads. When the tariff store corrected a file, a copy saved earlier could keep failing until the saved index was a day old. The library now reads the store's indexes again once and uses the corrected file. Nothing to do on upgrade.

## 1.10.0b2

This beta prices the Energy dashboard cost by the tier step each kWh fell in. Tell us if a cost looks wrong. It needs tariff library 0.12.1, which Home Assistant installs by itself.

**Added**

- **The `source_url` attribute is back on the Tariff summary sensor.** It holds the page of the plan's country on powercompare.org. It no longer names where the figures were read. A template that used it works again. It needs the library from the same release, which Home Assistant installs by itself.

**Fixes**

- **The Energy dashboard cost follows a tier table.** On a plan whose price steps with the kWh used in a bill, the import cost statistics priced every kWh at the last step, so the first step was costed too high. Each kWh is now priced at the step it fell in, counted from the first day of the bill and started again on the next bill. The history is repriced the next time it is written, which happens at start and after a history fill. Plans with no tier table are unchanged.

**Changed**

- **Configure refuses one sensor for two meters.** On Energy meters and Battery, choosing the same sensor for more than one meter now shows an error that names the sensor, and keeps what you typed. A whole home meter set to the import sensor made solar look like a cost. Settings you saved before stay as they are, so check them if your savings look wrong.

## 1.10.0b1

This beta shows where your bill is on a tier table. Tell us if a step, a price or a number looks wrong.

**Added**

- **Where your bill is on a tier table.** On a plan whose price steps with the kWh used in a bill, Import price and Bill so far now say which step you are on, the kWh used in the bill, the kWh left before the next step and the price after it. The bill dashboard shows it in a line under the price. A plan with no steps shows nothing extra. It needs the import meter set in the options. Its text is in English for now.

## 1.9.0

**Update to this release.** The tariff store no longer names where each plan's figures were read, and older versions of the tariff library refuse its files. A home still on 1.8.0 or on the 1.9.0b1 beta can stop reading tariffs until it updates. This release needs tariff library 0.11.1, and Home Assistant installs it by itself.

It also carries what the 1.9.0 beta added: Import price follows the tier your bill has reached, an AI assistant for questions about your bill, and a dashboard tab for each utility of your own. Tell us if a price or a bill looks wrong.

**Removed**

- **The `source_url` attribute of the Tariff information sensor.** The store no longer names where each plan's figures were read, so the attribute was empty or pointed nowhere. A template that used it needs to stop. Nothing else changes.

**Added**

- **Import price follows the tier your bill has reached.** On a plan whose price steps with the kWh used in a bill, such as a lower price for the first 1,000 kWh of the month, Import price is now the price of your next kWh. It starts on the first step and moves up when your import meter shows the bill period has passed the limit, and it starts again with each bill. It needs the import meter set in the options. Without one it stays as before, at the price of the last step. The day lists in its attributes and the band price sensors still show the last step. Thank you to BluThunder2k for the suggestion in [issue 237](https://github.com/macuistin/ha-utility-tariffs/issues/237), which also started the Florida plans in the store.
- **More in the diagnostics and a debug line for the tier price.** The diagnostics download now has the day the bill period started, the kWh counted in it and the price of the next kWh. With debug logging on, each refresh of a tier price writes one line with the same figures, so a report on a wrong price can be checked.
- **Ask an AI assistant about your bill.** An AI conversation agent can now answer "what is my bill so far", "how much have I saved", "what did it cost today", "how can I save money", "is my tariff the best one", "when is electricity cheapest" and "what is the price now", from your own figures. It uses seven read-only tools and works with Assist chosen in the agent's AI tools. Nothing is sent anywhere unless you pick a cloud assistant. See `docs/voice.md`.
- **A dashboard tab for each utility of your own.** The bundled dashboard now shows a tab for every custom utility, named and iconed as you set it. It has the bill so far (or the estimate when no meter is set), the price in its own unit such as SEK/L, its rate band and the next change. There is a pasteable copy in `docs/examples/custom-dashboard.yaml`. Reload a dashboard that is already open.

**Changed**

- **Needs tariff library 0.11.1.** The store's files no longer carry a source address, and older library versions refuse them. Home Assistant installs the newer library by itself when it updates the integration.

## 1.9.0b1

This beta adds utilities of your own and bills for them. Tell us if a price, a bill or a translation looks wrong.

**Added**

- **Utilities of your own.** Describe a utility the store does not hold, such as LPG, heating oil or water, with its unit, prices and an optional icon. A home can have several.
- **Bills for your own utility from its meter**, counted in litres, cubic metres, kilograms, items or kWh.
- **An estimated bill with no meter.** Give a typical use for gas or your own utility and an Estimated bill sensor says what this bill period would cost.
- **A dashboard tab for each tariff.** The bundled dashboard shows electricity and gas on tabs of their own, and a home with gas alone now gets a dashboard.
- Polish joins the other languages. The setup, options, entity names, service actions and repairs, the words in the attributes and the bill dashboard follow the language Home Assistant is set to. The translation was not written by a native speaker, so tell us about a wrong or clumsy phrase.

**Changed**

- Typed rates are always in the currency Home Assistant is set to, and the currency field is gone from the setup pages. If you typed rates in another currency, they are now read in Home Assistant's currency, without conversion.

**Fixes**

- **Meter use is kept when Home Assistant restarts.** The history was saved when a new half hour began, so a stop or a restart lost what the meters had counted since then, up to about half an hour. It is now saved when Home Assistant stops too. What a meter counts while Home Assistant is off is still not booked live.
- **Costs in the Energy dashboard are repriced when a late price arrives.** On a plan that follows a price feed, a day whose prices were not yet published was written with no energy cost and never revisited until a reload. The next refresh now starts again from the first day, up to a week back, whose prices were missing, so the day is repriced as soon as they arrive. The energy still without a price is logged as a warning.
- **Diagnostics show the energy with no price.** `energy_without_price_kwh` is what the last cost statistics write found with no price held. The docs no longer say such an hour is counted as free or left out: it costs only the standing charge until the price arrives.

## 1.8.0

This is the biggest release so far. It introduces a full bill dashboard, built to make use of everything the integration records about your energy and your tariff, and it overhauls how the bill is calculated to feed it.

**Highlights**

- **A full dashboard, with no setup.** A front page with seven pages behind it: the bill line by line, day by day and bill by bill, ways to pay less, what solar and a battery saved, the best time to use electricity, your tariff's history, how the home uses energy, and where your plan stands. Standard cards only, light and dark, phone and wide screen.
- **The bill calculation, overhauled.** Each day is priced on its own, under the plan and the prices in force that day. Every line of the bill is projected to the end of the period and set against the same line of the last bill. The last bill and up to twelve before it are priced from the history. A change of plan or supplier is remembered, and a discount ends on its day.
- **It tells you what to do.** A new sensor puts a monthly figure on each way to pay less that the last four weeks show.
- **Costs in the Energy dashboard**, with the standing charge in them.
- **Nine languages**, on the dashboard as well as in the settings.

Twelve betas went into it. Tell us if a price, a bill, a saving or a translation looks wrong.

**Added**

- **Bill dashboard with no setup.** Add a dashboard and choose **Utility Tariffs** under Community dashboards, or use `strategy: type: custom:utility-tariffs`. The front page shows the bill so far with where it is heading, what the home costs at this moment, and a tile for each page behind it: **This bill**, **Save money**, **Savings**, **Best time**, **Tariff history**, **Efficiency** and **Plan**. It is built from the entities your install has, uses only standard cards, follows a light or a dark theme and leaves out what needs a meter you have not set. The pasteable example is `docs/examples/bill-dashboard.yaml`.
- **This bill** shows the bill line by line with what each line is heading for and the same line of the last bill, every day of the period as a bar split by rate, and each earlier bill the history holds, named by the day it closed, with the running bill last.
- **Last bill**: what the bill period before this one cost, with its dates, lines and days, and up to twelve earlier bills in `bills`.
- **Cost rate**: what the home costs right now, in the plan's currency per hour. **Export credit this bill period**: what the energy you exported has earned.
- **Solar savings this bill period** and **Battery savings this bill period** split the saving by source. They need the battery discharge and charge meters.
- **Possible saving a month**: what the ways to pay less found in the last four weeks are worth. A battery that ran out before the dear rate ended, the load that is always on, and dear-rate use that could move to the cheapest rate.
- **Cost per unit used this bill period**: the bill divided by the energy the home used, with where that energy came from, the always-on load hour by hour and the grid spend by day and hour.
- **Tariff price changes**: how many times the store holds your plan's prices changing in the last three years, with each set of prices.
- **A change of plan or supplier is remembered.** Reconfigure asks for the first day on the new plan. Days before it keep the plan and prices they were billed at, and the dashboard shows both plans with what the change has saved.
- **Discounts that end.** Set **Signed up on** and **What you have or do** in the bill dates options, and a plan whose discount lasts a set number of months moves to the standard rate on the day it ends. A repair appears 14 days before, and the plan ranking prices the year ahead with each discount while it lasts.
- **Cost statistics for the Energy dashboard.** With an import meter set, the cost of imported energy and the credit for exported energy are written as long-term statistics, `utility_tariffs:<plan>_import_cost` and `utility_tariffs:<plan>_export_compensation`.
- **Price spike**, a binary sensor for a tariff on a half-hourly price feed, on while the price is at least twice the middle price for the time of day.
- The **Import price** and **Export price** sensors have `raw_today`, `raw_tomorrow`, `tomorrow_valid` and `forecast`, so a cheapest-hours blueprint, chart or charger that reads a day's price list can read these sensors. The band sensors say when each band is in force and what makes up its price, and **Price level** has `low_at_or_below`, `high_at_or_above` and `periods`.
- **Plan rank** says where your plan stands in words (`standing`, `summary`) and has the last whole bill line by line on each listed plan (`plan_lines`). The dashboard sets your last bill against the cheapest other plan.
- German, Spanish, Italian and Dutch join French, Danish, Portuguese and Irish. The bill dashboard and the words in the attributes follow the language Home Assistant is set to. The translations were not written by native speakers, so tell us about a wrong or clumsy one.
- The diagnostics download holds each recorded day's energy totals for the last 62 days.

**Changed**

- The tariff library is required as a range (`utility-tariffs-lib>=0.9.1,<1.0`) instead of one exact version, so two integrations that use it agree on one copy.
- **Last bill** is priced under the plan followed in that period, where a change of plan is remembered.

**Fixes**

- A meter that reports only now and then had its energy thrown away when a step was over about 1.7 kWh. A step is now judged over the time since the meter's value last changed, up to an hour.
- A meter set in the options after the others had no energy for the days already counted. Those days are filled the next time Home Assistant starts.
- A day's solar share is held to what that day's meters leave over, so a meter that counts in steps of 0.1 kWh no longer shows solar on a day with none.
- The solar and battery split counts the grid energy that charged the battery. The battery's part was too high without it.
- **Export credit this bill period** and the cost statistics are no longer lost when the history reaches back before the plan's first revision in the store.
- A tariff on a half-hourly price feed no longer has band price sensors that only read zero.
- A rare failure to set up after a reload, when the saved copy of the tariff store was written twice at once, no longer happens.

**Upgrading**

- If the integration shows **Not loaded** after the update, update every integration that uses the tariff library to its latest version, then restart Home Assistant.
- The solar and battery savings sensors appear only when both **Energy taken out of the battery** and **Energy put into the battery** are set in the Battery options. Leftover ones are removed.
- The dashboard script is added to the dashboard resources on its own. A dashboard in YAML mode needs it added by hand, and the troubleshooting page says where.
- If you pasted the example dashboard, paste the new one from `docs/examples/bill-dashboard.yaml`. It no longer needs `apexcharts-card`.
- A plan changed before this release is not remembered: its earlier days are priced under the plan followed now, as before.

## 1.8.0b12

**Changed**

- **Bill by bill** on the This bill page of the bill dashboard names each bill by the day it closed, not the day it started, so a bill that ran from 16 October to 15 November is the 16 November bill. The list ends with the bill that is still running, under the day it will close: a dashed bar with the cost so far and how many of its days are priced. It is left out of the cost a day. If you pasted the example dashboard, paste the new one from `docs/examples/bill-dashboard.yaml`.

## 1.8.0b11

**Added**

- The bill dashboard shows its own words in the language Home Assistant is set to: Danish, German, Spanish, French, Irish, Italian, Dutch and Portuguese as well as English. Headings, tiles, the text in the pictures and the messages are translated. Dates, the lines of a bill and plan names stay as they are. The `summary` sentence of **Plan rank** follows the language too. The translations were not written by native speakers, so tell us about a wrong or clumsy one.

- **Bill so far** has a `rows` attribute: the bill line by line as a table that adds up, with what each line is heading for, the same line on the last bill, the change and a total row. **Last bill** says for each earlier bill whether it is `whole`, its `per_day` cost and whether it is on a `new_plan`, and has `bills_per_day`, the cost a day over the whole bills. **Line by line** and **Bill by bill** on the This bill page of the bill dashboard read them and look the same. None is kept in the history. If you pasted the example dashboard, paste the new one from `docs/examples/bill-dashboard.yaml`.

- **Cost per unit used** has a `spend` attribute: what the grid spend by day and hour adds up to and its worst hour of the week. **Grid spend by day and hour** on the Efficiency page reads it and looks the same.

- **Savings this bill period** has a `rows` attribute: the saving line by line as a table that adds up, with the battery's rows and a total row. A card or a template can show it as it is. **Line by line** on the Savings page of the bill dashboard reads it and looks the same. It is not kept in the history. If you pasted the example dashboard, paste the new one from `docs/examples/bill-dashboard.yaml`.

- The words the integration writes into attributes are in the language Home Assistant is set to: the total and battery rows of `rows` on **Savings this bill period**, and the rank and count words on the plan and tariff history sensors. They were always English. The sentences on the plan sensors and the text of the bill dashboard are still English.

**Fixes**

- A meter that reports only now and then had its energy thrown away. Its step was judged against the minute since it was last read, so a step over about 1.7 kWh looked like more than any supply could deliver and was left out of the bill. A step is now judged over the time since the meter's value last changed, up to an hour.

- **Where the home's energy came from** on the Efficiency page of the bill dashboard showed solar on days with none. A meter that counts in steps of 0.1 kWh puts a step of use in one half hour and its supply in the next, and each such half hour counted as solar. A day's solar is now held to what that day's meters leave over, and the rest goes to the grid and the battery. The `sources` attribute of **Cost per unit used** changes with it.

- A meter set in the options after the others had no energy for the days already counted live, because the fill from the statistics left those days alone. A battery charge meter added later left the battery charged for free on those days, so **Battery savings this bill period** was too high. Those days are now filled for that meter the next time Home Assistant starts, or when you run the fill again.

## 1.8.0b10

**Changed**

- **Line by line** on the Savings page is drawn in the same style as the bill's lines, and now adds up to **Saved this bill**: the value of the energy held in the battery and the battery's wear have rows of their own. The table's total and the figure above it could differ.
- **Always on, hour by hour** no longer paints the highest hour red. A planned night charge is not waste.
- The diagnostics download holds each recorded day's energy totals for the last 62 days, by series, so a figure that looks wrong can be checked.
- **Grid spend by day and hour** on the Efficiency page of the bill dashboard replaces **When the grid costs it most**. It now says what was bought at the dear rate in total, names the weekday and hour that cost most, and has a key for the colours.

## 1.8.0b9

**Changed**

- **Plan** on the bill dashboard says where your plan stands in words, with what the next plan would cost more or the cheapest would have saved, and shows each listed plan's difference from yours. **What if you switched** beside it sets your last bill line by line against the cheapest other plan.
- **Keep the battery for the dear hours** on the Save money page now says when the battery usually runs out and how many kWh that leaves to buy each time. With a battery charge sensor set, it also says on how many of those days the battery had been full, which tells a battery not filled overnight from one too small.
- **Possible saving a month** no longer counts one kWh twice. Energy bought after the battery ran out is the battery's to save, so it is left out of **Move a tenth of dear-rate use**. That figure, and the total, can be lower than before.
- **When the grid costs it most** on the Efficiency page now shows only what was bought at the dear rates, so a planned cheap-rate charge no longer shows as the dearest hour. A plan with one price shows all spend, as before.
- **Always on, hour by hour** is new on the Efficiency page: the power the home stays above in each hour of the day.
- **Last bill** is priced under the plan followed in that period, where a change of plan is remembered. It was priced under the plan followed now.
- **This bill** on the bill dashboard now compares line by line. Each line shows what it has cost so far, what it is heading for and the same line of the last bill, with the change and the lines that rose most on top. The bundled dashboard changes on its own. If you pasted the example, paste the new one from `docs/examples/bill-dashboard.yaml`.
- **Day by day** on the same page shows every day of the bill period as a bar split by rate, with the same day of the last bill marked, the days to come at the recent pace, the dearest and cheapest day, and a row for each day. It replaces the 14-day chart, so the dashboard no longer needs `apexcharts-card`.

**Added**

- **Bill by bill** is new on the This bill page of the bill dashboard: a row for each earlier bill the history holds, up to twelve, with what it cost and what that was a day. A bill the history holds only part of is faded and says how many days were recorded. **Last bill** has the same figures in a `bills` attribute, which is not kept in the history.
- **Plan rank** and **Tariff price changes** have a `standing` attribute, the state in words ("Cheapest of 14", "None on record"). The front page tiles of the bill dashboard show it, where they showed a bare number.
- **A change of plan or supplier is remembered.** When you choose a different plan (Settings, Devices & services, Utility Tariffs, the three dots, Reconfigure), the last step asks for the first day on the new plan. Days before it keep the plan and prices they were billed at. The bill period holding the change is priced in two parts, the last bill stays on the plan it was billed at, and **This bill** on the dashboard shows both plans with what each cost and what the change has saved so far. A plan changed before this release is not remembered: its earlier days are priced under the plan followed now, as before.
- **Plan rank** has `plan_lines`: the last whole bill line by line on each plan the ranking lists, by plan name. It is not kept in the history.
- **Cost per unit used** has `always_on_hours`, `dear_week` and `dear_hour`, and each `battery_empty` way of **Possible saving a month** has `stops_at` (minutes after midnight), `short_kwh` and, with a charge sensor, `filled_days`.
- **Bill so far** has `plans` (each plan the period was billed under, with its first day, its days and what it cost) and `switch_saving` (what the days since the change would have cost more on the plan before, empty when the period holds no change). **Last bill** has `plan`, the plan it was billed at.
- **Bill so far** has a `projected` figure on each of its `lines`: the line so far plus its average over the last seven whole days for the days left. The lines add up to `projected_bill`. It is empty until a whole day is recorded.
- **Bill so far** and **Last bill** have a `days` attribute: each recorded day of the period with its `total` and its `lines`, priced on its own. Neither is kept in the history.

**Fixes**

- **Saved this bill** on the Savings page no longer shows a doubled minus sign when the battery or solar part is a cost. A part that added to the bill shows with a plus.
- **Cheapest hours** on the Best time page shows the clock times of the window and how long until it starts or ends. The two tiles showed only "in 3 hours".
- **Saved each day** on the Savings page of the bill dashboard now shows each day's saving above its bar and the day of the month under it. The bars had no values.

## 1.8.0b8

This is a beta. The bill dashboard is rebuilt as a front page with a page behind each figure, and three sensors feed it: ways to pay less, what a kWh used really costs, and the plan's price changes. Tell us if a figure looks wrong.

**Changed**

- **The bill dashboard is new.** The front page shows the bill so far with where it is heading, what the home costs at this moment with today's prices as a strip, and a tile for each page behind it. Tap a heading or a tile to open **This bill**, **Save money**, **Savings**, **Best time**, **Tariff history**, **Efficiency** or **Plan**. The rings, bars and charts are drawn by standard cards and follow a light or a dark theme. If you use the bundled dashboard it changes on its own. If you pasted the example, paste the new one from `docs/examples/bill-dashboard.yaml`. After you change theme, reload the page once so the pictures take the new colours.

**Added**

- **Possible saving a month.** A sensor for what the ways to pay less found in the last four weeks are worth: a battery that ran out before the dear rate ended, the load that is always on, and dear-rate use that could move to the cheapest rate. Each is listed with the figures behind it. It needs an import meter and a week of recorded energy, and is unknown before that.
- **Cost per unit used this bill period.** The bill so far divided by the energy the home used, with where that energy came from, the average use a day, the always-on load and when the grid costs most. It needs the house consumption meter.
- **Tariff price changes.** How many times the store holds your plan's prices changing in the last three years, with each set of prices and what moved.

## 1.8.0b7

This is a beta. It fixes a blank **This bill and the last** card, cost statistics that were never written for a long history, and the leftover solar and battery savings entities. Tell us if a figure looks wrong.

**Fixes**

- **Solar and battery savings entities** that an install no longer has, because their meters are not set, are now removed instead of staying listed as unavailable and "no longer provided". They come back when you set the discharge and charge meters.
- **This bill and the last** was blank on the bill dashboard when a last bill existed, because the card used a template step Home Assistant refuses. It now shows the table. **Cost right now** and its graph also take the full width, so the tile no longer sits beside a blank area.
- **Cost and compensation statistics** were never written when the history reached back before the plan's first revision in the store, for example a year of history for a plan the store holds from a few months ago. Each hourly run stopped with "Cost statistics skipped, the prices could not be read". The days before the plan's first revision are now left out and the rest are written.

**Added**

- **More you can turn on.** When the bundled dashboard leaves out a card because its meter is not set, a folded note at the bottom lists each missing part with an example of what it would show, and which meters to set. For each meter it suggests the energy sensors on your install whose names fit, such as an export or battery charge sensor. The export credit needs an export meter, and the solar and battery saved tiles need the whole-home, battery discharge and battery charge meters. Nothing shows when no part is left out.

## 1.8.0b6

This is a beta. It puts the cost rate on the dashboard, fixes an export credit that stayed unknown, and fixes the solar and battery savings split. Tell us if a figure looks wrong.

**Fixes**

- **Solar and battery savings split.** The battery's part counted what it gave back but not the grid energy that charged it, so it was too high and solar's part too low, even negative. The split now needs a battery charge meter, a new optional meter in the Battery options, and prices each half hour as if there were no battery. The two sensors stay hidden until both the discharge and charge meters are set. The Energy dashboard's battery meter is suggested when you set up.
- **Export credit this bill period** stayed unknown when an old day in the history had no price revision in the store, for example a plan that began after those days. The cost statistics for the whole history are skipped, as before, but the export credit is now priced from the start of the bill period on its own.

**Added**

- **Right now on the bill dashboard.** The dashboard now starts with **Cost right now**, the cost rate sensor as a tile with its last six hours as a graph. It is the whole home's import less export, at the price in force, in the plan's currency per hour. The bill section also gains tiles for the export credit and for what solar and the battery each saved. A tile for a sensor you do not have, because its meter is not set, is left out of the bundled dashboard. The pasteable example shows them all.

**Upgrading**

- The solar and battery savings sensors disappear until you set **Energy put into the battery** in the Battery options. Set it to the meter of energy put into the battery, then reload.

## 1.8.0b5

This is a beta. It fixes a clash with another integration that uses the same tariff library, which could leave Utility Tariffs showing **Not loaded** after an update.

**Fixes**

- **The tariff library is now required as a range** (`>=0.9.1,<1.0`) instead of one exact version. Home Assistant keeps one copy of a package for every integration, so two integrations asking for different exact versions each put their own back, and one of them failed to load. Integrations that ask for the same range now agree on one copy.
- The troubleshooting page now explains **Not loaded** after an update and how to fix it.

**Upgrading**

- If the integration shows **Not loaded**, update every integration that uses the tariff library to its latest version, then restart Home Assistant.

## 1.8.0b4

This is a beta. It adds a bill dashboard that needs no setup, a live cost rate, the export credit and the saving split by solar and battery. Tell us if the dashboard does not load, or if a figure looks wrong.

**Added**

- **Bill dashboard with no setup.** Add a dashboard and choose **Utility Tariffs** under Community dashboards, or use `strategy: type: custom:utility-tariffs`. It builds the bill, savings and plan ranking view from the entities your install has, so a renamed device or entity needs no editing. The pasteable example is still there. The integration now also serves a small script for this and adds it as a dashboard resource.
- **Solar savings this bill period** and **Battery savings this bill period** sensors split the saving by source. They appear when a battery discharge meter is set and add up to the savings sensor.
- **Cost rate** sensor: what the home costs right now, in the plan's currency per hour. It is the import meter's power over the last five minutes at the price in force, less the export power at the export price, so a negative figure means you are earning. It needs no new option.
- **Export credit this bill period** sensor: what the energy you exported has earned so far this bill period, in the plan's currency. It needs an export meter in the options and updates a few minutes after each hour.

**Upgrading**

- The cost rate and the savings split need no new option. They appear once the meters they use are set: an import meter for the cost rate, an export meter for the export credit and a battery discharge meter for the savings split.
- The dashboard script is added to Lovelace resources on its own and removed with the last tariff you delete. A dashboard in YAML mode needs the script added by hand, and the troubleshooting page says where.

## 1.8.0b3

This is a beta. It adds discounts that end: the price after the discount, a repair before it ends, and a plan ranking over the year ahead. It moves to version 0.9.0 of the tariff library. Tell us if a discount end date, a price after it or a ranking looks wrong.

**Added**

- **Discounts that end.** Set **Signed up on** and **What you have or do** in the bill dates options, and a store plan whose discount lasts a set number of months moves to the standard rate on the day the discount ends. A discount that needs something you did not pick, such as a direct debit, is priced without it. For your own rates, the new **Months the discount lasts** field does the same for the discount you typed, and 0 keeps it for ever. The price sensors, the bill so far and the **Next tariff change** sensor all follow the end day. A plan with no such discount, or with no sign-up day, behaves as before.
- **Discount ending**: while a discount that ends is running, the Import price sensor has the attributes `discount_ends` and `standard_price`, and a repair appears 14 days before the end with the date and the price after it. Nothing is added for a tariff without such a discount.
- **Plan ranking over the year ahead.** When a discount ends inside the next twelve months, on your plan or on another, the ranking prices each plan with its discount while it lasts and at the standard rate after it. The summary says which plan is cheapest once the discounts end, and the rank sensor gains the attribute `priced_over`. With no discount that ends, the ranking is the same as before.

**Fixes**

- A rare failure to set up after a reload, when the saved copy of the tariff store was being written twice at the same time, no longer happens. The tariff library is now version 0.9.1.

**Upgrading**

- This needs the tariff library with discount terms (`utility-tariffs-lib` 0.9.1).

## 1.8.0b2

This is a beta. It adds the Last bill sensor and a day's prices on the price sensors for other tools. Tell us if a bill or a price list looks wrong.

**Added**

- **Last bill**, a new sensor with an import meter set: what the bill period before this one cost, priced from the history under the plan you follow now, with its dates, days priced, energy and bill lines as attributes. Use it to compare the bill so far or the projection with the last bill. It is unknown until the history holds a day of that period. The example dashboard gains a line for the last bill and the pace against it, the date of the next bill period, and a table of this bill and the last.
- The **Import price** and **Export price** sensors gain the attributes `raw_today`, `raw_tomorrow`, `tomorrow_valid` and `forecast`. The first two list the day's prices as `start`, `end` and `value`, as the Nordpool integration does, so a cheapest-hours blueprint or chart written for it can read these sensors. `forecast` lists the next 48 hours in the shape evcc takes from a custom tariff. The lists are not kept in the history. To use them, point the blueprint or chart at the price sensor.

## 1.8.0b1

This is a beta. It adds cost statistics for the Energy dashboard, more detail on the band and price level sensors, a price spike sensor, and German, Spanish, Italian and Dutch translations. Tell us if a statistic, a sensor or a translation looks wrong.

**Added**

- The French, Danish, Portuguese and Irish translations now cover the gas pages, the battery, bills, Tariff store and Configure pages, the Rebuild prices action and the store correction repair, which were still in English.
- Dutch translation of the setup, options, entity names, service actions and repairs. It has not had a native speaker's review yet.
- Italian translation of the setup, options, entity names, service actions and repairs. It has not had a native speaker's review yet.
- Spanish translation of the setup, options, entity names, service actions and repairs. It has not had a native speaker's review yet.
- German translation of the setup, options, entity names, service actions and repairs. It has not had a native speaker's review yet.
- With an import meter set, the integration writes the cost of your imported energy and the credit for your exported energy as long-term statistics, `utility_tariffs:<plan>_import_cost` and `utility_tariffs:<plan>_export_compensation`. Choose them in the Energy dashboard under "Use an entity tracking the total costs" and "total compensation", and the dashboard then shows a cost with the standing charge in it. Each hour is written after it ends, and the whole history is written again at every start, after a history fill and when you follow a different plan. A tiered, demand or capacity charge is not in the hourly figure.
- The **Import price: *band*** and **Export price: *band*** sensors now say whether the band is in force, until when, when it next starts and ends, the rules that put time into the band (clock times, weekdays, months, public holidays) and what makes up its price (energy, levies, discounts and taxes), as attributes.
- **Price spike**, a new binary sensor for a tariff on a half-hourly price feed. It is on while the price is high and at least twice the middle price for this time of day, so a load can be stopped when the price runs away from its usual level. A regular daily peak does not count.
- **Price level** gains `low_at_or_below`, `high_at_or_above` and `periods`: the price that counts as low and high among the prices known ahead, and today's and tomorrow's runs of low, mid and high, each with its start, end, lowest, highest and average price.

**Fixes**

- A tariff on a half-hourly price feed no longer has **Import price: *band*** and **Export price: *band*** sensors. Its price comes from the feed, so the sensor only ever read zero. Any that exist are removed.

## 1.7.0

This release handles a tariff the store has corrected, prices each day of a bill under the plan in force that day, lists and ranks only plans sold in your region, and moves to version 0.8.0 of the tariff library. Tell us if a price, a bill, a plan list or a ranking looks wrong.

**Added**

- When the store corrects a tariff it published wrongly, the saved history of the **Import price** and **Export price** sensors is written again from the first corrected day, so charts and the Energy dashboard show the right prices. Choose what happens under **Tariff store** in the options: rebuild automatically (the default), ask first with a repair, or leave the history alone. The new `utility_tariffs.rebuild_prices` action does it by hand from a day you give. A tariff priced from a half-hourly feed is not rebuilt, and a sensor or helper you built yourself from these prices is not rewritten.
- **Bill so far**, **Import this bill period** and the bill coverage price each day under the revision of the tariff that was in force on it, so a price change or a correction inside the bill period no longer reprices the days before it. The `lines` attribute adds the lines of every piece, so they still sum to the bill. The savings, cheap-share and bill summary figures still use today's prices for the whole period, so after a mid-period change they are not yet corrected day by day.
- A timed rate you type in can now apply on chosen days only, such as weekends, and can say how a public holiday is priced: as any other day, as a weekend day or as a Sunday. The holidays come from the store's calendar for your country. If the store has none for the year, the rate is priced on the days alone and the holiday rule is not applied.
- In a country whose plans are sold by region (Australia, Canada, Great Britain, Japan and the United States hold some), setup and Reconfigure ask which region you live in and list only the plans sold there. The area page is skipped when the region names the area. The plan ranking compares only plans sold in your region.

**Changed**

- The tariff library is now version 0.8.0. It reads an oil price week again after the source revises it, and it can read the store's new files for a network plan and a supply plan priced as one bill, which this integration does not use yet.

**Fixes**

- A followed plan that the store has ended or withdrawn no longer stops the whole integration loading after a restart. The other fuel loads as normal, and the fuel with the gone plan shows the repair that tells you to use Reconfigure to follow a plan that is on offer.
- **Plan rank** and **Cheapest plan saving** no longer compare your plan with a plan that prices only the network or only the supply of a bill, which always looked cheaper. A plan is compared only with plans of its own kind. The sensor attribute `plans_of_another_kind_left_out` counts the ones left out.
- When setup or Configure says the tariff store could not be read, the Home Assistant log now says why (the failing file or error), so the cause can be found.

**Upgrading**

- A plan you already follow has no region saved, so its ranking is unchanged. Use Reconfigure and pick your region to limit the ranking to plans sold there.
- Nothing else to do. No entity is added, renamed or removed.

## 1.7.0b4

This is a beta. It only adds detail to the log when the tariff store cannot be read.

**Fixes**

- When setup or Configure says the tariff store could not be read, the Home Assistant log now says why (the failing file or error), so the cause can be found.

## 1.7.0b3

This is a beta. It fixes three bugs in how plans are listed and ranked, and in what happens when a followed plan ends. Tell us if a plan list, a ranking or a restart looks wrong.

**Added**

- In a country whose plans are sold by region (Australia, Canada, Great Britain, Japan and the United States hold some), setup and Reconfigure ask which region you live in and list only the plans sold there. The area page is skipped when the region names the area. The plan ranking compares only plans sold in your region.

**Fixes**

- A followed plan that the store has ended or withdrawn no longer stops the whole integration loading after a restart. The other fuel loads as normal, and the fuel with the gone plan shows the repair that tells you to use Reconfigure to follow a plan that is on offer.
- **Plan rank** and **Cheapest plan saving** no longer compare your plan with a plan that prices only the network or only the supply of a bill, which always looked cheaper. A plan is compared only with plans of its own kind. The sensor attribute `plans_of_another_kind_left_out` counts the ones left out.

**Upgrading**

- A plan you already follow has no region saved, so its ranking is unchanged. Use Reconfigure and pick your region to limit the ranking to plans sold there.

## 1.7.0b2

This is a beta. It moves to version 0.8.0 of the tariff library, with no change to the sensors or options. Tell us if a price or a bill looks different after you update.

**Changed**

- The tariff library is now version 0.8.0. It reads an oil price week again after the source revises it, and it can read the store's new files for a network plan and a supply plan priced as one bill, which this integration does not use yet.

**Upgrading**

- Nothing to do. No entity is added, renamed or removed.

## 1.7.0b1

This is a beta. It handles a tariff the store has corrected: the saved price history and the bill follow the corrected prices. Tell us if a price or a bill looks wrong after a correction.

**Added**

- When the store corrects a tariff it published wrongly, the saved history of the **Import price** and **Export price** sensors is written again from the first corrected day, so charts and the Energy dashboard show the right prices. Choose what happens under **Tariff store** in the options: rebuild automatically (the default), ask first with a repair, or leave the history alone. The new `utility_tariffs.rebuild_prices` action does it by hand from a day you give. A tariff priced from a half-hourly feed is not rebuilt, and a sensor or helper you built yourself from these prices is not rewritten.
- **Bill so far**, **Import this bill period** and the bill coverage price each day under the revision of the tariff that was in force on it, so a price change or a correction inside the bill period no longer reprices the days before it. The `lines` attribute adds the lines of every piece, so they still sum to the bill. The savings, cheap-share and bill summary figures still use today's prices for the whole period, so after a mid-period change they are not yet corrected day by day.
- A timed rate you type in can now apply on chosen days only, such as weekends, and can say how a public holiday is priced: as any other day, as a weekend day or as a Sunday. The holidays come from the store's calendar for your country. If the store has none for the year, the rate is priced on the days alone and the holiday rule is not applied.

## 1.6.0

This release adds the bill by line and by day, a bill projection and an example dashboard, and corrects **Price forecast** on a fixed tariff.

**Added**

- **Bill so far** has a `lines` attribute: each line of the bill (energy by band, standing charge, levy, VAT, export credit) with the amount paid.
- **Bill so far** has a `projected_bill` attribute: the bill for the whole period if the days left cost what the last seven whole days did on average, and `days_left`. It is a pace, not a forecast, so it knows nothing of the weather, a holiday or a price change still to come. It is unknown until one whole day before today is recorded.
- **Savings this bill period** has a `lines` attribute that sets each line beside what it would have cost with the whole house load bought from the grid (`paid`, `would_have_paid`, `saved`), and a `daily` attribute with the same three figures for each recent day (up to 62). Each day is priced on its own, so a standing charge is shared by the days priced. The days do not split the battery's stored energy or wear, so a day's `saved` is the bill difference. A day with no recorded house load is left out.
- A line with `included: true` is a tax already inside the prices, such as VAT. It is part of the other lines, so leave it out of a sum.
- None of these big attributes is kept in the history.
- An example dashboard of the bill so far, what solar and a battery saved, and the cheapest plans, in `docs/examples/`.

**Fixes**

- **Price forecast** on a fixed tariff showed a date about two weeks ahead, which was only how far the integration priced, not how long the prices hold. It now shows the start of the next revision the store holds, or unknown when there is none, and has a `prices_fixed` attribute. A tariff on a price feed is unchanged.

**Upgrading**

- An automation that read the old fixed-tariff **Price forecast** date as "prices known until" now sees unknown when no later revision exists. Check `prices_fixed` first.
- Nothing else to do. No entity is added or renamed.

## 1.6.0b2

This is a beta. It adds a bill projection to **Bill so far**. Tell us if the projected figure looks wrong against your bill.

**Added**

- **Bill so far** has a `projected_bill` attribute: the bill for the whole period if the days left cost what the last seven whole days did on average, and `days_left`. It is a pace, not a forecast, so it knows nothing of the weather, a holiday or a price change still to come. It is unknown until one whole day before today is recorded.

**Upgrading**

- Nothing to do. No entity is added or renamed.

## 1.6.0b1

This is a beta. It adds the bill by line and by day to two sensors. Tell us if a line or a day looks wrong against your bill.

**Added**

- **Bill so far** has a `lines` attribute: each line of the bill (energy by band, standing charge, levy, VAT, export credit) with the amount paid.
- **Savings this bill period** has a `lines` attribute that sets each line beside what it would have cost with the whole house load bought from the grid (`paid`, `would_have_paid`, `saved`), and a `daily` attribute with the same three figures for each recent day (up to 62). Each day is priced on its own, so a standing charge is shared by the days priced. The days do not split the battery's stored energy or wear, so a day's `saved` is the bill difference. A day with no recorded house load is left out.
- A line with `included: true` is a tax already inside the prices, such as VAT. It is part of the other lines, so leave it out of a sum.
- Neither attribute is kept in the history.

**Upgrading**

- Nothing to do. No entity is added or renamed.

## 1.5.1

This release changes how Configure saves. Tell us if a change you made in Configure is not kept.

**Changed**

- Configure saves each change when you come back to its list of pages, and says "Your changes are saved". The **Save changes** option is gone. Choose **Done** to close Configure. Saved options are unchanged and read the same.

**Upgrading**

- Nothing to do. Saved options are unchanged.

## 1.5.0

This release adds gas tariffs and brings electricity and gas into one entry. It rebuilds Configure as a list of pages. Existing installs move over on the first start, so take a backup first. Tell us if an entity ID, a history, a dashboard or an action call changed, or if the integration page shows the tariffs wrongly.

**Added**

- **Gas.** Setup now starts by asking which service to follow, electricity or gas. Gas is read from
  the gas store and has no export prices. You can follow one electricity plan and one gas plan
  together. Gas prices are per kWh, as the store holds them. A gas tariff says gas: its sensors are
  named "Gas price", "Next gas price", "Gas used this bill period" and so on, and its setup and
  options pages ask only for the gas meter, the start of history and the bill dates.
- A **Tariff status** sensor that says whether your plan is still on offer: current, ending soon,
  no longer offered or withdrawn. It is worked out from the store's end dates and index.
- A repair issue, "Your plan is no longer offered" or "Your plan has been withdrawn", when the
  store no longer prices or lists the plan you follow. It says to use Reconfigure to follow a plan
  that is on offer, and clears itself when the plan is back or you change plan. The prices already
  held keep working meanwhile.
- **Fill history now** on the Energy meters (Gas meter) page of Configure. When you save, it fills
  the half-hourly history from your meters' long-term statistics, from the start of history or else
  the last year, so the bill and sensors catch up without calling the `backfill` action. It needs
  the import meter.
- Add gas or electricity from Configure: a fuel that is not followed yet shows "not followed yet"
  on its tariff row. Choosing a plan there adds it to the entry when you save, with its meters and
  bill dates asked on the way.

**Changed**

- Electricity and gas are now two tariffs inside one integration entry, not two entries. Each is a
  device of its own, named **Electricity tariff** and **Gas tariff**, with the supplier and plan
  shown under the name. There is no extra hub device, so the integration page no longer shows a
  group called "Devices that don't belong to a sub-entry".
- Configure is one flow for both tariffs and is a list of pages: Electricity tariff, Gas tariff,
  Energy meters (or Gas meter), Battery and Tariff store. The bill dates, the window length and the
  cheap rule are on each fuel's tariff page, since they belong to that tariff. Each page shows what
  is set now, and nothing is saved until you choose **Save changes**, which reloads the integration
  once. Bills and windows are opened from the tariff page they belong to.
- The Electricity tariff and Gas tariff pages change the plan with the same pages as setup,
  including your own rates, then ask for the bill start day and length. The sensors keep their
  entity IDs and history, as with Reconfigure.
- The service actions (`find_window`, `get_prices`, `bill_summary`, `backfill`) take an optional
  `service` field, `electricity` by default or `gas`, to pick the tariff.
- The diagnostics report lists each followed tariff under `fuels`, with its settings and what it
  holds, instead of one `entry` and one `coordinator`.

**Fixes**

- Adding a gas tariff failed with "The tariff store could not be read", because the tariff library
  could not read gas plans. It now uses a library release that can.
- Entities now link to their device correctly on Home Assistant 2026.5 as well as later releases.

**Upgrading**

- Existing installs move over on the first start. Each existing entry becomes a tariff inside the
  one entry. Entity IDs, history, dashboards, the Energy dashboard and the saved energy history are
  kept. The gas entry's own entry ID goes, so an automation or script that calls an action with it
  should use the one entry's ID and `service: gas`. Repair issues are raised again where they
  still apply.
- A new install names its electricity sensors `sensor.electricity_tariff_...`. An install that
  already has `sensor.utility_tariff_...` keeps those IDs, so nothing in a dashboard or an
  automation changes.
- A gas entry made in 1.5.0b1 or 1.5.0b2 keeps its existing entity ids. Entities added after the
  upgrade, or a gas entry made again, use the new gas names in their ids. Electricity is unchanged.
- Saved options are unchanged and read the same.

## 1.5.0b5

This is a beta. Electricity and gas now sit in one entry, under one Utility Tariffs hub, with one Configure for both. Existing installs move over on the first start, so take a backup first. Tell us if an entity ID, a history, a dashboard or an action call changed, or if the integration page shows the tariffs wrongly.

**Changed**

- Electricity and gas are now two tariffs inside one integration entry, not two entries. The
  integration page shows one **Utility Tariffs** hub, and under it an Electricity tariff and a Gas
  tariff, each with its own device. Configure is one flow for both tariffs: change either plan,
  bill dates, windows or meters from the same menu. Adding gas or electricity from Configure adds
  a tariff to the entry and reloads it.
- The service actions (`find_window`, `get_prices`, `bill_summary`, `backfill`) take an optional
  `service` field, `electricity` by default or `gas`, to pick the tariff.
- The diagnostics report lists each followed tariff under `fuels`, with its settings and what it
  holds, instead of one `entry` and one `coordinator`.

**Upgrading**

- Existing installs move over on the first start. Each existing entry becomes a tariff inside the
  one entry. Entity IDs, history, dashboards, the Energy dashboard and the saved energy history are
  kept. The gas entry's own entry ID goes, so an automation or script that calls an action with it
  should use the one entry's ID and `service: gas`. Repair issues are raised again where they
  still apply.

## 1.5.0b4

This is a beta. It rebuilds Configure as a list of pages and lets you change a plan, add a fuel and fill the history from there. Tell us if a page, a save or the fill misbehaves, or if an existing entry changed.

**Changed**

- Configure is now a list of pages instead of one long form: Electricity tariff, Gas tariff, Energy meters (or
  Gas meter), Battery and Tariff store. The bill dates, the window length and the cheap rule are on each
  fuel's tariff page, since they belong to that tariff. Each page shows what is set now, and
  nothing is saved until you choose **Save changes**, which reloads the integration once. Every
  field is on the page where you would look for it. The battery meters share a page with the
  battery size, and the connected load is with the bill dates.
- The Electricity tariff and Gas tariff pages change the plan with the same pages as setup,
  including your own rates, then ask for the bill start day and length. The sensors keep their
  entity IDs and history, as with Reconfigure. Either fuel can be changed from either entry.

**Added**

- **Fill history now** on the Energy meters (Gas meter) page of Configure. When you save, it fills
  the half-hourly history from your meters' long-term statistics, from the start of history or else
  the last year, so the bill and sensors catch up without calling the `backfill` action. It needs
  the import meter.
- Add gas or electricity from Configure: a fuel that is not followed yet shows "not followed yet"
  on its tariff row. Choosing a plan there makes its entry when you save, with its meters and bill
  dates asked on the way.

**Upgrading**

- Saved options are unchanged and read the same. Nothing to do.

## 1.5.0b3

This is a beta. It makes a gas entry say gas: its sensor names and its setup and options pages. Tell us if a gas entry still shows electricity wording or fields.

**Changed**

- A gas entry now says gas. Its sensors are named "Gas price", "Next gas price", "Gas used this bill
  period" and so on, instead of import price and electricity. Its setup and options pages ask only
  for the gas meter, the start of history and the bill dates, with no export, whole home or battery
  fields. The gas meter is suggested from the Energy dashboard when it counts in kWh. The English
  text is used in other languages for now.

**Upgrading**

- A gas entry made in 1.5.0b1 or 1.5.0b2 keeps its existing entity ids. Entities added after the
  upgrade, or a gas entry made again, use the new gas names in their ids. Electricity is unchanged.

## 1.5.0b2

This is a beta. It fixes adding a gas tariff, which failed in 1.5.0b1. Gas tariffs, the Tariff status sensor and the repair issue for a plan that is no longer offered are described under 1.5.0b1. Tell us if setup or the gas sensors misbehave.

**Fixes**

- Adding a gas tariff in 1.5.0b1 failed with "The tariff store could not be read", because the
  tariff library it used could not read gas plans. It now uses a library release that can.

## 1.5.0b1

This is a beta. It adds gas tariffs and a tariff status sensor. Tell us if setup or the new sensors misbehave.

**Added**

- **Gas.** Setup now starts by asking which service to follow, electricity or gas. Gas is read from
  the gas store, sits on its own device called Gas Tariff and has no export prices. You can follow
  one electricity plan and one gas plan together. Gas prices are per kWh, as the store holds them.
- A **Tariff status** sensor that says whether your plan is still on offer: current, ending soon,
  no longer offered or withdrawn. It is worked out from the store's end dates and index.
- A repair issue, "Your plan is no longer offered" or "Your plan has been withdrawn", when the
  store no longer prices or lists the plan you follow. It says to use Reconfigure to follow a plan
  that is on offer, and clears itself when the plan is back or you change plan. The prices already
  held keep working meanwhile.

**Upgrading**

- An existing entry stays electricity and keeps its entity ids. The setup page that asked for a
  country is now the second page.

## 1.4.0

This release fills the bill from your meters' history, adds more price sensors and reads the tariff data from its new repository. It reads your recorder to fill the bill, so tell us if a bill period looks wrong.

**Fixed**

- A negative reading from an energy meter is no longer used as the starting point for the next
  step. It used to book a large false rise as use once the meter read normally again.
- A meter reading that rises faster than your home could draw is left out of the bill, as before,
  and now raises a repair issue that names the meter and the time. The issue clears a day after the
  last reading that was left out. The diagnostics list each reading left out and why.

**Added**

- Three **Cheap electricity used** sensors with an import meter set: the share of the electricity
  imported that was used in the tariff's cheapest band, for today, the bill period so far and the
  last 30 days (off until you enable it). A tariff with one price all day shows 0. They are
  unavailable for a tariff that follows a price feed.
- **Cheapest plan saving** and the cheaper plan notice now say how much history the comparison
  rests on: the bill's first and last day and how many of its days have recorded use.
- A **Cheap electricity rating today** sensor: very good, good, average or poor from today's cheap
  share. A new option, **Which half hours count as cheap**, lets the cheap share count every band at
  or below today's average price instead of only the cheapest band.
- A **Savings share this bill period** sensor beside the savings figure: the saving as a percentage
  of what the bill would have been without it. Its `days_covered` attribute says how much of the
  period the history holds.
- Typing in your own rates now starts with a choice of shape: a flat rate, day and night, peak and
  off-peak, a cheap midday, a cheap overnight window, or nothing. The shape fills in the rate names
  and hours, and you type the prices. You can still add more timed rates afterwards.
- The form for your own rates now starts from the country you chose: its currency and the VAT rate
  in force there today come from the tariff store, and each price shows its unit, such as `EUR/kWh`.
  You can still change them.
- Six price sensors, all off until you enable them: the time of the lowest and highest import price
  today and tomorrow, the import price as a share of today's highest, and how many half hours of
  today are cheaper than now. Tomorrow's times are unknown until the whole day is priced.
- When you choose an energy import meter, the bill is now filled from the meters' hourly
  long-term statistics, back to a year ago or to the **Start of history** date in the options.
  The bill so far then covers the whole period, and the cheapest-plan search has history to work
  on at once. It also runs when Home Assistant starts, so the time it was off is filled in. Each
  hour is spread evenly over its two half hours, so the result is exact only for a price that does
  not change within the hour. A half hour that was counted live is never changed.
- A `utility_tariffs.backfill` action fills the history again, from a start date if you give one.
  Run it after you add or change a meter. It answers with the number of half hours filled.
- A **Negative price** binary sensor for a tariff on a price feed. It is on while the import
  price is below zero.
- Lowest, highest and average import and export price tomorrow, off until you enable them. They
  are unknown until tomorrow's prices are all held, never a guess.
- A price sensor for each rate band, such as **Import price: Night**, so an automation can read
  a band's price at any time of day and not only the band in force now. They follow the tariff:
  a new revision that adds a band adds its sensor, and one that drops a band removes it. A tariff
  with more than three bands has them off until you enable them.
- The price forecast sensor has `import_rates` and `export_rates` attributes: today's and
  tomorrow's prices as `start`, `end` and `value` rows, with half hours at the same price joined.
  A chart card can read them without a template, and `docs/entities.md` has an apexcharts-card
  example. The `slots` attribute gains `export_price`. None of these are kept in the history.
- An **Off-peak** binary sensor, on while the tariff's lowest import price is in force, with the
  start and end of the current and the next off-peak stretch as attributes. A tariff with one price
  all day, or one that follows a price feed, has no off-peak, so the sensor is unavailable.
- A **Largest rise a meter can show (kW)** option. A rise faster than this is left out of the bill.
  Leave it empty for 100 kW.

**Changed**

- Tariffs and half-hourly prices are now read from the `utility-tariff-data` repository instead of
  `utility-tariffs`. The folder layout and the plans are the same, so nothing changes in your
  tariff, bill or entities.

**Upgrading**

- Home Assistant installs `utility-tariffs-lib` 0.4.0 when it restarts. Nothing else to do.

## 1.3.1

**Added**

- Setting up a new tariff now ends with a page for your energy meters and bill dates, so you no
  longer have to open the options afterwards. The grid import, export and battery meters from your
  Energy dashboard are suggested. Every field is optional, and they stay in the options.
- The note on what a country's plans are missing, shown on the plan page and as an attribute of
  the tariff info sensor, is now read in your Home Assistant language when the store holds it in
  that language. Each country holds English and one other language, its own. Other languages
  read the English note.

## 1.3.0

**Added**

- Plans for five more places in the tariff store: Zambia, Manitoba (Manitoba Hydro), New Brunswick
  (NB Power), Brazil and India. They appear in the country list at setup like any other country.
- A **Connected load (kW)** option for a tariff that charges per kW of connected (sanctioned) load,
  as the India plans do. Until it is set, that tariff shows its prices but no bill, and the bill
  summary service says the load is missing. The plan ranking prices every plan with the same load.
- A kept price day is read again once it is six hours old, so a corrected price day is no longer
  shown for ever.

**Changed**

- Setup starts at the country, then one list of every supplier and plan for it. **Type in my own
  rates** is the first choice in that list, so there is no separate "how do you want to set the
  tariff" page. A store plan takes two pages, or three when its prices differ by area. The country
  starts at your Home Assistant country, or at the followed plan's country on Reconfigure.
- The plan list is searchable: type to filter it. A value that is not in the list is refused.
- The step numbers no longer promise a total, because the area page only follows some plans. The
  area page names the plan it is for.

**Upgrading**

- Home Assistant installs `utility-tariffs-lib` 0.3.1 when it restarts. Nothing else to do.

## 1.2.0

**Changed**

- Setup has two pages instead of three for most plans: the country, then one list of every supplier
  and plan for it. The area page appears only for a plan priced by area. Each page says which step
  it is, and the buttons read Next until the last page. Where the store holds only part of a
  country's prices, the plan page says what is missing.
- The Tariff summary sensor has two new attributes, `country_availability` and `country_reason`,
  taken from the store's country index.

**Added**

- Translations of the setup, options, entity names, service actions and repairs into French, Danish,
  Portuguese and Irish, for the countries the tariff store holds plans for. Other languages stay in
  English. The Irish text has not had a native speaker's review yet.

## 1.1.0

**Added**

- Diagnostic entities that show which prices apply and how fresh the data is: Prices valid from,
  Prices valid to, Prices last read, a Tariff summary with the plan's details in its attributes,
  Tariff store offline, and Tomorrow's prices available for a tariff on a price feed. A tariff of
  your own rates has no store dates, so it has no valid from or to.
- Options to read the tariff store again now, and to delete the saved tariff files and fetch them
  again. Deleting is refused while the store cannot be reached.
- Repairs when your plan's prices are ending within 14 days with nothing after them, and when the
  store has not been reached for 3 days. Prices last read now keeps the time of the last real
  read while the store is unreachable, instead of moving on.

**Changed**

- The README and documentation are reworked: clearer installation, configuration, entity and
  troubleshooting steps, written for any supplier.

## 1.0.1

**Changed**

- Installs the tariff library from PyPI, pinned to one release, instead of shipping a copy.
- Reads the tariff store with an async client through Home Assistant's own web session.
- Declares the Platinum quality scale tier.

## 1.0.0

First release.

**Added**

- The current tariff of any supplier from the maintained tariff store, as price and rate band entities,
  with the cheapest and dearest windows.
- The bill so far, from the import and export meters you choose.
- Savings for the bill period, with a home meter and an optional battery.
- Import and export price entities that work in the Energy dashboard.
- The cheapest plan for the usage you measured.
- Diagnostics you can download for a bug report, with your area and energy sensor names removed.
- Icons for the price and window entities, help text for the setup fields, and installation,
  configuration, troubleshooting and removal steps in the README.
