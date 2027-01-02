"""What kinds of device there are, how each is recognised and what is worth saying about it.

A kind decides the icon, which readings beside the energy are worth showing, and which advice fits:
a dryer can run at another time, a fridge cannot. The kind is guessed from the words of the
device's name, in the languages the dashboard has, and from what else the device reports. It is
only a guess, and the page that chooses devices shows and changes it.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from enum import Enum

OTHER, CHARGER, WATER, FRIDGE, DRYER = "other", "charger", "water", "fridge", "dryer"

# What can be shown beside the energy, by the name it is saved and sent under.
POWER, STATUS, LEFT = "power", "status", "left"
WARM, TARGET, FREEZER = "temperature", "target", "freezer"
ROLES = (STATUS, POWER, LEFT, WARM, TARGET, FREEZER)


class Timing(Enum):
    """When a run of the device could have been started instead."""

    NEVER = "never"  # it runs when it is needed
    ANY = "any"  # at any hour of the day
    AWAKE = "awake"  # only while someone is up: fire services advise against running it at night
    AFTER = "after"  # later, once it is plugged in


@dataclass(frozen=True)
class Kind:
    """What is shown and advised for one kind of device."""

    icon: str
    roles: tuple[str, ...] = (POWER,)
    timing: Timing = Timing.NEVER
    comfort: bool = False  # it follows the weather, so it is only told about the rate to come
    night: bool = False  # it can be turned off while the home sleeps
    steady: bool = False  # it uses about the same every day, so more is a sign of a fault


KINDS = {
    CHARGER: Kind("mdi:ev-station", (STATUS, POWER), Timing.AFTER),
    WATER: Kind("mdi:water-boiler", (WARM, TARGET, POWER), Timing.ANY),
    "heat": Kind("mdi:heat-pump", (STATUS, WARM, TARGET, POWER), comfort=True),
    "store": Kind("mdi:radiator", (WARM, POWER), Timing.ANY),
    "bike": Kind("mdi:bicycle-electric", (POWER,), Timing.AFTER),
    "pool": Kind("mdi:pool", (WARM, POWER), Timing.ANY),
    "tub": Kind("mdi:hot-tub", (WARM, TARGET, POWER), Timing.ANY),
    "dry": Kind("mdi:air-humidifier-off", (POWER,), Timing.ANY),
    "cool": Kind("mdi:air-conditioner", (STATUS, WARM, TARGET, POWER), comfort=True),
    FRIDGE: Kind("mdi:fridge", (WARM, FREEZER, POWER), steady=True),
    "washer": Kind("mdi:washing-machine", (STATUS, LEFT, POWER), Timing.AWAKE),
    DRYER: Kind("mdi:tumble-dryer", (STATUS, LEFT, POWER), Timing.AWAKE),
    "dish": Kind("mdi:dishwasher", (STATUS, LEFT, POWER), Timing.AWAKE),
    "cook": Kind("mdi:stove", (STATUS, POWER)),
    "tv": Kind("mdi:television", (STATUS, POWER), night=True),
    "desk": Kind("mdi:desktop-tower-monitor", (POWER,), night=True),
    "vent": Kind("mdi:hvac", (STATUS, POWER)),
    "net": Kind("mdi:router-wireless", (POWER,), steady=True),
    "fan": Kind("mdi:fan", (STATUS, POWER), night=True),
    "light": Kind("mdi:lightbulb", (STATUS, POWER), night=True),
    OTHER: Kind("mdi:power-plug", (STATUS, POWER)),
}

# The part of the picture at the top of the dashboard that each kind is drawn as.
PICTURED = {CHARGER: "charger", WATER: "water", "heat": "heating", "store": "heating"}

# Parts of words, without accents, that name a kind. The first kind that matches is taken, so a
# narrow name stands before a wide one: a heat pump dryer is a dryer. A part with a space before or
# after it only matches where a word begins or ends.
_NAMES: tuple[tuple[str, str], ...] = (
    ("bike", " ebike| e bike|scooter|pedelec|bicycle|fahrrad|cykel|rower|fiets|bicicleta|velo "
             "|rothar"),
    (CHARGER, " ev |car charg|charging station|ev charg|evse|wallbox|zappi|easee|ohme|laadpaal"
              "|laadstation|ladestation|ladeboks|borne de recharge|cargador coche|punto de carga"
              "|colonnina|ladowarka samoch|carregador|luchtaire"),
    ("dish", "dish wash|dishwash|spulmaschine|geschirrspul|lave vaisselle|lavavajillas|lavaplatos"
             "|lavastoviglie|vaatwas|zmywark|lava loica|lava louca|opvask|miasnit"),
    (DRYER, "tumble|dryer|drier|trockner|seche linge|secadora|asciugatrice|droger|suszark"
            "|secar roupa|torretumbler|triomadoir"),
    ("dry", "dehumidif|entfeuchter|deshumidif|deumidif|ontvochtig|osuszacz|desumidif|affugter"),
    ("tub", "hot tub|hottub|jacuzzi| spa "),
    ("pool", " pool|piscin|zwembad|basen|schwimmbad|linn snamha"),
    (FRIDGE, "fridge|freezer|refrigerat|kuhlschrank|gefrier|frigo|congelat|congelador|nevera"
             "|koelkast|vriezer|lodowk|zamrazar|koleskab|fryser|cuisneoir|reoiteoir|combinado"),
    (WATER, "immersion|water heat|hot water|boiler|cylinder| eddi |warmwasser|chauffe eau"
            "|ballon d eau|termo electrico|calentador de agua|scaldabagno|scaldacqua|bojler"
            "|termoacumulador|esquentador|varmtvand|teitheoir uisce| dhw "),
    # Meant to run all day: told apart so that nobody is advised to turn them off.
    ("vent", " piv |positive input|mvhr| hrv |heat recovery|ventilation|luftung|lueftung"
             "|ventilazione|ventilacion|ventilacao|ventilatie|wentylacj|rekuperac| vmc | wtw "
             "|aerail"),
    ("net", "router|broadband|modem|network|ethernet|access point| wifi | wi fi |fritz box|server"
            "| nas |netzwerk|reseau|netwerk"),
    ("store", "storage heat|nachtspeicher|accumulat|acumulador"),
    ("cool", "air con|aircon|airco | ac |a c unit|klimaanlage|climatis|aire acondicionado"
             "|condizionator|klimatyz|ar condicionado|aerchoir"),
    ("heat", "heat pump|heatpump|heating|heater|radiator|warmepumpe|heizung|pompe a chaleur"
             "|chauffage|bomba de calor|calefac|pompa di calore|riscaldament|warmtepomp|verwarming"
             "|pompa ciepla|ogrzewan|aquecimento|varmepumpe|teaschaid"),
    ("washer", "washing|washer|waschmaschine|lave linge|lavadora|lavatrice|wasmachine|pralk"
               "|lavar roupa|vaskemaskine|niochain"),
    ("cook", "oven|cooker| hob |stove|microwave|air fryer|airfryer|kettle|induction|backofen| herd "
             "|mikrowelle|wasserkocher|plaque|bouilloire|horno|microondas|forno|oven|kookplaat"
             "|magnetron|piekarnik|mikrofal|czajnik|fogao| ovn |komfur|oigheann"),
    ("tv", " tv |televis|telly|fernseher| media|soundbar|playstation|xbox|console|telewizor"
           "|fjernsyn|teilifis"),
    ("fan", " fan |ventilat|ventilad|extractor|lufter|wentylat|ventola"),
    ("light", "light|lamp|licht|beleuchtung|lumiere|luces| luz |luci |oswietlen| lys |soilse"),
    ("desk", " pc |computer|desk|office|laptop|monitor|printer|buro|bureau|oficina"
             "|ufficio|kantoor|biurko|escritorio|kontor|oifig"),
)
_KNOWN = tuple((kind, tuple(parts.split("|"))) for kind, parts in _NAMES)

# Integrations that only ever speak for one kind of device.
_CHARGER_MAKERS = frozenset(
    "wallbox easee ohme ocpp tesla_wall_connector go_echarger goecharger_api2 zaptec keba openevse "
    "pod_point evnex v2c peblar blue_current garo_wallbox charge_amps easee_home".split()
)
_DOMAINS = {"water_heater": WATER, "climate": "heat", "media_player": "tv", "light": "light",
            "fan": "fan"}


def plain(text: str) -> str:
    """The text in lower case with no accents, one space between and around its words."""
    bare = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l").replace("ø", "o"))
    letters = "".join(letter for letter in bare if not unicodedata.combining(letter))
    return f" {' '.join(re.findall(r'[^\W_]+', letters))} "


def guess(names: Collection[str], platform: str | None, domains: Collection[str]) -> str:
    """The kind of a device from its *names*, the most telling first, and what else it reports."""
    for name in names:
        words = plain(name)
        for kind, parts in _KNOWN:
            if any(part in words for part in parts):
                return kind
    if platform in _CHARGER_MAKERS:
        return CHARGER
    return next((kind for domain, kind in _DOMAINS.items() if domain in domains), OTHER)
