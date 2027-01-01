// The tariff tile: what a tariff is costing right now, as a card, and the detail behind it on a tap.
//
// The integration serves this file and loads it beside the dashboard strategy. The card asks the
// websocket command `utility_tariffs/tiles` what each tariff holds, reads the live figures from
// the entities it names and the hours of the day from the cost statistics. It works nothing out
// about a tariff itself: every price and every total is the integration's.

const CARD = "utility-tariffs-tile";
const SHEET = "utility-tariffs-tile-sheet";
const HOUR = 3600000;
const SIZES = { large: 248, wide: 120, half: 184, small: 120 };
const NAVY = "#0a1c30";
const LEVELS = { low: "#4fdcc0", mid: "#ffc857", high: "#ff8a6b" };
const COST = "#ff8a6b";
const EARN = "#4fdcc0";
const SERVICES = {
  electricity: { colour: "#ffc857", d: "M13 2 5 13h6l-1 9 8-11h-6z" },
  gas: { colour: "#ffc857", d: "M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 1-9z" },
  water: { colour: "#7cc8f5", d: "M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z" },
  heating: { colour: "#ff9a76", d: "M5 6v12M10 6v12M14 6v12M19 6v12M3 9h18M3 15h18" },
  custom: { colour: "#c9b6f5", d: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4l3 2" },
};

// The lines a bill names in English whatever the language: those of a tariff with typed-in rates.
const LINE_WORDS = { Standing: "line_standing", Levy: "line_levy", VAT: "line_vat", Saving: "line_saving", Export: "line_export", Credit: "line_export" };

// Every word the tile shows. The other languages are the files in words/, read for the user's
// language when the page opens. A word one of them lacks is shown in English.
const WORDS = {
  en: {
    electricity: "Electricity", gas: "Gas", water: "Water", heating: "Heating",
    costing: "{name} is costing you", earning: "{name} is earning you",
    cost_at: "{from} to {to} cost you", earned_at: "{from} to {to} earned you",
    costs: "{name} costs", has_cost: "{name} has cost you", has_made: "{name} has made you",
    an_hour: "an hour", right_now: "right now", nothing: "Nothing", today: "today", per: "per {unit}",
    buying: "Buying {kw} at {price} per kWh", buying_short: "Buying {kw}",
    selling: "Selling {kw} at {price} per kWh", selling_short: "Selling {kw}",
    idle: "Not buying or selling", used: "{amount} used today", used_at: "{amount} used today at {price} per {unit}",
    rate_until: "{band} rate until {time}", rate: "{band} rate", until: "until {time}",
    use_now: ", so use it now", lowest_at: ", lowest {price} at {time}",
    level_low: "Low", level_mid: "Mid", level_high: "High", below_zero: "Below zero",
    old_prices: "Old prices, from {day}", old_short: "Old prices", paused: "Money figures are paused",
    add_meter: "Add your meter to see what you spend",
    spent_today: "Spent today", made_today: "Made today", spent_by: "Spent by {time}", made_by: "Made by {time}",
    heading: "Bill heading for", heading_short: "Heading for", last_bill: "Last bill",
    open: "Open the breakdown", close: "Close", all: "All tariffs", dashboard: "Dashboard",
    about: "About these figures", replay: "Replay today", pause: "Pause", now: "Now",
    tab_now: "Now", tab_today: "Today", tab_bill: "This bill", tab_last: "Last bill",
    info: "{plan}. Costs come from your own meters at the price in force, so your supplier’s bill can differ a little.",
    needs: "Needs you", cheaper: "{plan} would have saved you {amount} on your last bill", cheaper_bills: "{plan} would have saved you {amount} over your last {n} bills",
    cheaper_year: "{plan} would cost {amount} less over the next 12 months",
    home_using: "Home using {kw}", from_solar: "{kw} from solar", from_battery: "{kw} from the battery",
    from_grid: "{kw} from the grid", selling_rest: "Selling the other {kw}", money_hour: "{amount} an hour",
    buying_grid: "Buying from the grid", selling_grid: "Selling to the grid",
    kw_at: "{kw} at {price} per kWh",
    battery_all: "Battery gives {kw}, all you use", battery_share: "Battery gives {kw}, {share} of use",
    battery_gives: "Battery gives {kw}", battery_short: "Battery {kw}",
    prices_two: "Prices today and tomorrow, per {unit}", prices_one: "Prices today, per {unit}",
    tomorrow: "Tomorrow", tomorrow_later: "Tomorrow’s prices are not published yet.",
    best: "Best time to run something", best_note: "Saving compared with starting now.",
    dishwasher: "Dishwasher", car: "Car", washing_machine: "Washing machine",
    dryer: "Tumble dryer", hot_water: "Hot water",
    when_now: "now", when_today: "today {time}", when_tonight: "tonight {time}", when_tomorrow: "tomorrow {time}",
    job_costs: "costs {amount}", job_earns: "earns {amount}", job_saves: ", saves {amount}", job_solar: ", {kwh} from solar",
    best_note_solar: "Saving compared with starting now. Solar counts at what selling it would pay.",
    hours_so_far: "Today so far, hour by hour", hours_to: "Today up to {time}, hour by hour",
    hour_cost: "{from} to {to}: cost {amount}", hour_earned: "{from} to {to}: earned {amount}",
    no_hours: "The hours of today appear here once the first one is priced.",
    usual_less: "A usual {weekday} costs {usual} by {time}. Today is {gap} less.",
    usual_more: "A usual {weekday} costs {usual} by {time}. Today is {gap} more.",
    saved_both: "Solar and the battery saved you {amount} today.", saved_solar: "Solar saved you {amount} today.",
    bill_day: "This bill, day {day} of {days}", this_bill: "This bill", so_far: "{amount} so far",
    heading_for: "heading for {amount}", last_was: "Last bill {amount}", total: "Total",
    line_standing: "Standing charge", line_levy: "Monthly charge", line_vat: "VAT", line_saving: "Saving", line_export: "Export", line_export_rate: "Export {rate}",
    bill_less: "Heading for {amount}, {gap} less than your last bill.",
    bill_more: "Heading for {amount}, {gap} more than your last bill.",
    period_saved: "Solar and the battery have saved {amount} on this bill.",
    period_split: "Solar saved {solar} and the battery {battery} on this bill.",
    last_title: "Last bill, {from} to {to}", a_day: "A day", days: "{n} days", bought: "Bought",
    bill_to: "Bill to {day}: {amount}", coming: "This bill, heading for {amount}",
    no_bill: "The bill appears here after the first whole day.", no_last: "The last bill appears here after the first whole bill period.",
    list_today: "Each line shows today, hour by hour.", no_meter: "No meter yet", reading: "Waiting for your meter to move", late_use: "Your utility gives the energy later",
    spent_sub: "Spent today {amount}", made_sub: "Made today {amount}",
    loading: "Reading your tariff", none: "Add a tariff in Utility Tariffs to see it here.",
    missing: "This tariff is no longer set up.",
  },
};

const esc = (text) => String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const r1 = (n) => Math.round(n * 10) / 10;
const num = (value) => { const n = Number.parseFloat(value); return Number.isFinite(n) ? n : null; };
/* A power as the picture of the home labels it, so the words beside it give the same figure. */
const watts = (voice, kw) => (Math.abs(kw) < 0.995 ? `${Math.round(Math.abs(kw) * 100) * 10} W` : voice.kw(Math.abs(kw)));

/* What a card needs from Home Assistant to put a figure into words. */
class Voice {
  constructor(hass, tile) {
    this.lang = hass?.locale?.language || hass?.language || "en";
    this.zone = hass?.config?.time_zone || "UTC";
    this.words = WORDS[this.lang] || WORDS[this.lang.split("-")[0]] || WORDS.en;
    this.currency = tile?.currency || hass?.config?.currency || "EUR";
    this.twelve = hass?.locale?.time_format === "12";
    this.parts = new Intl.DateTimeFormat("en-GB", { timeZone: this.zone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  say(key, values = {}) {
    const text = this.words[key] ?? WORDS.en[key] ?? key;
    return text.replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");
  }

  /* A bill line by its name in the user's language. A line the bill names itself is left as it is. */
  line(name) {
    if (Object.hasOwn(LINE_WORDS, name)) return this.say(LINE_WORDS[name]);
    // Selling by time of day has a line for each rate: "Export " and the rate's own name.
    // The rate for all other times is itself named Export, so that line says the word once.
    if (!name.startsWith("Export ")) return name;
    const rate = name.slice(7);
    return rate === "Export" ? this.say("line_export") : this.say("line_export_rate", { rate });
  }

  money(amount, digits = 2) {
    try {
      return new Intl.NumberFormat(this.lang, { style: "currency", currency: this.currency, minimumFractionDigits: digits, maximumFractionDigits: digits }).format(amount).replace("-", "−");
    } catch {
      return `${amount.toFixed(digits)} ${this.currency}`;
    }
  }

  /* A price for one unit: three places for a price under one, as a kWh usually is. */
  price(amount) { return this.money(amount, Math.abs(amount) < 1 ? 3 : 2); }

  kw(power) { return `${new Intl.NumberFormat(this.lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(power)} kW`; }

  share(value) { return new Intl.NumberFormat(this.lang, { style: "percent", maximumFractionDigits: 0 }).format(value); }

  number(value) { return new Intl.NumberFormat(this.lang, { maximumFractionDigits: value < 10 ? 2 : 1 }).format(value); }

  amount(value, unit) { return `${this.number(value)} ${unit}`; }

  clock(ms) {
    return new Intl.DateTimeFormat(this.lang, { timeZone: this.zone, hour: "2-digit", minute: "2-digit", hourCycle: this.twelve ? "h12" : "h23" }).format(ms);
  }

  day(value) {
    const ms = typeof value === "string" && value.length === 10 ? Date.parse(`${value}T12:00:00Z`) : value;
    return new Intl.DateTimeFormat(this.lang, { timeZone: typeof value === "string" && value.length === 10 ? "UTC" : this.zone, day: "numeric", month: "short" }).format(ms);
  }

  weekday(ms) { return new Intl.DateTimeFormat(this.lang, { timeZone: this.zone, weekday: "long" }).format(ms); }

  /* The date and the hour of the day at a moment, in Home Assistant's time zone. */
  local(ms) {
    const found = Object.fromEntries(this.parts.formatToParts(ms).map((part) => [part.type, part.value]));
    return { day: `${found.year}-${found.month}-${found.day}`, hour: Number(found.hour), hod: Number(found.hour) + Number(found.minute) / 60 };
  }
}

/* One copy of what the integration says, shared by every tile on the page. */
const store = {
  picture: null, // the picture of the home with its power, which its own script puts here
  hass: null, tiles: null, dashboard: null, hours: {}, used: {}, failed: false, listeners: new Set(), asked: 0, askedHours: 0,

  watch(listener) { this.listeners.add(listener); return () => this.listeners.delete(listener); },

  tell() { for (const listener of this.listeners) listener(); },

  /* The words of the user's language, asked for once. */
  async readWords(hass) {
    const wanted = (hass.locale?.language || hass.language || "en").split("-")[0];
    if (wanted === "en" || WORDS[wanted] || this.wanted === wanted) return;
    this.wanted = wanted;
    try {
      const found = await fetch(`/utility_tariffs/words/${wanted}.json`);
      if (!found.ok) return;
      WORDS[wanted] = await found.json();
      this.tell();
    } catch (err) {
      console.error("Utility Tariffs: could not read the words of this language", err);
    }
  },

  async refresh(hass, force = false) {
    this.hass = hass;
    this.readWords(hass);
    const now = Date.now();
    if (!force && now - this.asked < 55000) return;
    this.asked = now;
    try {
      const found = await hass.callWS({ type: "utility_tariffs/tiles" });
      this.tiles = found.tiles;
      this.dashboard = found.dashboard;
      this.failed = false;
    } catch (err) {
      this.failed = true;
      console.error("Utility Tariffs: could not read the tiles", err);
    }
    this.tell();
    if (force || now - this.askedHours > 290000) await this.readHours(hass);
  },

  /* Four weeks of hourly cost for each tariff, and today's use for a tariff that leads with it. */
  async readHours(hass) {
    if (!this.tiles?.length) return;
    this.askedHours = Date.now();
    const ids = this.tiles.flatMap((tile) => Object.values(tile.statistics));
    const meters = this.tiles.filter((tile) => tile.service !== "electricity" && tile.meters.import).map((tile) => tile.meters.import);
    const start = new Date(Date.now() - 29 * 24 * HOUR).toISOString();
    try {
      const [costs, used] = await Promise.all([
        hass.callWS({ type: "recorder/statistics_during_period", start_time: start, statistic_ids: ids, period: "hour", types: ["change"] }),
        meters.length ? hass.callWS({ type: "recorder/statistics_during_period", start_time: new Date(Date.now() - 25 * HOUR).toISOString(), statistic_ids: meters, period: "hour", types: ["change"] }) : {},
      ]);
      this.hours = costs || {};
      this.used = used || {};
    } catch (err) {
      console.error("Utility Tariffs: could not read the cost of each hour", err);
    }
    this.tell();
  },
};

/* The net cost of each hour, by day: what was bought less what was sold. */
function hoursByDay(tile, voice) {
  const days = {};
  const add = (rows, sign) => {
    for (const row of rows || []) {
      if (row.change === null || row.change === undefined) continue;
      const at = voice.local(typeof row.start === "number" ? row.start : Date.parse(row.start));
      days[at.day] ??= Array(24).fill(null);
      days[at.day][at.hour] = (days[at.day][at.hour] ?? 0) + sign * row.change;
    }
  };
  add(store.hours[tile.statistics.import], 1);
  add(store.hours[tile.statistics.export], -1);
  return days;
}

/* What the same weekday cost by this hour over the last four weeks, with at least three to go on. */
function usualDay(days, now, voice) {
  const today = voice.local(now);
  const sums = [];
  for (let week = 1; week <= 4; week++) {
    const hours = days[voice.local(now - week * 7 * 24 * HOUR).day];
    if (hours && hours.slice(0, today.hour).every((v) => v !== null)) sums.push(hours.slice(0, today.hour).reduce((a, b) => a + b, 0));
  }
  if (sums.length < 3 || today.hour < 1) return null;
  const mine = (days[today.day] || []).slice(0, today.hour);
  if (mine.length < today.hour || mine.some((v) => v === null)) return null;
  return { usual: sums.reduce((a, b) => a + b, 0) / sums.length, today: mine.reduce((a, b) => a + b, 0) };
}

/* The prices held, as times in milliseconds, and the runs of one band or level. */
function slotsOf(tile) {
  return (tile.prices || []).map((row) => ({ s: Date.parse(row.start), e: Date.parse(row.end), p: row.price, x: row.export_price, band: row.band, level: row.level, name: tile.dynamic ? (row.price < 0 ? "below" : row.level) : row.band }));
}
const slotAt = (slots, ms) => slots.find((slot) => ms >= slot.s && ms < slot.e) ?? null;
function nextChange(slots, ms) {
  const now = slotAt(slots, ms);
  if (!now) return null;
  let j = slots.indexOf(now) + 1;
  while (j < slots.length && slots[j].name === now.name) j++;
  return j < slots.length ? slots[j] : { s: slots.at(-1).e, last: true };
}

/* Everything a tile and its breakdown say about one tariff at one moment. `at` replays an hour. */
function story(tile, hass, at = null) {
  const voice = new Voice(hass, tile);
  const say = (key, values) => voice.say(key, values);
  const state = (key) => hass.states[tile.entities[key]];
  const value = (key) => num(state(key)?.state);
  const now = Date.now();
  const shown = at ?? now;
  const electricity = tile.service === "electricity";
  const name = say(tile.service) === tile.service ? tile.title : say(tile.service);
  const slots = slotsOf(tile);
  const slot = slotAt(slots, shown);
  const price = slot?.p ?? value("import_price");
  const unit = (tile.price_unit || "").split("/")[1] || "kWh";
  const days = hoursByDay(tile, voice);
  const today = voice.local(now);
  const hours = days[today.day] || Array(24).fill(null);
  const old = state("import_price")?.attributes?.out_of_date === true || !!tile.out_of_date;
  const metered = tile.powers !== null;
  const base = { voice, tile, name, slots, slot, price, per: unit, days, hours, now, shown, at, electricity, old, metered, hod: voice.local(shown).hod,
    heading: num(state("bill_so_far")?.attributes?.projected_bill), last: value("last_bill"), spent: tile.cost_today,
    solar: electricity && !!tile.meters.house, battery: electricity && !!tile.meters.battery_discharge, charge: num(hass.states[tile.battery_soc]?.state),
    buy: 0, sell: 0, rate: null, pill: null, known: metered && !old };
  if (old) {
    return { ...base, lead: name, big: price === null ? "" : voice.price(price), unit: say("per", { unit }), flow: { long: say("old_prices", { day: voice.day(tile.out_of_date || state("import_price")?.attributes?.last_priced_day || now) }), short: say("old_short"), d: "M8 4v5M8 12v.01", colour: "#dcebf2" }, until: say("paused"), untilShort: say("paused") };
  }
  const next = nextChange(slots, shown);
  const lowest = slots.filter((q) => q.s > shown && q.s < shown + 14 * HOUR).reduce((a, b) => (a === null || b.p < a.p ? b : a), null);
  if (tile.dynamic && slot) base.pill = { text: say(slot.p < 0 ? "below_zero" : `level_${slot.level}`), colour: slot.p < 0 ? EARN : LEVELS[slot.level] };
  const untilShort = !next || next.last ? "" : say("until", { time: voice.clock(next.s) });
  const until = !slot || !next || next.last ? "" : base.pill
    ? untilShort + (slot.p < 0 ? say("use_now") : slot.level === "high" && lowest ? say("lowest_at", { price: voice.money(lowest.p), time: voice.clock(lowest.s) }) : "")
    : say("rate_until", { band: slot.band, time: voice.clock(next.s) });
  if (!electricity) return other({ ...base, until: "", untilShort: "" }, say);
  if (!metered) {
    return { ...base, lead: say("costs", { name }), big: price === null ? "" : voice.price(price), unit: say("per", { unit }), flow: { long: until, short: slot && !base.pill ? say("rate", { band: slot.band }) : untilShort, d: "", colour: LEVELS[slot?.level] || "#dcebf2" }, until: say("add_meter"), untilShort: say("add_meter") };
  }
  if (at !== null) return replayed({ ...base, until, untilShort }, say);
  if (value("cost_rate") === null && tile.powers.import === undefined) { // just started, or read from its history: no power
    const quiet = say(tile.late ? "late_use" : "reading");
    return { ...base, waiting: true, lead: say("costs", { name }), big: price === null ? "" : voice.price(price), unit: say("per", { unit }), flow: { long: until || quiet, short: quiet, d: "", colour: LEVELS[slot?.level] || "#dcebf2" }, until: quiet, untilShort: quiet };
  }
  const buy = num(state("cost_rate")?.attributes?.import_power_kw) ?? tile.powers.import ?? 0;
  const sell = num(state("cost_rate")?.attributes?.export_power_kw) ?? tile.powers.export ?? 0;
  const sold = slot?.x ?? value("export_price") ?? 0;
  const rate = value("cost_rate") ?? buy * (price ?? 0) - sell * sold;
  const gain = buy > 0.05 && rate < 0;
  const flow = buy > 0.05 ? { long: say("buying", { kw: voice.kw(buy), price: voice.price(price ?? 0) }), short: say("buying_short", { kw: voice.kw(buy) }), d: "M8 3v10M3.5 8.5 8 13l4.5-4.5", colour: gain ? EARN : COST }
    : sell > 0.05 ? { long: say("selling", { kw: voice.kw(sell), price: voice.price(sold) }), short: say("selling_short", { kw: voice.kw(sell) }), d: "M8 13V3M3.5 7.5 8 3l4.5 4.5", colour: EARN }
      : { long: say("idle"), short: say("idle"), d: "M3 8h10", colour: "#dcebf2" };
  const still = Math.abs(rate) < 0.005;
  return { ...base, buy: buy > 0.05 ? buy : 0, sell: buy > 0.05 ? 0 : sell > 0.05 ? sell : 0, gain, rate, sold, lead: say(rate < -0.005 ? "earning" : "costing", { name }),
    big: still ? say("nothing") : voice.money(Math.abs(rate)), unit: say(still ? "right_now" : "an_hour"), flow, until, untilShort };
}

/* An earlier hour of today: what it cost, from the hours the integration priced. */
function replayed(base, say) {
  const { voice, hours, slot, shown } = base;
  const hour = voice.local(shown).hour;
  const cost = hours[hour - 1] ?? 0;
  const spent = hours.slice(0, hour).reduce((a, b) => a + (b ?? 0), 0);
  const flow = { long: slot && !base.pill ? say("rate", { band: slot.band }) : "", short: "", d: "", colour: "#dcebf2" };
  return { ...base, rate: cost, spent, lead: say(cost < -0.005 ? "earned_at" : "cost_at", { from: voice.clock(shown - HOUR), to: voice.clock(shown) }), big: voice.money(Math.abs(cost)), unit: say("an_hour"), flow, until: "", untilShort: "" };
}

/* Gas, water and anything else: what today has cost, and how much was used. */
function other(base, say) {
  const { voice, tile, name, price, metered } = base, unit = base.per;
  if (!metered || tile.late) {
    const why = say(metered ? "late_use" : "add_meter");
    return { ...base, known: base.known && metered, lead: say("costs", { name }), big: price === null ? "" : voice.price(price), unit: say("per", { unit }), flow: { long: "", short: "", d: "", colour: "#dcebf2" }, until: why, untilShort: why };
  }
  const midnight = base.now - voice.local(base.now).hod * HOUR - 60000;
  const rows = (store.used[tile.meters.import] || []).filter((row) => (typeof row.start === "number" ? row.start : Date.parse(row.start)) >= midnight);
  const used = rows.reduce((a, row) => a + (row.change ?? 0), 0);
  const meterUnit = store.hass?.states[tile.meters.import]?.attributes?.unit_of_measurement || unit;
  const amount = rows.length ? voice.amount(used, meterUnit) : null;
  const colour = (SERVICES[tile.service] || SERVICES.custom).colour;
  return { ...base, lead: say(tile.cost_today < 0 ? "has_made" : "has_cost", { name }), big: voice.money(Math.abs(tile.cost_today ?? 0)), unit: say("today"),
    flow: { long: amount === null ? "" : price === null ? say("used", { amount }) : say("used_at", { amount, price: voice.price(price), unit }), short: amount === null ? "" : say("used", { amount }), d: "", colour } };
}

/* The story with the power of the home in it, as the dashboard tells it, once that script is here. */
function told(tile, hass, at = null) {
  const st = story(tile, hass, at), { picture } = store;
  if (!picture || !st.electricity || !st.metered) return st;
  const found = picture.moment(st, hass, picture.record.of(tile, st.voice), tile.drawn ?? [], tile.power_sensors ?? null);
  return st.waiting && found.waiting === false ? { ...found, until: "", untilShort: "" } : found; // its power is known after all
}

/* The entities whose change the card and the breakdown are drawn again for. */
const heard = (tile) => [...Object.values(tile.entities), tile.battery_soc, ...Object.values(tile.power_sensors ?? {}).flat(), ...(tile.drawn ?? []).map((one) => one.look.shows.power)].filter(Boolean);

/* What the battery is giving the home now, in kW, and the share of the home's use that is. */
function batteryUse(st) {
  if (!st.electricity || !st.known || !st.battery) return null;
  const meters = st.tile.powers ?? {};
  const power = st.power ?? (st.at === null ? { battery: (meters.battery_charge ?? 0) - (meters.battery_discharge ?? 0), home: meters.house ?? null } : null);
  const kw = -(power?.battery ?? 0);
  return kw >= 0.05 ? { kw, share: power.home > 0 ? Math.min(kw / power.home, 1) : null } : null;
}

/* The lines under the headline: what the grid does and what the battery gives. Without room for
   two lines they share one, and the battery takes it alone while nothing is bought or sold. */
function flowLines(st, { long, two }) {
  const own = long ? st.flow.long : st.flow.short, cell = batteryUse(st);
  if (!cell) return flowRow(st, own, "flowrow");
  const { voice } = st, values = { kw: watts(voice, cell.kw), share: cell.share === null ? "" : voice.share(cell.share) };
  const brief = [voice.say("battery_short", values), values.share].filter(Boolean).join(" · "); // beside the house there is no room for a sentence
  const full = !long || !two ? brief : voice.say(cell.share === null ? "battery_gives" : cell.share >= 0.995 ? "battery_all" : "battery_share", values);
  const line = (text) => flowRow({ flow: { d: "M3 5h10v9H3zM6 2.5h4", colour: EARN } }, text, "flowrow battery");
  if (!(st.buy > 0 || st.sell > 0)) return line(full);
  if (two) return flowRow(st, own, "flowrow") + line(full);
  return flowRow(st, [st.flow.short, voice.say("battery_short", values)].filter(Boolean).join(" · "), "flowrow");
}

let pictures = 0;
/* The picture: the sky of the hour, the home with what it has, and the way energy is moving. */
function scene(st, { w, h, s, low = 0, east = 0.52 }) {
  const t = st.hod, ground = h - 6, id = `utt${++pictures}`;
  const phase = t < 7 || t >= 18 ? "night" : t < 9 ? "dawn" : t >= 16 ? "dusk" : "day";
  const sky = { night: ["#071426", "#14324f"], dawn: ["#15385f", "#5d7399"], dusk: ["#15385f", "#5d7399"], day: ["#114672", "#3a8dbd"] }[phase];
  const land = phase === "night" ? ["#0c2139", "#091a2e"] : ["#0f3d60", "#0b2f4c"];
  const poleX = w - 22 * s, houseX = poleX - 150 * s, top = ground - 66 * s;
  const mast = { x: houseX + 61 * s, y: ground + 2 - 60 * s }, from = { x: poleX, y: top + 3 * s };
  const mid = { x: (from.x + mast.x) / 2, y: Math.max(from.y, mast.y) + 12 * s };
  const cable = `M${r1(from.x)} ${r1(from.y)}Q${r1(mid.x)} ${r1(mid.y)} ${r1(mast.x)} ${r1(mast.y)}`;
  const at = { x: (from.x + 2 * mid.x + mast.x) / 4, y: (from.y + 2 * mid.y + mast.y) / 4 };
  const slope = (Math.atan2(mast.y - from.y, mast.x - from.x) * 180) / Math.PI;
  const way = !st.known ? "still" : st.buy > 0 ? "in" : st.sell > 0 ? "out" : "still";
  const colour = way === "in" && !st.gain ? COST : EARN;
  let stars = "";
  if (phase === "night") for (let i = 0; i < 40; i++) stars += `M${r1(((i * 0.61803) % 1) * w)} ${r1(6 + (((i * 37) % 100) / 100) * ground * 0.6)}h.01`;
  const hill = (base, rise, k, off) => { let d = `M0 ${h}`; for (let i = 0; i <= 60; i++) d += `L${r1((w * i) / 60)} ${r1(ground - base - rise * (0.5 + 0.35 * Math.sin((i / 5) * k + off) + 0.15 * Math.sin((i / 5) * k * 2.3 + off)))}`; return `${d}V${h}Z`; };
  const light = Math.min(Math.max((t - 7) / 11, 0), 1), sunR = Math.max(8, 11 * s);
  const charge = Math.min(Math.max((st.charge ?? 50) / 100, 0), 1);
  const service = SERVICES[st.tile.service] || SERVICES.custom;
  const sun = phase === "night" || w < 340 ? "" : `<circle cx="${r1(w * (east + (0.92 - east) * light))}" cy="${r1(Math.min(low + sunR + 10 + (1 - Math.sin(Math.PI * light)) * (h - low) * 0.45, top - sunR - 10))}" r="${r1(sunR)}" fill="#ffe9ad"/>`;
  const moon = phase === "night" && w >= 340 ? `<g transform="translate(${r1(w * 0.78)} ${r1(low + sunR + 12)}) scale(${(sunR / 10).toFixed(2)})"><path d="M2-9.5A9.5 9.5 0 1 0 9.5 3 7.5 7.5 0 0 1 2-9.5z" fill="#e8eef5"/></g>` : "";
  const glow = phase === "dawn" || phase === "dusk" ? `<circle cx="${r1(w * 0.8)}" cy="${ground}" r="${r1(h * 0.7)}" fill="url(#${id}g)"/>` : "";
  const cw = r1(Math.max(1.4, 1.5 * s));
  const grid = st.electricity
    ? `<g fill="none" stroke-linecap="round"><path d="M${r1(poleX)} ${ground + 2}V${r1(top)}M${r1(poleX - 8 * s)} ${r1(top + 3 * s)}h${r1(16 * s)}" stroke="#a9bdcc" stroke-width="${r1(2.6 * s)}"/><path d="M${r1(poleX)} ${r1(top + 3 * s)}Q${r1(poleX + 14 * s)} ${r1(top + 9 * s)} ${w + 4} ${r1(top + 2 * s)}" stroke="#a9bdcc" stroke-width="${cw}"/><path d="${cable}" stroke="#d5e4ee" stroke-width="${cw}"/>${way === "still" ? "" : `<path class="flow ${way}" style="animation-delay:-${Math.round(Date.now() % 1600)}ms" d="${cable}" pathLength="100" stroke="${colour}" stroke-width="${r1(Math.max(3, 3.6 * s))}" stroke-dasharray="0.1 9.9"/>`}</g>${way === "still" ? "" : `<g transform="translate(${r1(at.x)} ${r1(at.y)}) rotate(${r1(way === "in" ? slope : slope + 180)}) scale(${Math.max(0.62, s * 0.72).toFixed(2)})"><path d="M-6-7 4 0-6 7" fill="none" stroke="${colour}" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/></g>`}`
    : `<g fill="none"><path d="M${w + 4} ${r1(ground - 2 * s)}H${r1(houseX + 56 * s)}" stroke="${service.colour}" stroke-width="${r1(Math.max(3, 4.5 * s))}" stroke-linecap="round"/><path d="M${r1(poleX - 14 * s)} ${r1(ground - 19 * s)}V${r1(ground - 2 * s)}" stroke="${service.colour}" stroke-width="${r1(Math.max(3, 4.5 * s))}"/><circle cx="${r1(poleX - 14 * s)}" cy="${r1(ground - 34 * s)}" r="${r1(15 * s)}" fill="${NAVY}" stroke="${service.colour}" stroke-width="2"/><g transform="translate(${r1(poleX - 14 * s - 11.4 * s)} ${r1(ground - 34 * s - 11.4 * s)}) scale(${(s * 0.95).toFixed(2)})"><path d="${service.d}" stroke="${service.colour}" stroke-width="2" stroke-linejoin="round"/></g></g>`;
  const solar = st.solar ? `<path d="M10.5 25 18.5 9h29l8 16z" fill="#1f5fae" stroke="#e6f1fa" stroke-width="1.5" stroke-linejoin="round"/><path d="M14.5 17h37M25.7 9l-3.9 16M33 9v16M40.3 9l3.9 16" stroke="#e6f1fa" stroke-width="1.1"/>` : "";
  const battery = st.battery ? `<path d="M58 50h8" stroke="#d5e4ee" stroke-width="2"/><rect x="65" y="36" width="14" height="24" rx="2.5" fill="#fff"/><rect x="68.5" y="33.5" width="7" height="3" rx="1" fill="#fff"/><rect x="67.5" y="40" width="9" height="17" rx="1" fill="#c9d5de"/><rect x="67.5" y="${r1(57 - 17 * charge)}" width="9" height="${r1(17 * charge)}" rx="1" fill="#17a673"/>` : "";
  const giving = batteryUse(st) ? `<rect x="62" y="31" width="20" height="32" rx="4" fill="none" stroke="${EARN}" stroke-width="2.5"/><path class="gives" d="M63 50H50m5-5-5 5 5 5" fill="none" stroke="${EARN}" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>` : "";
  const svg = `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true" class="pic${st.old ? " old" : ""}"><defs><linearGradient id="${id}" x1="0" x2="1"><stop offset="0" stop-color="${sky[0]}"/><stop offset="1" stop-color="${sky[1]}"/></linearGradient><radialGradient id="${id}g"><stop offset="0" stop-color="#ffa568" stop-opacity=".75"/><stop offset="1" stop-color="#ffa568" stop-opacity="0"/></radialGradient></defs><rect width="${w}" height="${h}" fill="url(#${id})"/>${glow}<path d="${stars}" stroke="#fff" stroke-opacity=".75" stroke-width="1.7" stroke-linecap="round"/>${sun}${moon}<path d="${hill(4, 16 * s + h * 0.08, 0.62, 2.6)}" fill="${land[0]}"/><path d="${hill(0, 7 * s + h * 0.03, 0.95, 0.4)}" fill="${land[1]}"/>${grid}<g transform="translate(${r1(houseX)} ${r1(ground + 2 - 60 * s)}) scale(${s.toFixed(3)})"><path d="M59.5 0h3v22h-3z" fill="#d5e4ee"/><path d="M8 26h50v34H8z" fill="#f4ead9"/><path d="M8 26h50v4H8z" fill="#d9cbb3"/><path d="M1 28 13 6h40l12 22z" fill="#a8523d"/><path d="M29 41h9v19h-9z" fill="#2c4a63"/><path d="M14 36h10v11H14zM43 36h10v11H43z" fill="${phase === "day" ? "#8fb9d3" : "#ffd76a"}"/><path d="M19 36v11M48 36v11M14 41.5h10M43 41.5h10" stroke="#f4ead9" stroke-width="1.2"/>${solar}${battery}${giving}</g></svg>`;
  return { svg, way, tagFlow: `left:${r1(at.x)}px;top:${r1(Math.min(from.y, mast.y) - 30)}px;transform:translateX(-50%)`, tagBattery: `left:${r1(houseX + 83 * s)}px;top:${r1(ground - 12 * s - 10)}px` };
}

const flowRow = (st, text, cls) => (text ? `<span class="${cls}">${st.flow.d ? `<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="${st.flow.colour}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="${st.flow.d}"/></svg>` : ""}${esc(text)}</span>` : "");
const pillOf = (st) => (st.pill ? `<b class="pill" style="background:${st.pill.colour}">${esc(st.pill.text)}</b>` : "");

/* The three figures under the headline: today, the bill to come and the last one. */
function statsOf(st, narrow = false) {
  const { voice } = st, say = (key, values) => voice.say(key, values);
  const stats = [];
  if (st.electricity && st.spent !== null) stats.push({ label: st.at !== null ? say(st.spent < 0 ? "made_by" : "spent_by", { time: voice.clock(st.shown) }) : say(st.spent < 0 ? "made_today" : "spent_today"), value: voice.money(Math.abs(st.spent)) });
  if (st.heading !== null) stats.push({ label: say(narrow ? "heading_short" : "heading"), value: voice.money(st.heading, 0) });
  if (st.last !== null) stats.push({ label: say("last_bill"), value: voice.money(st.last, 0) });
  return st.known ? stats : [];
}

const TILE_CSS = `
:host{display:block}
.tile{position:relative;display:block;width:100%;padding:0;border:0;border-radius:var(--ha-card-border-radius,12px);overflow:hidden;background:${NAVY};color:#fff;text-align:left;font:inherit;cursor:pointer}
.tile:focus-visible{outline:3px solid #2f8fd6;outline-offset:2px}
.pic{position:absolute;left:0;top:0;display:block}.pic.old,.foot.old{filter:grayscale(1) brightness(.92)}
.words{position:absolute;left:18px;top:13px;right:8px;display:flex;flex-direction:column;gap:3px;align-items:flex-start}
.small .words{left:14px;top:10px;gap:1px}
.lead{font-size:16px;line-height:20px;font-weight:600}.small .lead{font-size:14px;line-height:18px}
.big{font-weight:700;font-size:40px;line-height:1.05;letter-spacing:-.01em;white-space:nowrap;font-stretch:condensed}.tall .big{font-size:46px}.small .big{font-size:34px}
.unit{font-size:17px;font-weight:600;letter-spacing:0;margin-left:6px;font-stretch:normal}.small .unit{font-size:14px}
.flowrow{display:flex;align-items:center;gap:5px;font-size:16px;line-height:22px;font-weight:600;white-space:nowrap}.small .flowrow{font-size:14px}
.until{font-size:15px;line-height:20px;color:#c9dbe6;white-space:nowrap}
.pill{display:inline-block;margin-right:8px;padding:0 8px;border-radius:10px;font-weight:700;color:${NAVY}}
.foot{position:absolute;left:0;right:0;bottom:0;display:grid;align-items:center;padding:0 18px;background:${NAVY};border-top:1px solid rgba(255,255,255,.14)}.small .foot{padding:0 14px}
.foot span span{display:block;white-space:nowrap}.foot .l{font-size:13.5px;line-height:16px;color:#b9cbd9;font-weight:500}.foot .v{font-size:20px;line-height:24px;font-weight:700;font-variant-numeric:tabular-nums}
.small .foot .l{font-size:12.5px}.small .foot .v{font-size:17px}
.plain{display:grid;place-items:center;padding:0 16px;text-align:center;font-size:15px;cursor:default}
.flow{animation:flow 1.6s linear infinite}.flow.out{animation-direction:reverse}
@keyframes flow{to{stroke-dashoffset:-10}}
.gives{animation:gives 1.2s ease-in-out infinite alternate}@keyframes gives{to{transform:translateX(-4px)}}
@media (prefers-reduced-motion:reduce){.flow,.gives{animation:none}}`;

class TariffTile extends HTMLElement {
  static getStubConfig() { return { tariff: "electricity" }; }

  static getConfigForm() {
    const pick = (options) => ({ select: { mode: "dropdown", custom_value: true, options } });
    return {
      schema: [
        { name: "tariff", selector: pick(["electricity", "gas", "water", "heating"]) },
        { name: "size", selector: pick(["auto", "large", "wide", "half", "small"]) },
        { name: "tap", selector: pick(["popup", "dashboard"]) },
        { name: "dashboard", selector: { text: {} } },
      ],
      computeLabel: (field) => ({ tariff: "Tariff", size: "Size", tap: "A tap opens", dashboard: "Dashboard address (optional)" })[field.name],
    };
  }

  setConfig(config) {
    if (config.tap && !["popup", "dashboard"].includes(config.tap)) throw new Error("tap is popup or dashboard");
    if (config.size && config.size !== "auto" && !SIZES[config.size]) throw new Error("size is auto, large, wide, half or small");
    this.config = { tariff: "electricity", size: "auto", tap: "popup", ...config };
    this.draw();
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    store.refresh(hass);
    const tile = this.tile();
    const ids = tile ? heard(tile) : [];
    if (tile) store.picture?.record.refresh(hass, tile, tile.drawn ?? []);
    if (!before || ids.some((id) => before.states[id] !== hass.states[id])) this.draw();
    if (this.sheet) this.sheet.hass = hass;
  }

  connectedCallback() {
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this.unwatch = store.watch(() => this.draw());
    this.sizes = new ResizeObserver(() => { if (this.clientWidth !== this.width) this.draw(); });
    this.sizes.observe(this);
    this.draw();
  }

  disconnectedCallback() {
    this.unwatch?.();
    this.sizes?.disconnect();
  }

  tile() {
    const wanted = this.config?.tariff;
    return store.tiles?.find((tile) => tile.key === wanted) ?? store.tiles?.find((tile) => tile.service === wanted) ?? null;
  }

  height() {
    const size = this.config.size;
    return SIZES[size] ?? ((this.clientWidth || 484) >= 340 ? SIZES.large : SIZES.half);
  }

  getCardSize() { return Math.round(this.height() / 50); }

  getGridOptions() {
    const size = this.config.size === "auto" ? "large" : this.config.size;
    return { columns: size === "large" || size === "wide" ? 12 : 6, rows: { large: 4, wide: 2, half: 3, small: 2 }[size], min_columns: 3, min_rows: 2 };
  }

  draw() {
    if (!this.shadowRoot || !this.config) return;
    this.width = this.clientWidth;
    const w = this.width || 484, h = this.height(), tile = this.tile();
    if (!this._hass || !tile) {
      const voice = new Voice(this._hass, null);
      const text = store.tiles === null ? "loading" : store.tiles.length ? "missing" : "none";
      this.shadowRoot.innerHTML = `<style>${TILE_CSS}</style><div class="tile plain" style="height:${h}px">${esc(voice.say(text))}</div>`;
      return;
    }
    const st = told(tile, this._hass);
    const wide = w >= 340, tall = h >= 180, narrow = w < 200;
    const stats = tall ? statsOf(st, narrow).slice(st.electricity ? 0 : 0, wide ? 3 : 2) : [];
    const foot = stats.length ? (wide ? 58 : 52) : 0;
    const s = wide ? (w >= 440 ? (tall ? 1.2 : 0.95) : 0.85) : narrow ? 0.45 : 0.55;
    const pic = scene(st, { w, h: h - foot, s });
    const flow = narrow ? "" : flowLines(st, { long: wide, two: wide && tall });
    const until = wide && tall && (st.until || st.pill) ? `<span class="until">${pillOf(st)}${esc(st.until)}</span>` : "";
    const cell = batteryUse(st);
    const aria = [`${st.lead} ${st.big} ${st.unit}`, st.flow.long, cell && st.voice.say("battery_gives", { kw: watts(st.voice, cell.kw) }), ...stats.map((x) => `${x.label} ${x.value}`), st.voice.say("open")].filter(Boolean).join(". ");
    this.shadowRoot.innerHTML = `<style>${TILE_CSS}</style><button type="button" class="tile${wide ? "" : " small"}${tall ? " tall" : ""}" style="height:${h}px" aria-label="${esc(aria)}">${pic.svg}<span class="words"><span class="lead">${esc(st.lead)}</span><span class="big">${esc(st.big)}<span class="unit">${esc(st.unit)}</span></span>${flow}${until}</span>${foot ? `<span class="foot${st.old ? " old" : ""}" style="height:${foot}px;grid-template-columns:repeat(${stats.length},1fr)">${stats.map((x) => `<span><span class="l">${esc(x.label)}</span><span class="v">${esc(x.value)}</span></span>`).join("")}</span>` : ""}</button>`;
    this.shadowRoot.querySelector("button").addEventListener("click", () => this.tapped(tile));
  }

  /* A tap opens the breakdown, or goes to the dashboard when the tile is set to and one exists. */
  tapped(tile) {
    const board = dashboardOf(this.config, tile);
    if (this.config.tap === "dashboard" && board) return go(board);
    this.sheet?.remove();
    this.sheet = document.createElement(SHEET);
    this.sheet.setup(this.config, tile.key, this._hass, () => { this.sheet = null; this.shadowRoot.querySelector("button")?.focus(); });
    document.body.append(this.sheet);
    store.refresh(this._hass, true);
    return null;
  }
}

/* The address of a tariff's tab on the dashboard: the one typed on the card, or the bundled one. */
function dashboardOf(config, tile) {
  if (config.dashboard) return config.dashboard;
  return store.dashboard ? `${store.dashboard}/${tile.path}` : null;
}

function go(path) {
  history.pushState(null, "", path);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false }, bubbles: true, composed: true }));
}

/* A chart, 400 units wide. Where its marks carry a `data-tip`, `Readout` shows the one pointed at. */
const chart = (box, alt, body) => {
  const svg = `<svg viewBox="${box}" width="100%" role="img" aria-label="${esc(alt)}" class="chart">${body}</svg>`;
  return body.includes("data-tip=") ? `<div class="read" tabindex="0" role="group" aria-label="${esc(alt)}">${svg}</div>` : svg;
};

/* Up to three lines across a chart with their amounts. `y` places an amount, `word` writes it. */
function scale(top, y, word) {
  const ten = 10 ** Math.floor(Math.log10(top / 2)), step = [5, 2, 1].map((n) => n * ten).find((n) => n <= top / 2) ?? ten;
  return [1, 2, 3].map((n) => n * step).filter((v) => v <= top).map((v) => `<path d="M40 ${r1(y(v))}H392" class="line"/><text x="34" y="${r1(y(v) + 4)}" text-anchor="end" class="soft">${esc(word(v, step))}</text>`).join("");
}

const moneyScale = (voice) => (v, step) => voice.money(v, step >= 1 ? 0 : 2);

const READ_CSS = `
/* A chart grows with its card, text and all, so it stops before its amounts are larger than a heading. */
.chart,.read{box-sizing:border-box;width:100%;max-width:560px;margin-inline:auto}
.read{position:relative;cursor:pointer;touch-action:pan-y}.read:focus-visible{outline:3px solid #2f8fd6;outline-offset:4px;border-radius:4px}
.tip{position:absolute;z-index:2;max-width:100%;width:max-content;padding:5px 10px;border-radius:8px;background:var(--primary-text-color,#16202b);color:var(--card-background-color,#fff);font-size:15px;line-height:20px;font-weight:600;pointer-events:none;box-sizing:border-box;white-space:pre-line}
path.hit{stroke:var(--primary-text-color,#16202b);stroke-width:2;paint-order:stroke}i.hit{outline:2px solid var(--primary-text-color,#16202b)}`;

/* Shows what a mark of a chart stands for: under the mouse, at a tap, or with the arrow keys. It
   remembers the mark, as a page is drawn again each time Home Assistant has something new. */
class Readout {
  constructor(root) {
    Object.assign(this, { root, at: null });
    const point = (event) => this.point(event);
    root.addEventListener("pointerdown", point);
    root.addEventListener("pointermove", point);
    root.addEventListener("pointerout", (event) => { if (event.pointerType === "mouse" && !event.relatedTarget?.closest?.(".read")) this.clear(); });
    root.addEventListener("keydown", (event) => this.key(event));
    root.addEventListener("focusin", (event) => { if (event.target.dataset?.tip && event.target.matches(":focus-visible")) this.show(event.target.closest(".read"), event.target); });
    root.addEventListener("focusout", (event) => { const left = event.target.closest(".read"); if (left && !left.contains(event.relatedTarget) && this.id(left) === this.at?.region) this.clear(); });
  }

  regions() { return [...this.root.querySelectorAll(".read")]; }

  /* The place on the page, or a name where cards above a chart can come and go. */
  id(region) { return region.dataset.read ?? String(this.regions().indexOf(region)); }

  idOf(region, mark) { return mark.dataset.v ?? String(this.marks(region).indexOf(mark)); }

  marks(region) { return [...region.querySelectorAll("[data-tip]")]; }

  point(event) {
    const region = event.target.closest?.(".read");
    if (!region) { if (event.type === "pointerdown") this.clear(); return; }
    const mark = nearest(this.marks(region).map((one) => [one, one.getBoundingClientRect()]), event.clientX, event.clientY);
    if (mark) this.show(region, mark); else this.clear();
  }

  key(event) {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key], region = event.target;
    if (!by || !region.classList?.contains("read")) return;
    const marks = this.marks(region), i = this.at?.region === this.id(region) ? Number(this.at.mark) + by : by > 0 ? 0 : marks.length - 1;
    event.preventDefault();
    this.show(region, marks[Math.min(Math.max(i, 0), marks.length - 1)]);
  }

  show(region, mark) {
    const at = { region: this.id(region), mark: this.idOf(region, mark) };
    if (mark.classList.contains("hit") && this.at?.region === at.region) return;
    this.clear();
    this.at = at;
    mark.classList.add("hit");
    const tip = document.createElement("div"), box = region.getBoundingClientRect(), on = mark.getBoundingClientRect();
    tip.className = "tip";
    tip.setAttribute("role", "status");
    tip.textContent = mark.dataset.tip;
    region.append(tip);
    const left = on.left + on.width / 2 - box.left - tip.offsetWidth / 2;
    tip.style.left = `${Math.max(0, Math.min(left, box.width - tip.offsetWidth))}px`;
    tip.style.top = `${on.top - box.top - tip.offsetHeight - 22}px`; // clear of the amount written over a bar;
  }

  clear() {
    this.at = null;
    for (const hit of this.root.querySelectorAll(".hit")) hit.classList.remove("hit");
    this.root.querySelector(".tip")?.remove();
  }

  /* Called before the page is drawn again. The answer puts the mark and the focus back. */
  keep() {
    const at = this.at, held = this.regions().indexOf(this.root.activeElement);
    return () => {
      if (held >= 0) this.regions()[held]?.focus({ preventScroll: true });
      const region = at && this.regions().find((one) => this.id(one) === at.region), mark = region && this.marks(region).find((one) => this.idOf(region, one) === at.mark);
      if (mark) this.show(region, mark);
    };
  }
}

