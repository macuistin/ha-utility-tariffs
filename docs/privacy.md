# Privacy

The integration works from a maintained tariff store. This page says what leaves your Home Assistant
when it reads that store, and what does not.

## What is sent

Each night the integration asks the store's service for the files of the plans you follow. A request
carries:

- An anonymous id for this installation. It is made from your Home Assistant instance id in a way
  that cannot be turned back into it, and it is the same every day. It lets us count how many
  installations are active, once each, without knowing who they are.
- The version of this integration and of the tariff library it uses.
- The files asked for, which means the country, supplier and plan you follow.

The service also sees what any web server sees: your network address. It uses it to tell which
country and network a request comes from, and does not store it.

## What is not sent

Nothing about your home or your use: not your meter readings, your costs, your bills, your location,
your Home Assistant name or any of your entities. Your plan choices stay in Home Assistant.

## What it is used for

Counting active installations by version, country and plan, so we know which plans and which
Home Assistant versions to look after. Nothing is sold or shared. The counts are totals, never a list
of installations.

## If the service is not reachable

The integration reads the store directly and sends none of the above. It sends only the file path it
asks for. Prices keep working from the copy saved on disk with no network at all.
