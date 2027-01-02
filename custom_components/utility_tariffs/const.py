"""Names shared across the integration."""

from __future__ import annotations

DOMAIN = "utility_tariffs"

# The service a tariff is for. Electricity is the default, so an entry made before gas was added
# has no `service` and stays electricity.
CONF_SERVICE = "service"
SERVICE_ELECTRICITY = "electricity"
SERVICE_GAS = "gas"
SERVICE_WATER = "water"
# District heating. Its files call themselves a custom utility in kWh, so only the folder tells.
SERVICE_HEATING = "heating"
SERVICE_CUSTOM = "custom"  # a utility the household describes itself: LPG, water and so on
# The services the tariff store holds.
SERVICES = (SERVICE_ELECTRICITY, SERVICE_GAS, SERVICE_WATER, SERVICE_HEATING)
# Followed from one meter of what the home used: no export, no battery and no whole-home meter.
ONE_METER_SERVICES = (SERVICE_GAS, SERVICE_WATER, SERVICE_HEATING)
ALL_SERVICES = (*SERVICES, SERVICE_CUSTOM)
# Gas and water are sold by what was used. A plan of any other service may charge per kW connected.
NO_LOAD_SERVICES = (SERVICE_GAS, SERVICE_WATER)

# The units a custom utility can count in, as the tariff library names them.
CONF_UNIT = "unit"
# By the key the form offers, which Home Assistant wants in lower case.
UNITS = {"kwh": "kWh", "m3": "m3", "l": "l", "kg": "kg", "unit": "unit"}
CONF_ICON = "icon"  # a custom utility's own icon, unset for the one its unit gives
# What a home with no meter typically uses, for an estimated bill.
CONF_TYPICAL_AMOUNT = "typical_amount"
CONF_TYPICAL_PER = "typical_per"
TYPICAL_PER = ("day", "month", "year")
DEFAULT_TYPICAL_PER = "month"

# What each fuel's device and its row on the integration page are called. The device name is part
# of the entity ids (sensor.electricity_tariff_<thing>), and each has its own so they never clash.
FUEL_TITLES = {SERVICE_ELECTRICITY: "Electricity tariff", SERVICE_GAS: "Gas tariff",
               SERVICE_WATER: "Water tariff", SERVICE_HEATING: "Heating tariff"}



HUB_NAME = "Utility Tariffs"
CONF_MOVED_TO = "moved_to"  # set on an old entry whose fuel moved into the single entry


def hub_identifier(entry_id: str) -> str:
    """The identifier of the hub device that 1.5.0b4 and b5 added. It is removed on start."""
    return f"hub_{entry_id}"


# Where the maintained tariff store is read from: the raw files of its main branch, over https.
STORE_ROOT_URL = "https://raw.githubusercontent.com/macuistin/utility-tariff-data/main/tariffs"
DEFAULT_STORE_URL = f"{STORE_ROOT_URL}/{SERVICE_ELECTRICITY}"
CACHE_FOLDER = f"{DOMAIN}_store"
# Each service is a complete store of its own, so each has its own address and cache folder.
STORE_URLS = {
    SERVICE_ELECTRICITY: DEFAULT_STORE_URL,
    SERVICE_GAS: f"{STORE_ROOT_URL}/{SERVICE_GAS}",
    SERVICE_WATER: f"{STORE_ROOT_URL}/{SERVICE_WATER}",
    SERVICE_HEATING: f"{STORE_ROOT_URL}/{SERVICE_HEATING}",
}
CACHE_FOLDERS = {
    SERVICE_ELECTRICITY: CACHE_FOLDER,
    SERVICE_GAS: f"{CACHE_FOLDER}_{SERVICE_GAS}",
    SERVICE_WATER: f"{CACHE_FOLDER}_{SERVICE_WATER}",
    SERVICE_HEATING: f"{CACHE_FOLDER}_{SERVICE_HEATING}",
}
# The service in front of the store, and where it serves the files from. Both are https addresses.
# The files are asked of the service first, and of the store when the service cannot give them.
# With either left empty the integration reads the store alone.
SERVICE_URL = "https://ha.powercompare.org"
SERVICE_FILES_URL = "https://ha-files.powercompare.org"
# Tells the service which app and version is asking. It is random but not a secret: it opens nothing
# and changes no limit. Each published version has its own, never used before
# (utility-tariffs `scripts.tools.app_keys`).
SERVICE_APP_KEY_VERSION = "1.12.2b2"
SERVICE_APP_KEY = "app_86e2a9079c230a347dadf820e224b8185f645c9c4bd9d75f8d598e5d24132e9d"
# The half-hourly prices of a dynamic tariff, from the store's `prices` branch.
PRICE_STORE_URL = "https://raw.githubusercontent.com/macuistin/utility-tariff-data/prices"
# Where the files host keeps a copy of them, read when the store cannot be.
PRICE_COPY_FOLDER = "v1/prices"
PRICE_CACHE_FOLDER = f"{DOMAIN}_prices"