/* The mark over or under the pointer, so that a short bar is as easy to hit as a tall one. */
function nearest(boxes, px, py) {
  const off = (from, to, p) => Math.max(from - p, p - to, 0);
  let best = null;
  for (const [mark, box] of boxes) {
    const dx = off(box.left, box.right, px), dy = off(box.top, box.bottom, py);
    if (dx <= Math.max(box.width, 6) && (!best || dx < best.dx || (dx === best.dx && dy < best.dy))) best = { mark, dx, dy };
  }
  return best?.mark ?? null;
}

/* With `bare` the caller draws the title. */
function priceChart(st, bare = false) {
  const { voice, slots, shown } = st, say = (key, values) => voice.say(key, values);
  if (!slots.length) return "";
  const first = slots[0].s, two = slots.at(-1).e - first > 30 * HOUR, span = (two ? 48 : 24) * HOUR;
  const seen = slots.filter((q) => q.s < first + span);
  const top = Math.max(0.01, ...seen.map((q) => q.p)) * 1.12, low = Math.min(0, ...seen.map((q) => q.p)), range = top - low;
  const zero = 24 + (top / range) * 108, x = (ms) => 40 + ((ms - first) / span) * 352, y = (p) => zero - (p / range) * 108;
  const thin = seen.length > 16;
  const bars = seen.map((q) => {
    const a = x(q.s) + (thin ? 0.3 : 1), b = x(Math.min(q.e, first + span)) - (thin ? 0.3 : 1), up = y(q.p), r = thin || Math.abs(up - zero) < 4 || b - a < 8 ? 0 : 3;
    const d = r ? `M${r1(a)} ${r1(zero)}V${r1(up + r)}q0-${r} ${r}-${r}H${r1(b - r)}q${r} 0 ${r} ${r}V${r1(zero)}Z` : `M${r1(a)} ${r1(zero)}V${r1(q.p < 0 ? Math.max(up, zero + 1) : Math.min(up, zero - 1))}H${r1(b)}V${r1(zero)}Z`;
    const label = st.tile.dynamic ? say(q.p < 0 ? "below_zero" : `level_${q.level}`) : q.band;
    return `<path d="${d}" fill="${q.p < 0 ? EARN : LEVELS[q.level] || LEVELS.mid}" opacity="${q.e <= shown ? 0.35 : 1}" data-tip="${esc(`${label}, ${voice.clock(q.s)} – ${voice.clock(q.e)}, ${voice.price(q.p)}`)}"/>`;
  }).join("");
  const ahead = seen.filter((q) => q.s > shown + span / 12);
  const labels = [];
  const put = (q) => labels.push(`<text x="${r1(Math.min(Math.max((x(q.s) + x(q.e)) / 2, 62), 370))}" y="${r1(q.p < 0 ? y(q.p) + 13 : y(q.p) - 6)}" text-anchor="middle" class="ink b">${esc(voice.price(q.p))}</text>`);
  if (ahead.length) {
    const lo = ahead.reduce((a, b) => (b.p < a.p ? b : a)), hi = ahead.reduce((a, b) => (b.p > a.p ? b : a));
    put(lo);
    if (Math.abs(x(hi.s) - x(lo.s)) > 50 && hi.p > lo.p) put(hi);
  }
  const step = top / 2 > 0.2 ? 0.2 : top / 2 > 0.1 ? 0.1 : top / 2 > 0.05 ? 0.05 : top / 2.5;
  const grid = [step, step * 2].filter((p) => p < top).map((p) => `<path d="M40 ${r1(y(p))}H392" class="line"/><text x="34" y="${r1(y(p) + 4)}" text-anchor="end" class="soft">${esc(voice.money(p))}</text>`).join("");
  const ticks = Array.from({ length: span / (6 * HOUR) + 1 }, (_, i) => `<text x="${r1(x(first + i * 6 * HOUR))}" y="${r1(Math.max(zero, y(low)) + (low < 0 ? 34 : 20))}" text-anchor="middle" class="soft">${String((i * 6) % 24).padStart(2, "0")}</text>`).join("");
  const now = slotAt(slots, shown), nowX = x(shown);
  const marker = now && shown < first + span ? `<path d="M${r1(nowX)} ${r1(zero + 4)}V${r1(Math.min(y(now.p), 20))}" class="now"/><circle cx="${r1(nowX)}" cy="${r1(y(now.p))}" r="4.5" class="dot"/><text x="${r1(Math.min(Math.max(nowX, 76), 356))}" y="12" text-anchor="middle" class="ink b">${esc(`${voice.clock(shown)}, ${voice.price(now.p)}`)}</text>` : "";
  const divider = two ? `<path d="M${r1(x(first + 24 * HOUR))} 22V${r1(zero + 4)}" class="line dash"/><text x="${r1(x(first + 24 * HOUR) + 6)}" y="30" class="soft">${esc(say("tomorrow"))}</text>` : "";
  const height = r1(Math.max(zero, y(low)) + (low < 0 ? 42 : 28));
  const alt = now ? `${say(two ? "prices_two" : "prices_one", { unit: st.per })}. ${voice.clock(shown)}, ${voice.price(now.p)}` : say("prices_one", { unit: st.per });
  return `${bare ? "" : `<h3>${esc(say(two ? "prices_two" : "prices_one", { unit: st.per }))}</h3>`}${chart(`0 0 400 ${height}`, alt, `${grid}<path d="M40 ${r1(zero)}H392" class="axis"/>${divider}${bars}${labels.join("")}${marker}${ticks}`)}${!two && st.tile.dynamic ? `<p class="note">${esc(say("tomorrow_later"))}</p>` : ""}`;
}

