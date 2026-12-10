/* Tanievo GA4 — uruchamianie wyłącznie po świadomej zgodzie na analitykę. */
(() => {
  "use strict";

  const GA_ID = "G-Z13FRKMN0W";
  const KEY = "tanievo_ga4_consent";
  let saved = null;

  try { saved = localStorage.getItem(KEY); } catch (_) { saved = null; }

  const css = document.createElement("style");
  css.textContent = "#tanievo-consent{position:fixed;z-index:99999;left:16px;right:16px;bottom:16px;background:#172233;color:#fff;padding:18px;border-radius:16px;box-shadow:0 8px 32px #0005;font:15px/1.5 system-ui}#tanievo-consent p{margin:0 0 12px}#tanievo-consent button{border:0;border-radius:10px;padding:10px 14px;margin:4px;font-weight:700;cursor:pointer}#tanievo-consent .yes{background:#ff7b32;color:#fff}#tanievo-consent .no{background:#e8edf2;color:#172233}";
  document.head.appendChild(css);

  function cleanText(value, maxLength = 100) {
    return String(value || "").replace(/\s+/g, " ").trim().slice(0, maxLength);
  }

  function getClickContext(link, destination) {
    const productCard = link.closest(".product-card");
    const context = link.closest(".product-card, .comparison-store, .promo-banner, .deal-card, article, section");
    const productName = cleanText(
      productCard?.querySelector(".product-title-link, h3, h2")?.textContent ||
      context?.querySelector("h1, h2, h3")?.textContent ||
      ""
    , 150);

    const storeLabel = cleanText(
      productCard?.querySelector(".store, .product-store, [data-store]")?.textContent ||
      link.closest(".comparison-store")?.querySelector(".comparison-store-name")?.textContent ||
      link.dataset.store ||
      ""
    , 80);

    const host = destination.hostname.toLowerCase().replace(/^www\./, "");
    let merchant = storeLabel;
    let affiliateNetwork = "direct";

    if (host === "awin1.com" || host.endsWith(".awin1.com")) affiliateNetwork = "awin";
    else if (host === "webep1.com" || host.endsWith(".webep1.com") ||
      host === "click.webeh1.com" || host.endsWith(".webeh1.com")) affiliateNetwork = "webe";
    else if (host === "tmlead.pl" || host.endsWith(".tmlead.pl")) affiliateNetwork = "tmlead";
    else if ((host === "amazon.pl" || host.endsWith(".amazon.pl")) &&
      destination.searchParams.get("tag") === "tanievo-21") {
      merchant = merchant || "Amazon";
      affiliateNetwork = "amazon";
    }
    else if (host === "ceneo.pl" || host.endsWith(".ceneo.pl")) {
      merchant = merchant || "Ceneo";
      const tracking = new URLSearchParams(destination.hash.replace(/^#/, ""));
      if (tracking.has("cid") && tracking.has("pid")) affiliateNetwork = "ceneo";
    }

    if (!merchant) {
      const contextText = cleanText(context?.getAttribute("aria-label") || context?.querySelector("h1, h2, h3")?.textContent || "", 100);
      const knownStores = ["Acer", "MSI", "Xiaomi", "Komputronik", "MediaMarkt", "Allegro", "Lantre", "RG CAMP", "Solve24", "Marbo Sport"];
      merchant = knownStores.find(name => (contextText + " " + cleanText(link.textContent, 100)).toLowerCase().includes(name.toLowerCase())) || host;
    }

    return {
      store_name: cleanText(merchant, 80),
      product_name: productName || cleanText(link.getAttribute("aria-label") || link.textContent, 150),
      affiliate_network: affiliateNetwork
    };
  }

  function track(eventName, parameters) {
    if (saved !== "yes" || typeof window.gtag !== "function") return;
    window.gtag("event", eventName, parameters || {});
  }

  function updateGoogleConsent(analyticsGranted) {
    if (typeof window.gtag !== "function") return;
    window.gtag("consent", "update", {
      analytics_storage: analyticsGranted ? "granted" : "denied",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied"
    });
  }

  function loadGA() {
    if (window.__tanievoGALoaded) {
      updateGoogleConsent(true);
      return;
    }
    window.__tanievoGALoaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("consent", "default", {
      analytics_storage: "denied",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied",
      wait_for_update: 500
    });
    updateGoogleConsent(true);
    window.gtag("js", new Date());
    const debugMode = new URLSearchParams(window.location.search).get("ga_debug") === "1";
    window.gtag("config", GA_ID, { anonymize_ip: true, ...(debugMode ? { debug_mode: true } : {}) });

    const script = document.createElement("script");
    script.async = true;
    script.src = "https://www.googletagmanager.com/gtag/js?id=" + GA_ID;
    document.head.appendChild(script);

    document.addEventListener("click", event => {
      const target = event.target instanceof Element ? event.target : null;
      if (!target) return;

      const link = target.closest("a[href]");
      if (link) {
        let destination;
        try { destination = new URL(link.href, window.location.href); } catch (_) { destination = null; }

        if (destination && destination.origin !== window.location.origin) {
          const context = getClickContext(link, destination);
          const common = {
            link_url: destination.origin + destination.pathname,
            link_domain: destination.hostname,
            link_text: cleanText(link.innerText || link.getAttribute("aria-label") || "", 100),
            store_name: context.store_name,
            product_name: context.product_name
          };

          track("outbound_click", common);

          const rel = (link.getAttribute("rel") || "").toLowerCase().split(/\s+/);
          const ceneoTracking = (destination.hostname.toLowerCase() === "ceneo.pl" ||
            destination.hostname.toLowerCase().endsWith(".ceneo.pl")) &&
            (() => {
              const tracking = new URLSearchParams(destination.hash.replace(/^#/, ""));
              return tracking.has("cid") && tracking.has("pid");
            })();
          const isAffiliate = rel.includes("sponsored") || ceneoTracking ||
            context.affiliate_network !== "direct";

          if (isAffiliate) {
            track("affiliate_click", {
              ...common,
              affiliate_network: context.affiliate_network
            });
          }
        }
      }

      const button = target.closest("button");
      if (button) {
        const label = cleanText(button.innerText || button.getAttribute("aria-label") || "");
        if (/kopiuj|copy/i.test(label)) track("coupon_copy", { button_text: label });
      }
    });
  }

  function showBanner() {
    if (document.getElementById("tanievo-consent")) return;
    const box = document.createElement("section");
    box.id = "tanievo-consent";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Ustawienia analityki");
    box.innerHTML = '<p><strong>Statystyki Tanievo</strong><br>Chcemy korzystać z Google Analytics, aby analizować ruch i ulepszać serwis. Analityka uruchomi się dopiero po Twojej zgodzie. Szczegóły w <a href="/polityka-prywatnosci.html" style="color:#ffd2b5">polityce prywatności</a>.</p><button class="yes" type="button">Akceptuję analitykę</button><button class="no" type="button">Odrzucam</button>';
    box.querySelector(".yes").addEventListener("click", () => {
      try { localStorage.setItem(KEY, "yes"); } catch (_) {}
      saved = "yes";
      box.remove();
      loadGA();
    });
    box.querySelector(".no").addEventListener("click", () => {
      try { localStorage.setItem(KEY, "no"); } catch (_) {}
      saved = "no";
      updateGoogleConsent(false);
      box.remove();
    });
    document.body.appendChild(box);
  }

  const settings = document.createElement("button");
  settings.type = "button";
  settings.textContent = "Ustawienia analityki";
  settings.setAttribute("aria-label", "Zmień zgodę na analitykę");
  settings.style.cssText = "position:fixed;z-index:99998;right:12px;bottom:12px;border:1px solid #bbb;background:#fff;color:#172233;border-radius:999px;padding:8px 12px;font:13px system-ui;cursor:pointer";
  settings.addEventListener("click", showBanner);
  document.body.appendChild(settings);

  if (saved === "yes") loadGA();
  else if (saved !== "no") showBanner();
})();
