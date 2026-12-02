/* Tanievo GA4 — uruchamianie wyłącznie po świadomej zgodzie na analitykę. */
(() => {
  "use strict";

  const GA_ID = "G-Z13FRKMN0W";
  const KEY = "tanievo_ga4_consent";
  let saved = null;

  try {
    saved = localStorage.getItem(KEY);
  } catch (_) {
    saved = null;
  }

  const css = document.createElement("style");
  css.textContent = "#tanievo-consent{position:fixed;z-index:99999;left:16px;right:16px;bottom:16px;background:#172233;color:#fff;padding:18px;border-radius:16px;box-shadow:0 8px 32px #0005;font:15px/1.5 system-ui}#tanievo-consent p{margin:0 0 12px}#tanievo-consent button{border:0;border-radius:10px;padding:10px 14px;margin:4px;font-weight:700;cursor:pointer}#tanievo-consent .yes{background:#ff7b32;color:#fff}#tanievo-consent .no{background:#e8edf2;color:#172233}";
  document.head.appendChild(css);

  function track(eventName, parameters) {
    if (saved !== "yes" || typeof window.gtag !== "function") return;
    window.gtag("event", eventName, parameters || {});
  }

  function loadGA() {
    if (window.__tanievoGALoaded) return;
    window.__tanievoGALoaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", GA_ID, { anonymize_ip: true });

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
        try {
          destination = new URL(link.href, window.location.href);
        } catch (_) {
          destination = null;
        }
        if (destination && destination.origin !== window.location.origin) {
          track("affiliate_outbound_click", {
            link_url: destination.href,
            link_domain: destination.hostname,
            link_text: (link.innerText || link.getAttribute("aria-label") || "").trim().slice(0, 100)
          });
        }
      }

      const button = target.closest("button");
      if (button) {
        const label = (button.innerText || button.getAttribute("aria-label") || "").trim();
        if (/kopiuj|copy/i.test(label)) {
          track("coupon_copy", { button_text: label.slice(0, 100) });
        }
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