function sourcesBar(st) {
  const { voice, tile } = st, say = (key, values) => voice.say(key, values);
  if (st.waiting || (st.at !== null && !st.power)) return ""; // an hour with no record of its power
  const p = (st.at === null ? tile.powers : { house: st.power.home ?? undefined }) || {};
  const rate = st.rate === null ? "" : `<span class="v">${esc(say("money_hour", { amount: voice.money(Math.abs(st.rate)) }))}</span>`;
  if (p.house === undefined) {
    const row = st.buy > 0 ? [say("buying_grid"), say("kw_at", { kw: voice.kw(st.buy), price: voice.price(st.price ?? 0) })]
      : st.sell > 0 ? [say("selling_grid"), say("kw_at", { kw: voice.kw(st.sell), price: voice.price(st.sold ?? 0) })] : [say("idle"), ""];
    return `<div class="row"><span><b>${esc(row[0])}</b><span class="soft"> ${esc(row[1])}</span></span>${rate}</div>`;
  }
  const cell = batteryUse(st), grid = st.buy, battery = cell?.kw ?? 0, solar = st.power?.solar ?? Math.max(p.house - grid - battery, 0); // the picture's own figure
  const parts = [["from_solar", solar, "#f2b233"], ["from_battery", battery, "#17a673"], ["from_grid", grid, "var(--utt-cost)"]].filter((part) => part[1] >= 0.05);
  return `<div class="row"><h3>${esc(say("home_using", { kw: voice.kw(p.house) }))}</h3>${rate}</div><div class="src">${parts.map(([, v, colour]) => `<i style="flex:${v} 1 0;background:${colour}"></i>`).join("")}</div><div class="srcwords">${parts.map(([key, v, colour]) => `<span><i style="background:${colour}"></i>${esc(key === "from_battery" ? `${say(key, { kw: watts(voice, v) })}${cell.share === null ? "" : ` (${voice.share(cell.share)})`}` : say(key, { kw: watts(voice, v) }))}</span>`).join("")}</div>${st.sell > 0 ? `<p class="note">${esc(say("selling_rest", { kw: voice.kw(st.sell) }))}</p>` : ""}`;
}

