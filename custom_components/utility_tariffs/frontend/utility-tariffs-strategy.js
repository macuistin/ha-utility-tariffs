// Lovelace dashboard strategy for Utility Tariffs.
// Add it from Settings > Dashboards > Add dashboard > Community dashboards, or make a dashboard
// whose whole configuration is:
//   strategy:
//     type: custom:utility-tariffs
// The integration builds the cards from the entities this install has, so nothing is renamed.
const WS_TYPE = "utility_tariffs/dashboard";
const NAME = "utility-tariffs";
const NOT_READY = ["unknown_command", "not_found"];
const DOCS = "https://github.com/macuistin/ha-utility-tariffs/blob/main/docs";

// Filled in as the script runs. Type `window.utilityTariffsStrategy` in the browser console on a
// page that shows the timeout: no value means this script never ran, and a value says when it
// ran (ms since the page started) and when each name was defined. A name listed twice was
// defined again after Home Assistant replaced its registry.
const nowMs = () => (typeof performance !== "undefined" ? Math.round(performance.now()) : null);
const trace = (window.utilityTariffsStrategy = { ranAtMs: nowMs(), defined: [], errors: [] });

// Home Assistant waits 5 seconds for the element and never asks again. When the script arrives
// later, the page shows an error card naming the element. This finds that card and asks the
// dashboard to build again, which it does on the event it gets when the connection returns.
const TIMEOUT_TEXT = /Timeout waiting for strategy element ll-strategy-(dashboard-)?utility-tariffs/i;
const CHECK_AFTER_MS = [0, 1000, 3000, 6000, 12000];
const MAX_REBUILDS = 2;
// A dashboard page holds about 6,000 nodes, so the search must not stop near that.
const MAX_NODES = 60000;

class UtilityTariffsStrategy extends HTMLElement {
  static noEditor = true;

  // True when the page shows Home Assistant's timeout for this strategy and `rebuild` was called.
  // The error card is drawn inside a shadow root, so the search goes through them.
  static recoverIfTimedOut(root, rebuild) {
    const pending = [root];
    let seen = 0;
    while (pending.length && seen < MAX_NODES) {
      const node = pending.pop();
      seen += 1;
      if (!node) continue;
      if (node.nodeType === 3 && TIMEOUT_TEXT.test(node.nodeValue || "")) {
        rebuild();
        return true;
      }
      if (node.shadowRoot) pending.push(node.shadowRoot);
      for (const child of Array.from(node.childNodes || [])) pending.push(child);
    }
    return false;
  }

  static getCreateSuggestions(_hass) {
    return { title: "Utility Tariffs", icon: "mdi:receipt-text" };
  }

  // Just after Home Assistant starts the command may not exist yet, or the integration may still
  // be loading. Ask again for a minute before showing a message.
  static retryEveryMs = 2000;
  static retryForMs = 60000;

  static async generate(_config, hass) {
    const started = Date.now();
    for (;;) {
      try {
        // The pictures are images and cannot read the theme, so the page says which it uses.
        const dark = Boolean(hass && hass.themes && hass.themes.darkMode);
        return await hass.callWS({ type: WS_TYPE, dark });
      } catch (err) {
        if (err && NOT_READY.includes(err.code) && Date.now() - started < this.retryForMs) {
          await new Promise((resolve) => setTimeout(resolve, this.retryEveryMs));
          continue;
        }
        const reason = (err && (err.message || err.code)) || "unknown error";
        const content = `Utility Tariffs could not build the dashboard: ${reason}. Check that the integration is loaded under Settings > Devices & services. See the [troubleshooting page](${DOCS}/troubleshooting.md).`;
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
      if (customElements.get(name)) continue;
      customElements.define(name, class extends UtilityTariffsStrategy {});
      trace.defined.push([name, nowMs()]);
    } catch (err) {
      trace.errors.push(String(err));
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
    description: "A tab for each tariff: the bill so far, with a page behind each figure.",
    documentationURL: `${DOCS}/examples/README.md`,
  });
}

// A page that got the script late recovers by itself. It is skipped where there is no page.
if (typeof document !== "undefined" && typeof window.setTimeout === "function") {
  const rebuild = () => {
    console.warn("Utility Tariffs: the dashboard timed out, building it again", trace);
    window.dispatchEvent(new CustomEvent("connection-status", { detail: "connected" }));
  };
  let rebuilds = 0;
  for (const delay of CHECK_AFTER_MS) {
    window.setTimeout(() => {
      if (rebuilds < MAX_REBUILDS && UtilityTariffsStrategy.recoverIfTimedOut(document, rebuild)) {
        rebuilds += 1;
      }
    }, delay);
  }
}