CONF_COUNTRY = "country"
CONF_PROVIDER = "provider"
CONF_TARIFF = "tariff"
CONF_AREA = "area"
# The supply plan of a household that buys its network and its supply separately (Norway,
# Denmark and the like). The network plan takes the plain keys above.
CONF_SUPPLY_PROVIDER = "supply_provider"
CONF_SUPPLY_TARIFF = "supply_tariff"
CONF_SUPPLY_AREA = "supply_area"
CONF_REGION = "region"  # ISO 3166-2 code of where the household lives, when plans differ by region
CONF_PAST_PLANS = "past_plans"  # each plan followed before, with the day the next one began
CONF_SWITCH_DAY = "switch_day"  # the first day on the plan that followed, as an ISO date
CONF_ENTITY_KEY = "entity_key"  # fixed when the entry is made, so a new plan keeps its entities
CONF_MANUAL = "manual"  # the household's own rates, held in the entry, not read from the store
CONF_RATE_CHANGES = "rate_changes"  # own rates: later dated sets of rates, each {"from", "rates"}
MAX_RATE_CHANGES = 100  # a utility of your own holds at most this many dated changes
CONF_NAME = "name"  # the title shown for the tariff, kept so a renamed plan does not rename it

# Where a bill period starts and how long it runs. Unset, the tariff's own dates are used.
CONF_BILL_START_DAY = "bill_start_day"  # day of the month a bill starts, 1 to 28
CONF_BILL_MONTHS = "bill_months"  # calendar months in one bill: 1, 2, 3, 4, 6 or 12
CONF_BILL_DAYS = "bill_days"  # days in one bill, for a supplier that counts days and not months
MIN_BILL_DAYS = 20
MAX_BILL_DAYS = 366
CONF_BILL_FROM = "bill_from"  # the first day of any one of those bills, to count from
CONF_BILL_ENDS = "bill_ends"  # the last days read from real bills, each with its total if given
CONF_BUDGET = "budget"  # the most meant to be spent on one bill (`budget.py`)
CONF_PAYMENT = "payment"  # the fixed amount paid each month and when it is settled (`payment.py`)
CONF_PRICE_WINDOWS = "price_windows"  # hours a supplier announced at another price
PART_NETWORK = "network"  # which plan of a pair a `TariffData` stands for
PART_SUPPLY = "supply"
CONF_BILL_START_MONTH = "bill_start_month"  # a month a bill starts in, so two-month bills line up
BILL_MONTHS = (1, 2, 3, 4, 6, 12)  # the lengths that divide a year
MAX_BILL_START_DAY = 28

# Actions in the options form, never saved: read the store again now, or delete the saved files.
CONF_REFRESH_NOW = "refresh_now"
CONF_CLEAR_CACHE = "clear_cache"
CONF_BACKFILL_NOW = "backfill_now"  # fill the history from the meters' statistics when saved

CONF_CORRECTIONS = "corrections"  # what to do with saved prices when the store corrects a tariff

CONF_WINDOW_MINUTES = "window_minutes"  # length of the cheapest and dearest windows
DEFAULT_WINDOW_MINUTES = 120
MIN_WINDOW_MINUTES = 30
MAX_WINDOW_MINUTES = 720
WINDOW_STEP_MINUTES = 30

# What counts as a low and a high price: a price at or below the low percentile of the prices
# known, or at or above the high one. Changed live from number entities, no reload.
CONF_CHEAP_RULE = "cheap_rule"  # which half hours count as cheap in the cheap share sensors
CHEAP_BAND = "cheapest_band"
CHEAP_BELOW_AVERAGE = "at_or_below_average"
CHEAP_RULES = (CHEAP_BAND, CHEAP_BELOW_AVERAGE)
CONF_LOW_PERCENTILE = "low_percentile"
CONF_HIGH_PERCENTILE = "high_percentile"
DEFAULT_LOW_PERCENTILE = 10
DEFAULT_HIGH_PERCENTILE = 90
MAX_LOW_PERCENTILE = 49
MIN_HIGH_PERCENTILE = 51
CONF_PEAK_LIMIT = "peak_limit_kw"  # a peak up to this raises no warning
DEFAULT_PEAK_LIMIT = 0
MAX_PEAK_LIMIT = 100
CONF_PEAK_METER = "peak_meter_entity"  # the meter's own peak of the month so far