function bestTimes(st, count = 3, bare = false) {
  const { voice, tile, now } = st, say = (key, values) => voice.say(key, values);
  if (!tile.best_times?.length) return "";
  const today = voice.local(now).day;
  const when = (ms) => {
    if (ms - now < 20 * 60000) return say("when_now");
    const at = voice.local(ms), time = voice.clock(ms);
    if (at.day !== today) return say(at.hod < 6 ? "when_tonight" : "when_tomorrow", { time });
    return say(at.hod >= 18 ? "when_tonight" : "when_today", { time });
  };
  const rows = tile.best_times.slice(0, count).map((job) => {
    const saves = job.saving !== null && job.saving > 0.005 ? say("job_saves", { amount: voice.money(job.saving) }) : "";
    const sun = job.from_solar_kwh > 0.05 ? say("job_solar", { kwh: voice.amount(job.from_solar_kwh, "kWh") }) : "";
    return `<div class="row job"><span><b>${esc(say(job.job))}</b><span class="soft"> ${esc(voice.amount(job.kwh, "kWh"))}</span></span><span class="v"><b class="good">${esc(when(Date.parse(job.start)))}</b> ${esc(say(job.cost < 0 ? "job_earns" : "job_costs", { amount: voice.money(Math.abs(job.cost)) }) + saves + sun)}</span></div>`;
  }).join("");
  return `${bare ? "" : `<h3>${esc(say("best"))}</h3>`}${rows}<p class="note">${esc(say(tile.best_times.some((job) => job.from_solar_kwh > 0.05) ? "best_note_solar" : "best_note"))}</p>`;
}

