// Lovelace dashboard strategy for Utility Tariffs.
// Add it from Settings > Dashboards > Add dashboard > Community dashboards, or make a dashboard
// whose whole configuration is:
//   strategy:
//     type: custom:utility-tariffs
// The integration builds the cards from the entities this install has, so nothing is renamed.
const WS_TYPE = "utility_tariffs/dashboard";
const NAME = "utility-tariffs";
const NOT_READY = ["unknown_command", "not_found"];
const RETRY_EVERY_MS = 2000;
const RETRY_FOR_MS = 60000;

class UtilityTariffsStrategy extends HTMLElement {
  static noEditor = true;

  static getCreateSuggestions(_hass) {
    return { title: "Utility Tariffs", icon: "mdi:receipt-text" };
  }

  // Just after Home Assistant starts the command may not exist yet, or the integration may still
  // be loading. Ask again for a minute before showing a message.
  static async generate(_config, hass) {
    const started = Date.now();
    for (;;) {
      try {
        return await hass.callWS({ type: WS_TYPE });
      } catch (err) {
        if (err && NOT_READY.includes(err.code) && Date.now() - started < RETRY_FOR_MS) {
          await new Promise((resolve) => setTimeout(resolve, RETRY_EVERY_MS));
          continue;
        }
        const reason = (err && (err.message || err.code)) || "unknown error";
        const content = `Utility Tariffs could not build the dashboard: ${reason}. Check that the integration is loaded under Settings > Devices & services.`;
        return { views: [{ title: "Utility Tariffs", cards: [{ type: "markdown", content }] }] };
      }
    }
  }
}

// Home Assistant swaps window.customElements for a registry that starts empty and asks only that
// one for the strategy, and it asks once, for 5 seconds. A name defined before the swap is lost,
// so each name is defined in the current registry now and every 100 ms for 30 seconds.
const ELEMENT_NAMES = ["ll-strategy-dashboard-utility-tariffs", "ll-strategy-utility-tariffs"];

function defineMissingElements() {
  for (const name of ELEMENT_NAMES) {
    try {
      if (!customElements.get(name)) customElements.define(name, class extends UtilityTariffsStrategy {});
    } catch (err) {
      console.error(`Utility Tariffs: could not define ${name}`, err);
    }
  }
}

defineMissingElements();
if (typeof setInterval === "function") {
  const until = Date.now() + 30000;
  const timer = setInterval(() => {
    defineMissingElements();
    if (Date.now() >= until) clearInterval(timer);
  }, 100);
  if (timer && typeof timer.unref === "function") timer.unref();
}

window.customStrategies = window.customStrategies || [];
if (!window.customStrategies.some((entry) => entry.type === NAME)) {
  window.customStrategies.push({
    type: NAME,
    strategyType: "dashboard",
    name: "Utility Tariffs",
    description: "The bill so far, what solar and a battery saved, and the cheapest plans.",
    documentationURL: "https://github.com/macuistin/ha-utility-tariffs/blob/main/docs/examples/README.md",
  });
}
