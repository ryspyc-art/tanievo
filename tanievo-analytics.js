/* Tanievo: zagregowane zdarzenia kliknięć w linki partnerskie. Bez cookies i identyfikatorów sesji. */
(() => {
  "use strict";

  function affiliateNetwork(destination) {
    const host = destination.hostname.toLowerCase().replace(/^www\./, "");
    if (host === "awin1.com" || host.endsWith(".awin1.com")) return "awin";
    if (host === "webep1.com" || host.endsWith(".webep1.com") ||
        host === "click.webeh1.com" || host.endsWith(".webeh1.com")) return "webe";
    if (host === "tmlead.pl" || host.endsWith(".tmlead.pl")) return "tmlead";
    if (host === "amazon.pl" || host.endsWith(".amazon.pl")) {
      return destination.searchParams.get("tag") === "tanievo-21" ? "amazon" : "";
    }
    if (host === "ceneo.pl" || host.endsWith(".ceneo.pl")) {
      const tracking = new URLSearchParams(destination.hash.replace(/^#/, ""));
      return tracking.has("cid") && tracking.has("pid") ? "ceneo" : "";
    }
    return "";
  }

  document.addEventListener("click", event => {
    const target = event.target instanceof Element ? event.target : null;
    const link = target?.closest("a[href]");
    if (!link || !window.goatcounter || typeof window.goatcounter.count !== "function") return;

    let destination;
    try { destination = new URL(link.href, window.location.href); }
    catch { return; }
    if (destination.origin === window.location.origin) return;

    const network = affiliateNetwork(destination);
    if (!network) return;

    window.goatcounter.count({
      path: "/klik/" + network,
      title: "Kliknięcie afiliacyjne — " + network,
      event: true,
      no_session: true
    });
  });
})();