function dayChart(st, bare = false) {
  const { voice, hours, shown, now } = st, say = (key, values) => voice.say(key, values);
  const upTo = st.at === null ? 24 : voice.local(shown).hour;
  const seen = hours.map((v, h) => (h < upTo ? v : null));
  if (seen.every((v) => v === null)) return `<p class="note">${esc(say("no_hours"))}</p>`;
  const top = Math.max(0.05, ...seen.map((v) => v ?? 0)), low = Math.min(0, ...seen.map((v) => v ?? 0)), span = top - low;
  const zero = 16 + (top / span) * 100, y = (v) => zero - (v / span) * 100, x = (h) => 40 + (h / 24) * 352;
  const midnight = now - voice.local(now).hod * HOUR;
  const bars = seen.map((v, h) => {
    if (v === null || Math.abs(v) < 0.0005) return "";
    const a = x(h) + 1.5, b = x(h + 1) - 1.5, yv = y(v), up = v > 0;
    const d = up ? `M${r1(a)} ${r1(zero)}V${r1(Math.min(yv + 2, zero))}q0-2 2-2H${r1(b - 2)}q2 0 2 2V${r1(zero)}Z` : `M${r1(a)} ${r1(zero)}V${r1(Math.max(yv - 2, zero))}q0 2 2 2H${r1(b - 2)}q2 0 2-2V${r1(zero)}Z`;
    return `<path d="${d}" fill="var(--utt-${up ? "cost" : "earn"})" data-tip="${esc(say(up ? "hour_cost" : "hour_earned", { from: voice.clock(midnight + h * HOUR), to: voice.clock(midnight + (h + 1) * HOUR), amount: voice.money(Math.abs(v)) }))}"/>`;
  }).join("");
  const most = seen.reduce((a, v, h) => ((v ?? -1e9) > (seen[a] ?? -1e9) ? h : a), 0), best = seen.reduce((a, v, h) => ((v ?? 1e9) < (seen[a] ?? 1e9) ? h : a), 0);
  let labels = `<text x="${r1(x(most + 0.5))}" y="${r1(y(seen[most] ?? 0) - 5)}" text-anchor="middle" class="ink b">${esc(voice.money(seen[most] ?? 0))}</text>`;
  if ((seen[best] ?? 0) < -0.0005) labels += `<text x="${r1(x(best + 0.5))}" y="${r1(y(seen[best]) + 15)}" text-anchor="middle" class="ink b">${esc(voice.money(seen[best]))}</text>`;
  const floor = Math.max(zero, y(low));
  const ticks = [0, 6, 12, 18, 24].map((h) => `<text x="${r1(x(h))}" y="${r1(floor + 34)}" text-anchor="middle" class="soft">${String(h % 24).padStart(2, "0")}</text>`).join("");
  const title = st.at === null ? say("hours_so_far") : say("hours_to", { time: voice.clock(shown) });
  return `${bare ? "" : `<h3>${esc(title)}</h3>`}${chart(`0 0 400 ${r1(floor + 42)}`, title, `${scale(top, y, moneyScale(voice))}<path d="M40 ${r1(zero)}H392" class="axis"/>${bars}${labels}${ticks}`)}`;
}

