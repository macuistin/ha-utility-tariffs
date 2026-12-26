# Setup and reconfigure guide

Step by step, with a diagram for each path. The pictures are screenshots of Home Assistant's dark
theme, with a published plan as the example.

## First setup

```mermaid
flowchart TD
    A[Settings, Devices & services,<br/>Add integration] --> B[Choose Utility Tariffs]
    B --> C[Electricity, gas or water]
    C --> D[Country]
    D --> F[Supplier and plan,<br/>or Type in my own rates]
    F -->|A plan| G{Prices differ<br/>by area?}
    G -->|yes| H[Area]
    G -->|no| I[Meters and bill,<br/>optional]
    H --> I
    F -->|Own rates| J[Rates, standing charge,<br/>VAT, timed rates]
    J --> I
    I --> K[Sensors appear]
```

1. Open Settings, Devices & services, then Add integration, and choose **Utility Tariffs**.

   ![Add integration](images/setup-1-add-integration.png)

2. Choose the first service to follow: electricity, gas, water or a utility of your own. Others can be added afterwards
   from Configure.

   ![Choose a service](images/setup-2-service.png)

3. Pick your country. It starts at your Home Assistant country when the store holds it. In a
   country whose plans are sold by region, the next page asks for your region.

   ![Choose a country](images/setup-3-country.png)

4. The supplier and plan page is one list, and you can type to search it. **Type in my own rates**
   is at the top, for a plan that is not in the store. Below it is every supplier and plan for the
   country. Where the store holds only part of a country's prices, the page says what is missing.
   For your own rates, a shape page comes first, with flat, day and night, peak and off-peak, cheap
   midday and cheap overnight, so the form starts with the rate names and hours filled in.

   ![Choose a supplier and plan](images/setup-4-plan.png)

   Some countries sell the network and the supply apart, so the bill is two plans. There the first
   list holds network plans, and a page for your supply plan follows once you have picked yours.
   Each can have its own area. Both are saved with the plan. The price
   sensors add the two prices. The bill, the savings and the Energy dashboard cost are not priced
   together yet and follow the network plan alone.

5. Where the plan's prices differ by area, pick your area. It is usually in the name of your
   distribution network or on your bill.

   ![Choose an area](images/setup-5-area.png)

6. On the last page, choose the sensors that count your energy. All of them are optional. Without
   an import meter you see prices only. Each field is explained in
   [Configuration](configuration.md), and all of them can be changed later: open the integration,
   choose the three dots, then **Configure**.

   ![Your meters and bill](images/setup-6-meters.png)

## Reconfigure

Reconfigure changes the plan or your own rates. The sensors keep their entity IDs, history and
place in the Energy dashboard, and the saved energy history is priced again under the new plan.

```mermaid
flowchart TD
    A[Open the integration,<br/>three dots, Reconfigure] --> B{Change to?}
    B -->|A store plan| C[Country, supplier,<br/>plan, area]
    B -->|My own rates| D[Rates form]
    C --> E[Integration reloads]
    D --> E
    E --> F[Same entity IDs and history,<br/>energy history re-priced]
```

1. Open the integration, choose the three dots, then **Reconfigure**.

   ![Reconfigure menu](images/reconfigure-1-menu.png)

2. Pick another country, supplier, plan or area.

   ![Pick another plan](images/reconfigure-2-plan.png)

3. To change your own rates, enter the new rates in the form. Changing the rates means
   reconfiguring again.

   ![Own rates form](images/reconfigure-3-own-rates.png)

## Configure or reconfigure?

| You want to change | Use |
| --- | --- |
| Plan, supplier, area or your own rates | Configure, Tariff (or Reconfigure) |
| Meters, battery, bill dates, window length, the other fuel | Configure, on the page for that topic |
