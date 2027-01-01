# The tariff store

The integration reads its prices from a maintained tariff store of tariffs from around the world,
updated every day. A billing engine, written for the store, works out the bill from those tariffs.
This integration is the Home Assistant part around it: the cache, timers, repairs, storage and
entities.

```mermaid
flowchart LR
    S[Supplier and regulator<br/>sources] -->|weekly sync, reviewed<br/>pull request| ST[(Maintained tariff store)]
    P[Half-hourly price feeds] -->|three times a day| ST
    ST -->|nightly read, and half-hourly<br/>from 16:00 for price feeds| C[(Saved copy<br/>in Home Assistant)]
    C --> E[Prices, bands, windows,<br/>bill and savings]
```

## Data updates

The tariff and its prices are read from the store at start-up and every night shortly after
midnight, and held on disk so prices keep working with no network. Sensors move at every half hour
without another read. A tariff on a half-hourly price feed is read every half hour from 16:00 until
tomorrow's prices are held, and at any hour while the price in force is missing. With an import
meter set, the published prices are read back to the first day your meter history holds, so your
earlier bills can be priced. They are kept in memory, so a day is read once. Energy meters are read every minute, and only when you set them.

Tariffs come from the maintained service, with the store behind it. Requests include an anonymous
install ID, used for download limits and install counts, and a public key that says the request is from
this integration. The key is the same in every home on one version, and changes with each version.

Half-hourly prices come from the store, with a copy on the maintained service behind it. The copy is asked
only for a file the store cannot give, and that request carries no install ID.

The nightly read is spread over the first hour after midnight. After it, files nobody has needed for a
month are deleted once the saved folder is over 100 MB.

## When the store corrects a tariff

A price change is a new revision that starts today or later. A correction is different: the store
found a published revision was wrong and replaced it with one that starts on the same day. The wrong
revision is kept for the record, and nothing is priced against it again.

Your **Import price** and **Export price** sensors keep long-term statistics, and the Energy
dashboard reads them. After a correction, the hours saved from the first corrected day came from the
wrong file. What the integration does is your choice, under **Get the latest prices** in Configure:

| Choice | What happens |
| --- | --- |
| Rebuild the saved prices automatically (default) | The right price for each hour, under the revision in force then, is written over the saved hours from the first corrected day. Other hours are not touched |
| Ask me first | A repair names the first corrected day. Run the `utility_tariffs.rebuild_prices` action from that day when you are ready |
| Leave the saved prices as they are | Nothing is written |

Only this integration's price sensors are changed. A sensor or helper you built from them is not
rewritten, so check any cost you computed yourself over the corrected days. A tariff priced from a
half-hourly feed takes its prices from the feed, so a correction of the tariff file changes none of
its past prices and nothing is rebuilt. The `rebuild_prices` action answers with `hours_written`,
`sensors` and `first_day`. The bill so far and the savings are worked out from your meters' history
each time, so they follow a corrected tariff without a rebuild.

## How the tariffs are kept current

The integration never contacts a supplier. It reads only the maintained tariff store, which is
updated from the published sources on a schedule:

- **Plans and rates:** a weekly run reads every supplier or regulator source. The US sources run
  monthly. A run opens one pull request when a price changed, and a person reviews it before it
  reaches the store. A source that cannot be read opens an issue and does not stop the others.
- **Half-hourly prices** (a dynamic tariff such as Agile): the feeds are read three times a day and
  new complete days are added straight to the store.
- **Your install:** reads the store every night shortly after midnight, and again every half hour
  from 16:00 until tomorrow's prices are held. If the store cannot be read it keeps the saved
  prices and the sensors carry on.

What you can see about freshness today:

- **Price forecast** shows how far ahead the prices are known.
- **Next tariff change** shows the day the next revision the store holds takes effect.
- A repair appears when tomorrow's prices are still missing late in the evening.
- A repair appears when your plan's prices end within 14 days and the store holds nothing after
  them, and when this install has not reached the store for 3 days. Both clear on their own.
- The diagnostics download lists the revision, the first and last price held, and whether the
  store was unreachable at the last read.

A price change is always a new numbered revision, so a tariff in use never changes under you.

The store is synced on its own schedule, whatever version of this integration you run. An older
release still reads current prices at its next nightly read, with nothing to update. Only a change
in the format of a tariff, which is rare, can need a newer release. The integration then keeps the
prices it already holds.

To read the store now instead of waiting for tonight, open the integration's options, tick **Read
the tariff store again now** and save. Tick **Delete the saved tariff files first** to throw away
the saved copies of the tariff and its prices and fetch them again. Use that if prices look wrong.
It is refused while the store cannot be reached, because the saved files are then all the
integration has to run on.

## The format

A tariff is a JSON file with no code and no formulas. There are three kinds of file:

| File | Holds |
| --- | --- |
| `tariffs/electricity/index.json` | The countries, each with the checksum of its index |
| `tariffs/electricity/<cc>/index.json` | The country's shared values, then its providers, tariffs and revisions |
| `tariffs/electricity/<cc>/<provider>/<tariff>/<n>.json` | One revision of one tariff |

Each file is checked against the checksum in the level above before it is used. A price change is
always a new numbered revision. The layout is the one in the table above.