/* `rows` go between the chart and the total: the lines of the day, where the caller has them. */
function todayTab(st, rows = "", bare = false) {
  const { voice, tile } = st, say = (key, values) => voice.say(key, values);
  const spent = st.spent ?? 0;
  const usual = st.at === null ? usualDay(st.days, st.now, voice) : null;
  let usualLine = "";
  if (usual && usual.usual > 0 && usual.today >= 0) {
    const gap = usual.usual - usual.today, hourStart = st.now - (voice.local(st.now).hod % 1) * HOUR;
    usualLine = `<p class="note">${esc(say(gap >= 0 ? "usual_less" : "usual_more", { weekday: voice.weekday(st.now), usual: voice.money(usual.usual), time: voice.clock(hourStart), gap: voice.money(Math.abs(gap)) }))}</p>`;
  }
  const saved = st.at === null && tile.saved_today > 0.005 ? `<p class="note">${esc(say(st.battery ? "saved_both" : "saved_solar", { amount: voice.money(tile.saved_today) }))}</p>` : "";
  const label = st.at !== null ? say(spent < 0 ? "made_by" : "spent_by", { time: voice.clock(st.shown) }) : say(spent < 0 ? "made_today" : "spent_today");
  return `${dayChart(st, bare)}${rows}<div class="row total"><b>${esc(label)}</b><b class="v">${esc(voice.money(Math.abs(spent)))}</b></div>${usualLine}${saved}`;
}

/* The bill so far against the one it is heading for, with the last bill under it. */
function billBars(st, so) {
  const { voice } = st, say = (key, values) => voice.say(key, values);
  const most = Math.max(so, st.heading ?? 0, st.last ?? 0, 0.01) * 1.04, pc = (v) => r1((Math.max(v, 0) / most) * 100);
  return `<div class="bars"><div class="track"><i class="pale" style="width:${pc(st.heading ?? so)}%"></i><i class="bar" style="width:${pc(so)}%"></i></div><div class="row"><b>${esc(say("so_far", { amount: voice.money(so) }))}</b>${st.heading === null ? "" : `<span class="soft">${esc(say("heading_for", { amount: voice.money(st.heading, 0) }))}</span>`}</div>${st.last === null ? "" : `<div class="track"><i class="pale" style="width:${pc(st.last)}%"></i></div><div class="row"><span class="soft">${esc(say("last_was", { amount: voice.money(st.last) }))}</span></div>`}</div>`;
}

function billNote(st) {
  const { voice } = st, gap = st.heading !== null && st.last !== null ? st.last - st.heading : null;
  return gap === null ? "" : `<p class="note">${esc(voice.say(gap >= 0 ? "bill_less" : "bill_more", { amount: voice.money(st.heading, 0), gap: voice.money(Math.abs(gap), 0) }))}</p>`;
}

/* What solar and the battery have taken off the bill so far, in a sentence. */
function savedNote(st, hass) {
  const { voice, tile } = st, of = (key) => num(hass.states[tile.entities[key]]?.state);
  const solar = of("solar_savings_this_period"), battery = of("battery_savings_this_period"), all = of("savings_this_period");
  if (solar !== null && battery !== null && solar + battery > 0.005) return voice.say("period_split", { solar: voice.money(solar), battery: voice.money(battery) });
  return all !== null && all > 0.005 ? voice.say("period_saved", { amount: voice.money(all) }) : "";
}

const billTitle = (st, a) => (a.days_in_period ? st.voice.say("bill_day", { day: Math.min(Math.max(a.days_priced ?? 1, 1), a.days_in_period), days: a.days_in_period }) : st.voice.say("this_bill"));

function billTab(st, hass) {
  const { voice, tile } = st, say = (key, values) => voice.say(key, values);
  const bill = hass.states[tile.entities.bill_so_far], so = num(bill?.state), a = bill?.attributes || {};
  if (so === null) return `<p class="note">${esc(say("no_bill"))}</p>`;
  const rows = (a.rows || []).map((row) => `<div class="row${row.total ? " total" : ""}"><span>${row.total ? `<b>${esc(say("total"))}</b>` : esc(voice.line(row.line))}</span><span class="v">${row.total ? "<b>" : ""}${esc(voice.money(row.paid))}${row.total ? "</b>" : ""}</span></div>`).join("");
  const saved = savedNote(st, hass);
  return `<h3>${esc(billTitle(st, a))}</h3>${billBars(st, so)}${rows}${billNote(st)}${saved ? `<p class="note">${esc(saved)}</p>` : ""}`;
}

function lastTab(st, hass) {
  const { voice, tile } = st, say = (key, values) => voice.say(key, values);
  const last = hass.states[tile.entities.last_bill], a = last?.attributes || {};
  if (st.last === null) return `<p class="note">${esc(say("no_last"))}</p>`;
  const all = [...(a.bills || []).filter((bill) => bill.period_end !== a.period_end).slice(-5).map((bill) => ({ name: voice.day(bill.period_end), v: bill.total })), { name: voice.day(a.period_end), v: st.last, last: true }];
  if (st.heading !== null) all.push({ name: "", v: st.heading, coming: true });
  const top = Math.max(...all.map((b) => b.v), 0.01) * 1.15, y = (v) => 150 - (Math.max(v, 0) / top) * 122, step = 352 / all.length;
  const bars = all.map((b, i) => {
    const x0 = 40 + i * step + 7, x1 = 40 + (i + 1) * step - 7;
    return `<path d="M${r1(x0)} 150V${r1(Math.min(y(b.v) + 3, 150))}q0-3 3-3H${r1(x1 - 3)}q3 0 3 3V150Z" class="${b.coming ? "coming" : b.last ? "barfill" : "palefill"}" data-tip="${esc(b.coming ? say("coming", { amount: voice.money(b.v) }) : say("bill_to", { day: b.name, amount: voice.money(b.v) }))}"/><text x="${r1((x0 + x1) / 2)}" y="${r1(y(b.v) - 6)}" text-anchor="middle" class="ink${b.last ? " b" : ""}">${esc(voice.money(b.v, 0))}</text><text x="${r1((x0 + x1) / 2)}" y="168" text-anchor="middle" class="soft">${esc(b.name)}</text>`;
  }).join("");
  const lines = (a.lines || []).filter((line) => !line.included).map((line) => `<div class="row"><span>${esc(voice.line(line.line))}</span><span class="v">${esc(voice.money(line.paid))}</span></div>`).join("");
  const days = a.days_in_period || 0;
  const perDay = days ? `<div class="row"><span>${esc(say("a_day"))}<span class="soft"> ${esc(say("days", { n: days }))}</span></span><span class="v">${esc(voice.money(st.last / days))}</span></div>` : "";
  const bought = a.import_kwh ? `<div class="row"><span>${esc(say("bought"))}</span><span class="v">${esc(voice.amount(a.import_kwh, st.electricity ? "kWh" : st.per))}</span></div>` : "";
  const title = a.period_start ? say("last_title", { from: voice.day(a.period_start), to: voice.day(a.period_end) }) : say("last_bill");
  return `<h3>${esc(title)}</h3>${chart("0 0 400 174", title, `<path d="M40 150H392" class="axis"/>${bars}`)}${lines}<div class="row total"><b>${esc(say("total"))}</b><b class="v">${esc(voice.money(st.last))}</b></div>${perDay}${bought}`;
}

/* The plan worth moving to, over the range the household compares plans over. */
function cheaperText({ voice, tile }) {
  const { plan, saving, bills, year_ahead: ahead } = tile.cheaper;
  return voice.say(ahead ? "cheaper_year" : bills > 1 ? "cheaper_bills" : "cheaper", { plan, amount: voice.money(saving), n: bills });
}

function spark(hours) {
  const top = Math.max(0.05, ...hours.map((v) => Math.abs(v ?? 0)));
  const d = hours.map((v, h) => (v === null ? "" : `M${h * 4 + 0.5} 28v${-r1(Math.max(1.5, (Math.abs(v) / top) * 26))}h3v${r1(Math.max(1.5, (Math.abs(v) / top) * 26))}z`)).join("");
  return `<svg width="96" height="28" viewBox="0 0 96 28" aria-hidden="true"><path d="${d}" class="barfill"/></svg>`;
}

