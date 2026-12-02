/* Tanievo GA4 — uruchamianie wyłącznie po świadomej zgodzie na analitykę. */
(() => {
  const GA_ID = "G-Z13FRKMN0W";
  const KEY = "tanievo_ga4_consent";
  let saved = null;\n  try { saved = localStorage.getItem(KEY); } catch (_) { saved = null; }
  const css = document.createElement("style");
  css.textContent = "#tanievo-consent{position:fixed;z-index:99999;left:16px;right:16px;bottom:16px;background:#172233;color:#fff;padding:18px;border-radius:16px;box-shadow:0 8px 32px #0005;font:15px/1.5 system-ui}#tanievo-consent p{margin:0 0 12px}#tanievo-consent button{border:0;border-radius:10px;padding:10px 14px;margin:4px;font-weight:700;cursor:pointer}#tanievo-consent .yes{background:#ff7b32;color:#fff}#tanievo-consent .no{background:#e8edf2;color:#172233}";
  document.head.appendChild(css);
  function loadGA(){
    if(window.__tanievoGALoaded)return;window.__tanievoGALoaded=true;
    window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}window.gtag=gtag;
    gtag("js",new Date());gtag("config",GA_ID,{anonymize_ip:true});
    const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id="+GA_ID;document.head.appendChild(s);
  }
  function showBanner(){
    if(document.getElementById("tanievo-consent"))return;
    const box=document.createElement("section");box.id="tanievo-consent";box.setAttribute("role","dialog");box.setAttribute("aria-label","Ustawienia analityki");
    box.innerHTML='<p><strong>Statystyki Tanievo</strong><br>Chcemy korzystać z Google Analytics, aby analizować ruch i ulepszać serwis. Analityka uruchomi się dopiero po Twojej zgodzie. Szczegóły w <a href="/polityka-prywatnosci.html" style="color:#ffd2b5">polityce prywatności</a>.</p><button class="yes" type="button">Akceptuję analitykę</button><button class="no" type="button">Odrzucam</button>';
    box.querySelector(".yes").addEventListener("click",()=>{try { localStorage.setItem(KEY,"yes"); } catch (_) {} box.remove();loadGA()});
    box.querySelector(".no").addEventListener("click",()=>{try { localStorage.setItem(KEY,"no"); } catch (_) {} box.remove()});
    document.body.appendChild(box);
  }
  const settings=document.createElement("button");settings.type="button";settings.textContent="Ustawienia analityki";settings.setAttribute("aria-label","Zmień zgodę na analitykę");settings.style.cssText="position:fixed;z-index:99998;right:12px;bottom:12px;border:1px solid #bbb;background:#fff;color:#172233;border-radius:999px;padding:8px 12px;font:13px system-ui;cursor:pointer";settings.addEventListener("click",showBanner);document.body.appendChild(settings);\n  if(saved==="yes")loadGA();else if(saved!=="no")showBanner();
})();