---
description: "How the bundled bill dashboard is built and what the standard cards allow"
paths:
  - "custom_components/utility_tariffs/dashboard*.{py,yaml}"
  - "custom_components/utility_tariffs/strategy.py"
  - "custom_components/utility_tariffs/frontend/**"
  - "docs/examples/**"
---

# The bill dashboard

- `docs/examples/bill-dashboard.yaml` is the source. `dashboard_bill.yaml` is a byte copy of it
  (a test compares them), so edit the example and copy it.
- The first view is the front page. Every other view is a `subview` with `back_path: bill`, opened
  by a relative `navigation_path` on a heading or a tile. A markdown link does not navigate.
- A picture is an SVG the markdown card builds in a template and shows as
  `<img width="100%" src="data:image/svg+xml,{{ svg | urlencode }}">`. Markdown drops `style` and
  `align`, and draws borders on a table, so layout goes inside the SVG. `<ha-icon>` and
  `<ha-alert>` work in markdown.
- An image cannot read the theme. Text in a picture uses `EXAMPLE_INK` (`dashboard.py`), and the
  built dashboard swaps it for the theme's colour from the `dark` flag the script sends.
- Every entity id in the example is in `EXAMPLE_ENTITIES`. A tile for a sensor that needs an
  option is in `OPTIONAL_ENTITIES`, and a picture that reads one shows an `ha-alert` without it.
- A figure on a page comes from a sensor. Show a message when the sensor has no value. Never
  put an example number on a page.
- Check a change on a real Home Assistant at phone and laptop width, in both themes, before
  replacing the pictures in `docs/images/`.
- Every card is a standard one. Do not add a card that needs installing: draw it as a picture.
- A table is a picture too. Keep a picture 400 units wide, so it reads on a phone, and work out
  its height from the rows it draws.
- The dashboard is written in English. `dashboard_text/<language>.json` maps each English phrase of
  the YAML to that language, and `dashboard_text.py` swaps them in when the dashboard is built. A
  key is the exact text in the YAML, so changing a phrase means changing its key in every file
  (`tests/test_dashboard_text.py` fails on a key the YAML lacks). A plain word under 12 characters
  is swapped only as a whole text node, quoted string or title. A key may hold markup or a width
  where a longer language needs room. Never translate a string the template looks up, such as
  `'Your plan'` in `plan_lines`.