// A phone, upright or on its side: one column that scrolls under a title bar that stays.
const PHONE = "(max-width:760px),(max-height:560px)";
const SHEET_CSS = `
:host{position:fixed;inset:0;z-index:1000;display:grid;grid-template:minmax(0,1fr)/minmax(0,1fr);place-items:center;box-sizing:border-box;padding:var(--safe-area-inset-top,env(safe-area-inset-top,0px)) var(--safe-area-inset-right,env(safe-area-inset-right,0px)) var(--safe-area-inset-bottom,env(safe-area-inset-bottom,0px)) var(--safe-area-inset-left,env(safe-area-inset-left,0px));background:rgba(8,12,18,.6);color:var(--primary-text-color,#16202b);font-family:var(--ha-font-family-body,var(--paper-font-body1_-_font-family,Roboto,sans-serif));--utt-cost:#d9583a;--utt-earn:#12806b;--utt-bar:#2f78ad;--utt-pale:#bcd6e8;--utt-good:#0b7a55;--utt-soft:var(--secondary-text-color,#55616e);--utt-line:var(--divider-color,#dfe4e9);--utt-track:var(--secondary-background-color,#edf1f4)}
:host(.dark){--utt-cost:#ff8a6b;--utt-earn:#4fdcc0;--utt-bar:#5b9fd4;--utt-pale:#34506a;--utt-good:#4fdcc0}
.sheet{display:flex;flex-direction:column;width:min(1000px,100% - 40px);height:min(740px,100% - 40px);border-radius:16px;overflow:hidden;background:var(--card-background-color,#fff);animation:rise .18s ease-out}
@keyframes rise{from{transform:scale(.94)}}
.head{display:flex;align-items:center;gap:4px;height:56px;flex:none;padding:0 8px;border-bottom:1px solid var(--utt-line)}
.head h2{flex:1;margin:0 6px;font-size:20px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
button{font:inherit;color:inherit;cursor:pointer}
.hb{display:flex;align-items:center;gap:6px;min-width:44px;height:44px;padding:0 10px;border:0;border-radius:22px;background:transparent;font-size:15px;font-weight:600;white-space:nowrap}
.hb:hover,.lrow:hover,.needs:hover{background:rgba(127,140,155,.14)}
button:focus-visible,input:focus-visible{outline:3px solid #2f8fd6;outline-offset:2px}
.main{display:flex;flex:1;min-height:0;overflow-anchor:none}
.left{display:flex;flex-direction:column;flex:none;width:360px}
.picbox{position:relative;flex:1;min-height:0;overflow:hidden;color:#fff;background:${NAVY}}
.pic{position:absolute;left:0;top:0;display:block}.pic.old{filter:grayscale(1) brightness(.92)}
.words{position:absolute;left:20px;top:18px;right:8px;display:flex;flex-direction:column;gap:4px;align-items:flex-start}
.lead{font-size:17px;line-height:22px;font-weight:600}
.big{font-weight:700;font-size:60px;line-height:1.05;white-space:nowrap;font-stretch:condensed}
.unit{font-size:18px;font-weight:600;margin-left:7px;font-stretch:normal}
.flowrow{display:flex;align-items:center;gap:5px;font-size:16px;line-height:22px;font-weight:600;white-space:nowrap}
.until{font-size:15px;line-height:20px;color:#c9dbe6}
.pill{display:inline-block;margin-right:8px;padding:0 8px;border-radius:10px;font-weight:700;color:${NAVY}}
.stats{display:flex;flex-direction:column;gap:8px;margin-top:14px}.stats .l{display:block;font-size:14px;line-height:17px;color:#b9cbd9}.stats .v{display:block;text-align:left;font-size:22px;line-height:26px;font-weight:700;font-variant-numeric:tabular-nums}
.pstats{display:none}
.picbox.phone{display:flex;flex-direction:column}.picbox.phone .hero{flex:1;height:100%;min-height:0}.picbox.phone .hero .flowrow{white-space:normal}.picbox.phone .stats{display:none}
.left.live{width:420px}.left.live .pstats{display:grid}
.pstats{grid-template-columns:repeat(3,1fr);padding:8px 16px;background:${NAVY};color:#fff;border-top:1px solid rgba(255,255,255,.14)}.pstats:empty{display:none!important}.pstats .l{display:block;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-size:13px;line-height:16px;color:#b9cbd9}.pstats .v{display:block;text-align:left;font-size:18px;line-height:23px;font-weight:700}
.content,.fixed{display:flex;flex-direction:column;gap:12px}.fixed:empty{display:none}.sources{display:flex;flex-direction:column;gap:12px}.sources.full{min-height:104px}
.tag{position:absolute;padding:1px 8px;border-radius:10px;background:rgba(10,28,48,.78);font-size:14px;line-height:20px;font-weight:600;white-space:nowrap}
.replay{display:flex;align-items:center;gap:10px;height:52px;flex:none;padding:0 14px 0 6px;background:${NAVY};color:#fff;font-size:15px}
.replay button{width:44px;height:44px;border:0;border-radius:22px;background:transparent;color:#fff;display:grid;place-items:center}
.replay input{appearance:none;-webkit-appearance:none;flex:1;min-width:0;height:44px;margin:0;cursor:pointer;background:linear-gradient(rgba(255,255,255,.32),rgba(255,255,255,.32)) center/100% 6px no-repeat}
.replay input::-webkit-slider-thumb{-webkit-appearance:none;width:20px;height:20px;border-radius:10px;background:#fff;border:0}
.replay input::-moz-range-thumb{width:20px;height:20px;border-radius:10px;background:#fff;border:0}
.body{flex:1;min-width:0;padding:16px 20px 20px;display:flex;flex-direction:column;gap:12px;overflow:auto;font-size:16px;line-height:22px}
.body h3{margin:6px 0 0;font-size:16px;line-height:22px;font-weight:700}
.tabs{display:flex;gap:6px;flex:none}
.tabs button{flex:1;min-height:44px;padding:0 4px;border:1px solid var(--utt-line);border-radius:10px;background:transparent;font-size:16px;font-weight:600;white-space:nowrap}
.tabs button[aria-pressed=true]{border-color:transparent;background:var(--primary-text-color,#16202b);color:var(--card-background-color,#fff);font-weight:700}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:12px;min-height:28px}.row h3{margin:0}
.row.total{padding-top:8px;border-top:1px solid var(--utt-line)}
.v{font-variant-numeric:tabular-nums;white-space:nowrap;text-align:right}.soft{color:var(--utt-soft)}.good{color:var(--utt-good)}
.note,.info{margin:0;color:var(--utt-soft);font-size:15px;line-height:21px}
.info{padding:10px 12px;border-radius:10px;background:var(--utt-track)}
.needs{display:flex;align-items:center;gap:10px;width:100%;min-height:48px;flex:none;padding:6px 12px;border:1px solid #e0a526;border-radius:10px;background:transparent;font-size:16px;line-height:21px;text-align:left}
.src{display:flex;gap:4px}.src i{display:block;height:12px;min-width:6px;border-radius:6px}
.srcwords{display:flex;flex-wrap:wrap;gap:2px 16px;font-size:14px;line-height:20px;color:var(--utt-soft)}.srcwords i{display:inline-block;width:10px;height:10px;margin-right:6px;border-radius:5px}
.chart{display:block;overflow:visible;font-size:11px;font-variant-numeric:tabular-nums}
.chart .ink{fill:var(--primary-text-color,#16202b)}.chart .b{font-weight:700;paint-order:stroke;stroke:var(--card-background-color,#fff);stroke-width:3px;stroke-linejoin:round}.chart .soft{fill:var(--utt-soft)}
.chart .line{stroke:var(--utt-line);stroke-width:1;fill:none}.chart .dash{stroke-dasharray:3 4}.chart .axis{stroke:var(--utt-soft);stroke-width:1;fill:none}
.chart .now{stroke:var(--primary-text-color,#16202b);stroke-width:1.5}.chart .dot{fill:var(--card-background-color,#fff);stroke:var(--primary-text-color,#16202b);stroke-width:2.5}
.barfill{fill:var(--utt-bar)}.palefill{fill:var(--utt-pale)}.coming{fill:none;stroke:var(--utt-bar);stroke-width:1.5;stroke-dasharray:4 4}
.bars{display:flex;flex-direction:column;gap:4px}.track{position:relative;height:14px;border-radius:7px;background:var(--utt-track);overflow:hidden}.track i{position:absolute;left:0;top:0;bottom:0;border-radius:7px}.track .bar{background:var(--utt-bar)}.track .pale{background:var(--utt-pale)}
.list{padding:16px 20px;display:flex;flex-direction:column;gap:10px;max-width:640px;width:100%;box-sizing:border-box;margin:0 auto;overflow:auto}
.lrow{display:grid;grid-template-columns:40px 1fr 96px auto;gap:14px;align-items:center;width:100%;min-height:72px;padding:8px 14px;border:1px solid var(--utt-line);border-radius:12px;background:transparent;text-align:left}
.lrow.on{background:var(--utt-track)}.lrow .ic{width:40px;height:40px;border-radius:20px;background:var(--utt-track);display:grid;place-items:center}
.lrow b{display:block;font-size:18px;line-height:23px}.lrow .sub{display:block;font-size:15px;line-height:20px;color:var(--utt-soft)}.lrow .val{font-size:16px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
.flow{animation:flow 1.6s linear infinite}.flow.out{animation-direction:reverse}
@keyframes flow{to{stroke-dashoffset:-10}}
@media ${PHONE}{:host{background:var(--card-background-color,#fff)}.sheet{width:100%;height:100%;border-radius:0;animation:none}.main{flex-direction:column;overflow:auto}.left,.left.live{width:100%}.picbox{flex:none;height:236px}.picbox.phone{height:392px}.big{font-size:48px}.stats{display:none}.chart{font-size:14px}.pstats{display:grid}.body{overflow:visible;flex:none;padding:14px 16px 24px}.hb .t{display:none}.lrow{grid-template-columns:40px 1fr auto}.lrow svg[width="96"]{display:none}}
@media (max-height:560px) and (min-width:600px){.picbox.phone{height:250px}.picbox.phone .home{position:absolute;right:0;bottom:0;width:56%;height:100%}}
@media (prefers-reduced-motion:reduce){.sheet,.flow,.gives{animation:none}}
.gives{animation:gives 1.2s ease-in-out infinite alternate}@keyframes gives{to{transform:translateX(-4px)}}${READ_CSS}`;

const ICONS = {
  close: '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="m4 4 12 12M16 4 4 16"/></svg>',
  list: '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M7 5h10M7 10h10M7 15h10M3 5h.01M3 10h.01M3 15h.01"/></svg>',
  board: '<svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 3h6v8H3zM11 3h6v4h-6zM11 9h6v8h-6zM3 13h6v4H3z"/></svg>',
  info: '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="9"/><path d="M11 10v6M11 6.5v.01"/></svg>',
  warn: '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="#e0a526" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 3 20 19H2zM11 9v5M11 16.5v.01"/></svg>',
};

/* The start of each whole hour of today that has passed: the stops of the replay. */
function stopsOf(hass) {
  const voice = new Voice(hass, null), now = Date.now(), at = voice.local(now);
  const start = now - (at.hod % 1) * HOUR;
  return Array.from({ length: at.hour }, (_, i) => start - (at.hour - 1 - i) * HOUR);
}