# What one price of own gas or water rates is for, "kWh" or "m3".
CONF_QUANTITY_UNIT = "quantity_unit"
CONF_TYPED_UNIT = "typed_unit"  # "MJ" when own gas rates are typed per MJ and saved per kWh
CONF_PRICE_UNIT = "price_unit"  # the form field that asks for it
PRICE_UNITS = {"kwh": "kWh", "mj": "MJ", "m3": "m3"}  # its choices, by translation key
# The kWh in one cubic metre of gas, for a gas meter that counts volume.
CONF_KWH_PER_M3 = "kwh_per_m3"
# The same figure as a bill gives it: the MJ in a cubic metre, the factor for pressure, and the day
# they start. `gas_figures` keeps every one with its day (`gas_energy.py`).
CONF_HEATING_VALUE = "heating_value"
CONF_PRESSURE_FACTOR = "pressure_factor"
CONF_GAS_FROM = "gas_figure_from"
CONF_GAS_FIGURES = "gas_figures"
# How many whole bills the plans are compared over. "longest" is every bill held, up to a year.
CONF_COMPARE_BILLS = "compare_bills"
COMPARE_LONGEST = "longest"
COMPARE_BILLS = (1, 3, 6, 12)

CONF_IMPORT_ENERGY = "import_energy_entity"  # the user's meter: kWh imported, only ever rising
# Boxes on the meter pages for a statistic with no sensor. What is chosen is saved as the meter.
CONF_IMPORT_HISTORY = "import_history"
CONF_EXPORT_HISTORY = "export_history"
CONF_EXPORT_TARIFF = "export_tariff"  # "country/provider/tariff" picked to sell power
CONF_EXPORT_SINCE = "export_started_on"  # the day the sell contract began
CONF_EXPORT_ENERGY = "export_energy_entity"  # the user's meter: kWh exported, only ever rising
CONF_HOUSE_ENERGY = "house_energy_entity"  # the whole home's energy use, kWh only ever rising
CONF_BATTERY_DISCHARGE_ENERGY = "battery_discharge_energy_entity"  # kWh taken out of the battery
CONF_BATTERY_CHARGE_ENERGY = "battery_charge_energy_entity"  # kWh put into the battery
CONF_BATTERY_SOC = "battery_soc_entity"  # the battery's charge, in percent
CONF_BATTERY_CAPACITY = "battery_capacity_kwh"
CONF_SOLAR_COST = "solar_cost"  # what the solar system cost, in the tariff's currency
CONF_SOLAR_INSTALLED = "solar_installed_on"
CONF_BATTERY_COST = "battery_cost"
CONF_BATTERY_INSTALLED = "battery_installed_on"
CONF_BATTERY_WEAR = "battery_wear_per_kwh"  # what each kWh through the battery costs in wear
CONF_MAX_METER_KW = "max_meter_kw"  # a meter rise faster than this is left out of the bill
DEFAULT_MAX_METER_KW = 100.0
CONF_CONDITIONS = "conditions"  # what the household has or does, for discounts needing it
CONF_SIGNED_UP_ON = "signed_up_on"  # the day the household signed up, for discounts that end
CONF_CONTRACT_ENDS_ON = "contract_ends_on"  # the last day of the household's own contract
CONF_CONTRACT_REMINDER_DAYS = "contract_reminder_days"  # how long before it to be reminded
DEFAULT_REMINDER_DAYS = 30
MAX_REMINDER_DAYS = 180
CONF_HISTORY_START = "history_start"  # the first day to fill from the meters' statistics
DEFAULT_HISTORY_DAYS = 365  # how far back to fill when no start day is set
CONF_CONNECTED_LOAD = "connected_load_kw"  # the kW the supplier bills a fixed charge for
# The names tariffs in the store give that load. A load in amps or kVA has a name of its own, left
# out here because the setting is in kW: such a tariff shows no bill rather than a wrong one.
LOAD_NAMES = (
    "sanctioned",
    "contracted_power",
    "contracted",
    "agreed_power",
    "approved_power",
    "committed_power",
)

# The energy meters the history is built from, and the flow or load each one fills.
METER_TARGETS = {
    CONF_IMPORT_ENERGY: ("flows", "import"),
    CONF_EXPORT_ENERGY: ("flows", "export"),
    CONF_BATTERY_DISCHARGE_ENERGY: ("flows", "battery_discharge"),
    CONF_BATTERY_CHARGE_ENERGY: ("flows", "battery_charge"),
    CONF_HOUSE_ENERGY: ("loads", "house"),
}
