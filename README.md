# Tanievo.pl

Responsywny serwis zakupowy publikowany jako statyczna strona przez GitHub Pages z repozytorium `ryspyc-art/tanievo` (gałąź `main`), pod domeną [https://tanievo.pl](https://tanievo.pl).

## Funkcje serwisu

- katalog produktów z wyszukiwaniem, kategoriami, filtrowaniem i sortowaniem,
- dodatkowe oferty wczytywane z publikowanego katalogu Awin,
- porównywarka cen i warunków dostawy dla wybranych produktów,
- historia cen dla produktów, dla których zapisano aktualne pomiary,
- kupony rabatowe i treści poradnikowe,
- ulubione produkty zapisywane lokalnie w przeglądarce,
- oznaczenia linków partnerskich i informacja o afiliacji,
- responsywny układ na telefonach i komputerach.

Ceny z feedu są traktowane jako aktualne tylko wtedy, gdy data aktualizacji mieści się w oknie 72 godzin. Brak świeżej ceny nie oznacza braku produktu — użytkownik powinien sprawdzić cenę i dostępność bezpośrednio u sprzedawcy.

## Katalog i automatyzacja

- `data/catalog/manifest.json` — manifest publikowanego katalogu oraz lista plików podzielonych na kategorie.
- `data/catalog/category-*.json` — porcje katalogu generowane przez importer i publikator.
- `scripts/update_awin.py` — importer pojedynczego feedu Awin lub listy feedów wydawcy; importuje aktywne standardowe feedy CSV, waliduje HTTPS i hosty oraz kontroluje przekierowania.
- `scripts/update_ceneo.py` — importer Ceneo, uruchamiany wyłącznie po spełnieniu warunku zatwierdzenia integracji.
- `scripts/update_price_history.py` — zapis dziennych pomiarów cen; historia jest ograniczana do 90 dni i maksymalnie 20 000 produktów.
- `scripts/publish_catalog.py` — dzieli katalog i historię cen na pliki publikacyjne.
- `.github/workflows/update-ceneo.yml` — cykliczna aktualizacja katalogu i historii cen (co 6 godzin) oraz możliwość ręcznego uruchomienia.

### Konfiguracja wielu feedów Awin

Aby pobierać produkty z wielu aktywnych programów, dodaj w GitHub: **Settings → Secrets and variables → Actions → New repository secret** sekret `AWIN_FEED_LIST_URL`. Wartością jest adres listy feedów skopiowany z Awin Toolbox → Create-a-Feed. Domyślna allowlista obejmuje `Acer PL`, `AliExpress PL`, `Samsung PL`, `Proshop - PL`, `MSI PL`, `Sony PL` i `Aerium PL`. Workflow dopisuje te sklepy do wartości AWIN_FEED_ADVERTISER_NAMES, zachowując istniejące wpisy repozytorium. Importer przyjmuje wyłącznie feedy ze statusem aktywnego partnerstwa i formatem Awin CSV — samo dodanie nazwy nie aktywuje programu ani nie omija akceptacji reklamodawcy. Szczegóły i statusy partnerów opisano w docs/partner-expansion.md. Nie umieszczaj klucza feedu w zmiennej publicznej ani w kodzie. Awin udostępnia listę CSV pod adresem `https://productdata.awin.com/datafeed/list/apikey/{DATA_FEED_KEY}` lub `https://ui.awin.com/productdata-darwin-download/publisher/{PUBLISHER_ID}/{DATA_FEED_KEY}/1/feedList` (dla konta wydawcy podstaw właściwy identyfikator). Klucz Data Feed jest odrębny od Publisher API Key. Nie umieszczaj klucza w repozytorium ani w publicznym pliku. Importer pobiera wyłącznie aktywne standardowe feedy Awin w formacie CSV, odrzuca feedy Google i nieaktywne programy. Jeśli lista nie jest skonfigurowana, zachowany jest dotychczasowy pojedynczy sekret `AWIN_FEED_URL` jako tryb zgodności.
- `tests/` — testy importerów, katalogu, stron i konfiguracji.

Katalog publikacyjny jest odczytywany przez przeglądarkę z plików w `data/catalog/`. Plik roboczy `products.json` jest tworzony w trakcie workflow i nie jest docelowym plikiem publikacyjnym. Liczba rekordów i podział na pliki zmieniają się wraz z feedem; wartość `count` w manifeście jest liczbą rekordów, a nie gwarantowaną liczbą unikalnych modeli.

## Analityka

- Google Analytics 4 (`G-Z13FRKMN0W`) jest ładowany przez `ga4-consent.js` po decyzji użytkownika dotyczącej analityki.
- GoatCounter służy do zagregowanego pomiaru odsłon i wybranych kliknięć wychodzących.
- `tanievo-analytics.js` odpowiada za zdarzenia kliknięć.
- Google Tag Manager nie jest wymagany do działania obecnej, bezpośredniej integracji GA4.

Dane analityczne należy interpretować oddzielnie od raportów sprzedażowych sieci partnerskich. Kliknięcie w link nie jest potwierdzeniem zakupu ani naliczenia prowizji.

## Partnerzy i afiliacja

W serwisie występują linki i oferty z programów Awin, Amazon PartnerNet i webePartners. Część odnośników Ceneo zawiera parametry partnera. Sam fakt obecności parametrów lub przekierowania nie potwierdza prawidłowego przypisania kliknięcia ani prowizji — należy to weryfikować w panelu danej sieci.

Importer API Ceneo pozostaje zabezpieczony warunkiem `CENEO_API_PUBLICATION_APPROVED=YES` oraz wymaganymi sekretami `CENEO_API_KEY` i `CENEO_PARTNER_ID`. Nie należy włączać importu ani publikować danych Ceneo bez potwierdzenia zasad ich wykorzystania.

Linki do Komputronik i innych sklepów należy opisywać zgodnie z ich rzeczywistym statusem: zwykły odnośnik, wyszukiwanie produktu, porównanie albo link afiliacyjny. Nie deklarujemy prowizji bez potwierdzenia w panelu programu.

## Najważniejsze pliki

- `index.html` — strona główna i metadane SEO.
- `app.js` — wyszukiwanie, filtrowanie, renderowanie katalogu i ładowanie opublikowanych porcji.
- `catalog-extra.js` — dodatkowe, ręcznie utrzymywane pozycje katalogowe.
- `amazon-offers.json` — statyczny zbiór ofert Amazon i porównań; ceny są prezentowane tylko wtedy, gdy data sprawdzenia spełnia regułę świeżości.
- `porownywarka.html`, `porownywarka.js`, `porownania.json` — porównywarka wybranych modeli i ofert.
- `tanievo-analytics.js`, `ga4-consent.js` — analityka i obsługa zgód.
- `polityka-prywatnosci.html` — opis przetwarzania danych i narzędzi.
- `o-afiliacji.html` — wyjaśnienie linków partnerskich.
- `sitemap.xml`, `robots.txt`, `CNAME` — indeksowanie i konfiguracja domeny.
- `.github/workflows/validate.yml` — kontrola jakości przy pushu i Pull Requestach.

## Publikacja i bezpieczeństwo zmian

Workflow `Kontrola jakości projektu` sprawdza składnię skryptów, dane kuponów i testy. GitHub Pages ma osobny proces budowania i wdrażania — oba statusy należy sprawdzać niezależnie.

Zmiany funkcjonalne należy przygotowywać na osobnej gałęzi, sprawdzać przez CI i przegląd Pull Requesta, a dopiero potem scalać z `main`. Status udanego CI nie oznacza automatycznie, że zmiana została opublikowana.

Plik `CNAME` wskazuje domenę `tanievo.pl`. Canonical, Open Graph, `robots.txt` i `sitemap.xml` powinny wskazywać adres HTTPS domeny produkcyjnej. Status GitHub Pages sam w sobie nie potwierdza propagacji DNS ani gotowości certyfikatu HTTPS.
