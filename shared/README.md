# utility-ha-lib

Home Assistant code shared by integrations that cost a home's devices.

| Module | What it does |
| --- | --- |
| `loading` | Serves an integration's dashboard scripts and keeps its one Lovelace resource |
| `prefs` | The Energy dashboard's list of devices, and an integration's own settings beside it |
| `groups` | Groups energy sensors by Home Assistant device and suggests which to count |
| `looks` | Finds the readings and cars to show with each device |
| `energy_prefs` | Reads and writes the Energy dashboard's settings |
| `weather` | Whether tomorrow is dry enough to dry washing |

The arithmetic is `utility-devices-lib`. The tests are this repository's, which run the
integration on a real Home Assistant.
