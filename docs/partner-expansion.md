# Rozbudowa sieci partnerów Tanievo

Aktualizacja: 27 grudnia 2026 r.

## Priorytet: polska elektronika i technologia

Tanievo rozwija katalog produktów oraz porównywarkę w oparciu o autoryzowane feedy partnerskie. Do importu trafiają wyłącznie aktywne partnerstwa, dostępne feedy produktowe i oferty zgodne z warunkami programu. Nazwa na allowliście nie oznacza akceptacji programu ani prawa do pobierania danych.

## Status w Awin

### Aktywne partnerstwa
- Acer PL — elektronika i komputery; aktywne.
- AliExpress PL — gadżety i elektronika; aktywne.
- Oponytanio PL — motoryzacja; poza głównym zakresem katalogu technologicznego.
- Simbye i Sunsy — usługi eSIM; poza porównywarką sprzętu.

### Oczekujące aplikacje
- Samsung PL — aplikacja oczekuje na decyzję reklamodawcy.
- Proshop - PL — aplikacja oczekuje na decyzję reklamodawcy.
- MSI PL — aplikacja oczekuje na decyzję reklamodawcy.

### Kandydaci do aplikacji
- Sony PL — oficjalny sklep z telewizorami, audio, aparatami i urządzeniami mobilnymi. Awin wskazuje typ partnera Comparison Engine jako dozwolony.
- Aerium PL — hulajnogi elektryczne, drony, klimatyzatory, osuszacze i oczyszczacze. Awin wskazuje typ partnera Comparison Engine jako dozwolony; warunki zabraniają nieautoryzowanego scrapowania cen i automatycznego pozyskiwania danych. Używać wyłącznie oficjalnego feedu/API udostępnionego przez reklamodawcę/Awin.

## Warunki, które importer musi respektować

- Samsung: SEM jest zabroniony; materiały reklamowe i copy muszą pochodzić z zatwierdzonych źródeł. Program dopuszcza strony contentowe i porównywarki.
- Proshop: SEM/SEA jest zabroniony. Niektóre transakcje (m.in. określone karty NVIDIA Founders Edition, przedsprzedaż, licencje cyfrowe i B2B) mogą być wyłączone z prowizji w ramach cashback.
- MSI: wyłączone z prowizji są m.in. laptopy, handheldy, karty graficzne, klawiatury, myszy, pamięci/SSD, routery, akcesoria, usługi płatne i produkty refurbished. Zabronione jest brand bidding na MSI i nazwy serii/produktów. Przed publikacją feedu trzeba uwzględnić te wyłączenia w klasyfikacji ofert.
- Sony: typ partnera Comparison Engine jest dozwolony; prowizja zależy od kategorii produktu, a PlayStation może nie generować prowizji.

## Import i bezpieczeństwo

Workflow dopuszcza nazwy nowych partnerów na allowliście, ale skrypt nadal filtruje feedy po statusie aktywnego partnerstwa i formacie Awin CSV. Dzięki temu oczekujące aplikacje i nieaktywne relacje nie są importowane.

Po zatwierdzeniu programu:
1. Sprawdzić w Awin, czy reklamodawca udostępnia Product Feed.
2. Dodać feed przez Awin Create-a-Feed do skonfigurowanej listy AWIN_FEED_LIST_URL.
3. Zweryfikować dostępność EAN/GTIN, MPN, marki, waluty, stanu magazynowego, linku i zdjęcia.
4. Uruchomić import, sprawdzić raport odrzuconych rekordów i testy.
5. Włączyć oferty do porównywarki dopiero wtedy, gdy są co najmniej dwie świeże oferty tego samego modelu od różnych sklepów.

Nie wolno umieszczać kluczy feedów, tokenów ani prywatnych adresów feedów w repozytorium lub kodzie frontendu.
