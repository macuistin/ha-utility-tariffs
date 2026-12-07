# Troubleshooting

## Common problems

- **Setup says the store could not be read.** Check that Home Assistant can reach
  `raw.githubusercontent.com` over https, then try again.
- **Prices stopped updating.** The held prices keep working while the store is unreachable. For a
  price-feed tariff, a repair issue appears if tomorrow's prices are still missing after 22:00.
- **The bill is empty.** Set an import meter in the options. It must be a kWh sensor that only
  rises.
- **The integration shows "Not loaded" after an update, with nothing in its own log.** Open
  **Settings > System > Logs**, choose **Show raw logs** and look for `Setup failed for custom
  integration 'utility_tariffs'` with `cannot import name`. Home Assistant keeps one copy of the
  `utility-tariffs-lib` package for every integration. If another installed integration pins an
  older exact version, it can put the older copy back, and this integration then cannot import
  what it needs. Update that integration to a release that uses the same library version as this
  one (the version is in this integration's `manifest.json` under `requirements`), then restart
  Home Assistant with internet access.
- **The dashboard shows "Timeout waiting for strategy element".** Home Assistant waits five
  seconds for the dashboard's script and does not ask again. The script defines its element again
  for 30 seconds, asks the integration again while it starts, and rebuilds a page that timed out,
  so a reload fixes what is left. If it still shows, type `window.utilityTariffsStrategy` in the
  browser console: no value means the script never reached the page (check Settings, Dashboards,
  Resources for `utility-tariffs-strategy.js`), and a value says when it ran. A dashboard in YAML
  mode keeps its own resource list, so add `/utility_tariffs/utility-tariffs-strategy.js` as a
  JavaScript module there. The pasteable example in `docs/examples` needs no script.
- **Reporting a bug.** Open the integration, choose the three dots, **Download diagnostics**, and
  attach the file. Your area and the names of your energy sensors are removed from it.
  On a tiered plan it also says which day the bill period started, the kWh counted in it and the
  price of the next kWh, so a wrong tier price can be checked against your meter.
- **A log for a wrong price.** Open the integration, choose **Enable debug logging**, wait a
  minute, then choose **Disable debug logging**. Home Assistant downloads the log. Attach it with
  the diagnostics file. Each refresh of a tier price writes one line with the kWh counted.

## Known limitations

- Electricity and gas. One tariff of each per Home Assistant. Water and heating oil are not supported yet.
- Prices are only as current as the tariff store. A plan the store does not hold can be typed in as
  your own rates, but public holidays are not applied to those.
- The bill is an estimate from the meters you choose and can differ from your supplier's by small
  amounts. Plan ranking is a comparison of past use, not a forecast, and ignores exit fees and
  contract terms.
- Nothing is guessed for prices that are not published yet.
