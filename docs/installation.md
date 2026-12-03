# Installation

## Install

1. In the Marketplace (HACS), search for **Utility Tariffs** and download it. Restart
   Home Assistant. If it is not in the search yet, add `macuistin/ha-utility-tariffs` as a custom
   repository of type Integration, then download it.
2. Open Settings, Devices & services, Add integration, and choose **Utility Tariffs**.
3. Choose electricity or gas, then your country, supplier and plan and, where the plan has
   different prices by area, your area. Or choose **Type in my own rates** at the top of the plan
   list.
4. Optional: choose your energy meters on the last page.

Shortcuts: the first button opens the repository in the Marketplace, the second starts setup.

[![Open the repository in the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=macuistin&repository=ha-utility-tariffs&category=integration)
[![Add the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=utility_tariffs)

Home Assistant needs internet access to read the tariff store. One electricity tariff and one gas tariff can be followed.

```mermaid
flowchart LR
    A[Marketplace: search<br/>and download] --> B[Restart<br/>Home Assistant]
    B --> C[Add integration<br/>Utility Tariffs]
    C --> D{Plan in the store?}
    D -->|yes| E[Pick country, supplier,<br/>plan and area]
    D -->|no| F[Type in<br/>my own rates]
    E --> G[Sensors appear]
    F --> G
```

The meters on the last page switch on the bill, savings and plan ranking. They can be set or
changed later in the [options](configuration.md). The [setup guide](setup-guide.md) has a picture
of every step.

## Remove

Open Settings, Devices & services, Utility Tariffs, the three dots, then **Delete**. The saved
energy history is deleted with it. The store cache under `.storage/utility_tariffs_store` and
`.storage/utility_tariffs_prices` can then be deleted by hand if you want the space back. To remove
the code, remove the repository in the Marketplace and restart.