/* The breakdown a tap opens: the picture and its replay on one side, the tabs on the other. */
class TariffSheet extends HTMLElement {
  setup(config, key, hass, closed) {
    Object.assign(this, { config, key, _hass: hass, closed, tab: null, list: false, info: false, at: null, playing: null });
  }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    const tile = this.tile();
    if (!tile) return;
    store.picture?.record.refresh(hass, tile, tile.drawn ?? []);
    if (this.at === null && heard(tile).some((id) => before.states[id] !== hass.states[id])) this.draw();
  }

  connectedCallback() {
    this.attachShadow({ mode: "open" });
    this.unwatch = store.watch(() => this.draw());
    this.keys = (event) => { if (event.key === "Escape") this.close(); };
    this.resized = () => this.draw();
    window.addEventListener("keydown", this.keys);
    window.addEventListener("resize", this.resized);
    this.addEventListener("click", (event) => { if (event.composedPath()[0] === this) this.close(); });
    this.shadowRoot.addEventListener("click", (event) => this.clicked(event));
    this.shadowRoot.addEventListener("input", (event) => this.dragged(event));
    this.read = new Readout(this.shadowRoot);
    const tile = this.tile();
    if (tile) store.picture?.record.refresh(this._hass, tile, tile.drawn ?? []);
    this.draw();
    this.shadowRoot.querySelector("[data-do=close]")?.focus();
  }

  disconnectedCallback() {
    this.unwatch?.();
    clearInterval(this.playing);
    window.removeEventListener("keydown", this.keys);
    window.removeEventListener("resize", this.resized);
  }

  tile() { return store.tiles?.find((tile) => tile.key === this.key) ?? null; }

  close() {
    this.remove();
    this.closed?.();
  }

  /* The moments of today the slider stops at: every five minutes recorded, or each whole hour. */
  stops() {
    const tile = this.tile(), { picture } = store;
    return picture && tile ? picture.momentsOf(this._hass, picture.record.of(tile, new Voice(this._hass, tile))) : stopsOf(this._hass);
  }

  clicked(event) {
    const button = event.target.closest?.("[data-do]");
    if (!button) return;
    this.read.clear();
    const what = button.dataset.do, tile = this.tile();
    if (what === "close") return this.close();
    if (what === "list") this.list = true;
    if (what === "info") this.info = !this.info;
    if (what === "tab") this.tab = button.dataset.tab;
    if (what === "pick") { this.stop(); Object.assign(this, { key: button.dataset.key, list: false, tab: null, at: null, info: false }); }
    if (what === "board" || what === "needs") {
      const board = dashboardOf(this.config, tile);
      if (board) { this.close(); go(what === "needs" && !this.config.dashboard ? `${board}#plan` : board); }
      return null;
    }
    if (what === "play") this.play();
    this.draw();
    return null;
  }

  dragged(event) {
    if (event.target.dataset.do !== "slide") return;
    const stops = this.stops(), i = Number(event.target.value);
    this.at = i >= stops.length ? null : stops[i];
    this.draw();
  }

  stop() {
    clearInterval(this.playing);
    this.playing = null;
  }

  /* Play today from its start, or from where it was left. */
  play() {
    if (this.playing) return this.stop();
    const stops = this.stops(), from = this.at ?? 0;
    this.at = stops.find((stop) => stop >= from) ?? null;
    if (this.at === null) return null;
    this.playing = setInterval(() => {
      this.at = this.stops().find((stop) => stop > this.at) ?? null;
      if (this.at === null) this.stop();
      this.draw();
    }, stops.length > 24 ? 100 : 600);
    return null;
  }

  /* Write a part again only when it says something new, so that a button is never replaced under a
     finger and the page keeps its place. */
  fill(selector, html) {
    const part = this.shadowRoot.querySelector(selector);
    if (this.written[selector] === html) return;
    this.written[selector] = html;
    part.innerHTML = html;
  }

  draw() {
    const tile = this.tile(), hass = this._hass;
    if (!this.shadowRoot || !hass) return;
    if (!tile) return void this.close();
    this.classList.toggle("dark", !!hass.themes?.darkMode);
    const back = this.read.keep();
    const st = told(tile, hass, this.at), say = (key, values) => st.voice.say(key, values);
    const board = dashboardOf(this.config, tile);
    const head = `<button type="button" class="hb" data-do="close" aria-label="${esc(say("close"))}">${ICONS.close}</button><h2>${esc(this.list ? say("all") : st.name)}</h2>${this.list ? "" : `${store.tiles.length > 1 ? `<button type="button" class="hb" data-do="list">${ICONS.list}<span class="t">${esc(say("all"))}</span></button>` : ""}${board ? `<button type="button" class="hb" data-do="board" aria-label="${esc(say("dashboard"))}">${ICONS.board}<span class="t">${esc(say("dashboard"))}</span></button>` : ""}<button type="button" class="hb" data-do="info" aria-label="${esc(say("about"))}" aria-pressed="${this.info}">${ICONS.info}</button>`}`;
    if (this.list) {
      this.shape = null;
      this.shadowRoot.innerHTML = `<style>${SHEET_CSS}</style><div class="sheet" role="dialog" aria-modal="true" aria-label="${esc(say("all"))}"><div class="head">${head}</div>${this.listView()}</div>`;
      return;
    }
    const phone = window.matchMedia(PHONE).matches;
    const stops = st.known && st.electricity && !st.tile.late ? this.stops() : [], replay = stops.length > 0;
    const live = st.power !== undefined && st.power !== null ? true : this.shape?.live ?? false;
    const stats = statsOf(st, phone).map((x) => `<span><span class="l">${esc(x.label)}</span><span class="v">${esc(x.value)}</span></span>`).join("");
    const words = `<div class="words"><span class="lead">${esc(st.lead)}</span><span class="big">${esc(st.big)}<span class="unit">${esc(st.unit)}</span></span>${flowLines(st, { long: true, two: true })}${st.untilShort || st.pill ? `<span class="until">${pillOf(st)}${esc(st.untilShort)}</span>` : ""}${stats ? `<div class="stats">${stats}</div>` : ""}</div>`;
    let picbox;
    if (live) {
      picbox = `<div class="hero${st.old ? " old" : ""}" style="background:${store.picture.SKIES[st.light]}">${words}${store.picture.powerPicture(st, true)}</div>`;
    } else {
      const H = Math.min(740, window.innerHeight - 40) - 56 - (replay ? 52 : 0);
      const pic = scene(st, phone ? { w: Math.min(window.innerWidth, 760), h: 236, s: 1 } : { w: 360, h: Math.max(H, 240), s: 1.9, low: Math.max(H, 240) * 0.52 });
      const tags = `${pic.way !== "still" ? `<span class="tag" style="${pic.tagFlow}">${esc(st.voice.kw(pic.way === "in" ? st.buy : st.sell))}</span>` : ""}${st.battery && st.charge !== null ? `<span class="tag" style="${pic.tagBattery}">${Math.round(st.charge)}%</span>` : ""}`;
      picbox = `${pic.svg}${words}${tags}`;
    }
    const shape = { live, id: [tile.key, replay, live, phone].join() };
    if (this.shape?.id !== shape.id) {
      this.written = {};
      const bar = replay ? `<div class="replay"><button type="button" data-do="play"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="currentColor"><path/></svg></button><span class="from"></span><input type="range" data-do="slide" min="0" step="1" aria-label="${esc(say("replay"))}"><span>${esc(say("now"))}</span></div>` : "";
      this.shadowRoot.innerHTML = `<style>${SHEET_CSS}${live ? store.picture.POWER_CSS : ""}</style><div class="sheet" role="dialog" aria-modal="true" aria-label="${esc(st.name)}"><div class="head"></div><div class="main"><div class="left${live ? " live" : ""}"><div class="picbox${live ? " phone" : ""}"></div><div class="pstats"></div>${bar}</div><div class="body"><div class="fixed"></div><div class="content"></div></div></div></div>`;
    }
    this.shape = shape;
    const [fixed, content] = this.bodyView(st, tile, hass, board);
    this.fill(".head", head);
    this.fill(".picbox", picbox);
    this.fill(".pstats", stats);
    this.fill(".fixed", fixed);
    this.fill(".content", content);
    if (replay) this.bar(st, stops);
    back();
  }

  /* The play button and the slider stay the same elements, so a finger holds on to them. */
  bar(st, stops) {
    const root = this.shadowRoot, button = root.querySelector("[data-do=play]"), slider = root.querySelector(".replay input");
    button.setAttribute("aria-label", st.voice.say(this.playing ? "pause" : "replay"));
    button.querySelector("path").setAttribute("d", this.playing ? "M6 4h4v14H6zM13 4h4v14h-4z" : "M6 3l12 8-12 8z");
    root.querySelector(".from").textContent = st.voice.clock(stops[0] - (stops.length > 24 ? 0 : HOUR));
    const index = this.at === null ? stops.length : stops.filter((stop) => stop < this.at).length;
    slider.max = stops.length;
    if (Number(slider.value) !== index) slider.value = index;
    slider.setAttribute("aria-valuetext", `${st.voice.clock(st.shown)}, ${st.big} ${st.unit}`);
  }

  bodyView(st, tile, hass, board) {
    const say = (key, values) => st.voice.say(key, values);
    const tabs = [["now", st.electricity], ["today", st.known && !tile.late], ["bill", st.known], ["last", st.known]].filter((tab) => tab[1]).map((tab) => tab[0]);
    const tab = tabs.includes(this.tab) ? this.tab : tabs[0];
    const needs = st.known && tile.cheaper ? `<${board ? 'button type="button" data-do="needs"' : "div"} class="needs">${ICONS.warn}<span><b>${esc(say("needs"))}</b> ${esc(cheaperText(st))}</span></${board ? "button" : "div"}>` : "";
    const info = this.info ? `<p class="info">${esc(say("info", { plan: tile.title }))}</p>` : "";
    const bar = tabs.length > 1 ? `<div class="tabs">${tabs.map((key) => `<button type="button" data-do="tab" data-tab="${key}" aria-pressed="${key === tab}">${esc(say(`tab_${key}`))}</button>`).join("")}</div>` : "";
    const full = st.metered && (st.solar || st.battery);
    const content = tab === "now" ? `${st.known ? `<div class="sources${full ? " full" : ""}">${sourcesBar(st)}</div>` : ""}${priceChart(st)}${st.old ? "" : bestTimes(st)}`
      : tab === "today" ? todayTab(st) : tab === "bill" ? billTab(st, hass) : tab === "last" ? lastTab(st, hass) : `<p class="note">${esc(st.until)}</p>`;
    return [`${info}${needs}${bar}`, content];
  }

  listView() {
    const rows = store.tiles.map((tile) => {
      const st = story(tile, this._hass), say = (key, values) => st.voice.say(key, values);
      const service = SERVICES[tile.service] || SERVICES.custom;
      const sub = st.known && st.spent !== null ? say(st.spent < 0 ? "made_sub" : "spent_sub", { amount: st.voice.money(Math.abs(st.spent)) }) : st.old ? say("old_short") : say(st.tile.late ? "late_use" : "no_meter");
      const value = st.known && st.heading !== null ? `${say("heading_short")} ${st.voice.money(st.heading, 0)}` : st.price === null ? "" : `${st.voice.price(st.price)} ${say("per", { unit: st.per })}`;
      return `<button type="button" class="lrow${tile.key === this.key ? " on" : ""}" data-do="pick" data-key="${esc(tile.key)}"><span class="ic"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="var(--utt-bar)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${service.d}"/></svg></span><span><b>${esc(st.name)}</b><span class="sub">${esc(sub)}</span></span>${spark(st.hours)}<span class="val">${esc(value)}</span></button>`;
    }).join("");
    const voice = new Voice(this._hass, null);
    return `<div class="list">${rows}<p class="note">${esc(voice.say("list_today"))}</p></div>`;
  }
}

// Home Assistant swaps the registry custom elements are defined in while it loads, so a single
// define can land in one the dashboard never reads. Define in whichever is current, for a while.
function define() {
  if (!customElements.get(CARD)) customElements.define(CARD, TariffTile);
  if (!customElements.get(SHEET)) customElements.define(SHEET, TariffSheet);
}
if (typeof document !== "undefined") {
  define();
  let tries = 0;
  const again = setInterval(() => { define(); if (++tries > 300) clearInterval(again); }, 100);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((card) => card.type === CARD)) {
    window.customCards.push({ type: CARD, name: "Utility Tariffs tile", description: "What a tariff is costing right now, with the detail behind it on a tap.", preview: true, documentationURL: "https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/tile.md" });
  }
}

export {
  story, chart, scale, moneyScale, READ_CSS, Readout, nearest, hoursByDay, usualDay, nextChange, slotsOf, store, TariffTile, TariffSheet,
  WORDS, Voice, SERVICES, ICONS, LEVELS, NAVY, HOUR, esc, num, r1, go, scene, flowRow, pillOf, statsOf, stopsOf, priceChart,
  dayChart, lastTab, sourcesBar, watts, told, batteryUse, flowLines, bestTimes, todayTab, billBars, billNote, billTitle, savedNote, cheaperText,
};
