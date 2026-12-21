(() => {
  "use strict";
  const dataUrl = "./porownania.json";
  const root = document.getElementById("comparisonResults");
  const status = document.getElementById("comparisonStatus");
  const sort = document.getElementById("comparisonSort");
  const search = document.getElementById("comparisonSearch");
  const freshness = document.getElementById("comparisonFreshness");
  let allowedHosts = new Set(["www.amazon.pl", "www.x-kom.pl", "ceneo.pl", "www.ceneo.pl"]);
  let products = [];
  const MAX_AGE_MS = 72 * 60 * 60 * 1000;
  const money = value => new Intl.NumberFormat("pl-PL", {style:"currency",currency:"PLN"}).format(value);
  const escapeHTML = value => String(value ?? "").replace(/[&<>"']/g, char => ({
    "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
  }[char]));
  const date = value => {
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? "brak danych" : new Intl.DateTimeFormat("pl-PL",{dateStyle:"medium",timeStyle:"short"}).format(d);
  };
  const safeUrl = value => {
    try {
      const u = new URL(value);
      return u.protocol === "https:" && allowedHosts.has(u.hostname.toLowerCase()) && !u.username && !u.password ? u.href : "";
    } catch { return ""; }
  };
  const validPrice = offer => Number.isFinite(Number(offer.price)) && Number(offer.price) > 0;
  const checkedTime = offer => Date.parse(offer.checkedAt);
  const isFresh = (offer, now) => {
    const checked = checkedTime(offer);
    return Number.isFinite(checked) && checked <= now && now - checked <= MAX_AGE_MS;
  };
  const total = offer => Number.isFinite(offer.shipping) && offer.shipping >= 0 ? Number(offer.price) + offer.shipping : null;

  function offerRow(offer, stale) {
    const href = safeUrl(offer.url);
    const knownTotal = stale ? null : total(offer);
    return `<article class="offer-row${stale ? " offer-row-stale" : ""}">
      <div class="offer-main"><strong>${escapeHTML(offer.store)}</strong><span class="offer-condition">${escapeHTML(offer.condition)}</span><p>${escapeHTML(offer.availability)}</p></div>
      <div class="offer-price"><strong>${stale ? "Cena wymaga odświeżenia" : money(Number(offer.price))}</strong><span>${stale ? "Nie pokazujemy starej ceny jako aktualnej" : "Cena produktu"}</span></div>
      <div class="offer-delivery"><strong>${stale || offer.shipping === null || !Number.isFinite(offer.shipping) ? "Do potwierdzenia" : money(offer.shipping)}</strong><span>Dostawa</span></div>
      <div class="offer-total"><strong>${knownTotal === null ? "Nieznany" : money(knownTotal)}</strong><span>Łącznie</span></div>
      <div class="offer-action"><a href="${href}" target="_blank" rel="${offer.affiliate ? "sponsored nofollow noopener noreferrer" : "nofollow noopener noreferrer"}">${stale ? "Sprawdź aktualną cenę ↗" : "Przejdź do sklepu ↗"}</a></div>
      <p class="offer-checked">${stale ? "Ostatnia znana aktualizacja danych: " : "Aktualizacja danych: "}${date(offer.checkedAt)} · ${escapeHTML(offer.shippingNote)}</p>
    </article>`;
  }

  function render() {
    const mode = sort.value;
    const query = search.value.trim().toLocaleLowerCase("pl-PL");
    const freshnessMode = freshness.value;
    const now = Date.now();
    let freshCount = 0, staleCount = 0, shownProducts = 0;
    const html = products.map(product => {
      const validOffers = (Array.isArray(product.offers) ? product.offers : []).filter(o =>
        safeUrl(o.url) && validPrice(o) && Number.isFinite(checkedTime(o)) && checkedTime(o) <= now
      );
      const searchable = [product.name, product.manufacturer, product.modelCode, product.ean, product.variant,
        ...validOffers.map(o => o.store)].join(" ").toLocaleLowerCase("pl-PL");
      if (query && !searchable.includes(query)) return "";
      const currentOffers = validOffers.filter(o => isFresh(o, now)).sort((a,b) => {
        if (mode === "price") return Number(a.price) - Number(b.price);
        const at = total(a), bt = total(b);
        if (at === null && bt !== null) return 1;
        if (at !== null && bt === null) return -1;
        return at === null ? Number(a.price) - Number(b.price) : at - bt;
      });
      const staleOffers = validOffers.filter(o => !isFresh(o, now));
      freshCount += currentOffers.length;
      staleCount += staleOffers.length;
      const visibleCurrent = freshnessMode === "stale" ? [] : currentOffers;
      const visibleStale = freshnessMode === "fresh" ? [] : staleOffers;
      if (freshnessMode === "fresh" && !currentOffers.length) return "";
      if (freshnessMode === "stale" && !staleOffers.length) return "";
      shownProducts++;
      return `<section class="product-compare">
        <div class="product-heading"><div><span class="eyebrow">DOPASOWANIE MODELU</span><h2>${escapeHTML(product.name)}</h2><p>Producent: ${escapeHTML(product.manufacturer)} · Kod: <b>${escapeHTML(product.modelCode)}</b> · EAN: <b>${escapeHTML(product.ean)}</b></p><p>${escapeHTML(product.variant)}</p></div><span class="offer-count">${currentOffers.length} aktualnych ofert</span></div>
        <div class="offer-list">${visibleCurrent.map(o => offerRow(o, false)).join("") || (freshnessMode === "stale" ? "" : '<p>Brak świeżych ofert. Nie prezentujemy starych cen jako aktualnych.</p>')}</div>
        ${visibleStale.length ? `<details class="stale-offers"><summary>Oferty wymagające ponownego sprawdzenia (${visibleStale.length})</summary><p class="stale-notice">Ostatnia znana cena nie jest aktualną ofertą. Kliknij, aby sprawdzić bieżącą cenę bezpośrednio u sprzedawcy.</p><div class="offer-list">${visibleStale.map(o => offerRow(o, true)).join("")}</div></details>` : ""}
      </section>`;
    }).join("");
    root.innerHTML = html || '<p class="empty-note">Nie znaleziono modeli pasujących do filtrów. Zmień frazę lub zakres aktualności ofert.</p>';
    status.textContent = `Modele: ${shownProducts}/${products.length} · ${freshCount} aktualnych ofert · ${staleCount} ofert wymaga ponownego sprawdzenia. Sortowanie: ${mode === "price" ? "cena produktu" : "znany koszt całkowity"}.`;
  }

  fetch(dataUrl + "?v=" + encodeURIComponent(Date.now()), {cache:"no-store"})
    .then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(data => {
      if (!data || !Array.isArray(data.products)) throw new Error("Nieprawidłowy format katalogu porównań.");
      for (const host of Array.isArray(data.allowedHosts) ? data.allowedHosts : []) {
        if (typeof host === "string" && /^(?:[a-z0-9-]+\.)*[a-z0-9-]+$/.test(host)) allowedHosts.add(host.toLowerCase());
      }
      products = data.products;
      render();
      sort.addEventListener("change", render);
      search.addEventListener("input", render);
      freshness.addEventListener("change", render);
      document.getElementById("dataUpdated").textContent = date(data.updatedAt);
    })
    .catch(error => {
      status.textContent = "Nie udało się wczytać porównań. " + error.message;
      root.innerHTML = '<p class="empty-note">Katalog porównań jest chwilowo niedostępny. Nie pokazujemy niezweryfikowanych cen.</p>';
    });
})();