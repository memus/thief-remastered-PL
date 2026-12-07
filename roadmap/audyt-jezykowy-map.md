---
label: wayfinder:map
title: Audyt językowy i terminologiczny spolszczenia Thief Remastered
status: open
---

# Audyt językowy i terminologiczny spolszczenia Thief Remastered

## Destination

Zatwierdzony i zaktualizowany słownik terminologii ([GLOSSARY.md](../GLOSSARY.md)) po porównaniu z oficjalnymi polskimi wydaniami pudełkowymi *Thief*, uzgodniony z użytkownikiem plan poprawek językowych (eliminacja kalek, nienaturalnych idiomów i niezrozumiałych odniesień kulturowych) oraz wdrożenie tych poprawek w plikach tekstowych (`local/localization/loc_polish.txt`, `movies/*_pl.srt`, `movies/thief-ttm/*_pl.srt`), z osobnym ticketem odroczonym na regenerację zmienionych kwestii audio w `local/snd/`.

## Notes

- **Domena**: lokalizacja *Thief: The Dark Project Remastered* (tekst gry, napisy `.SUB`, księgi, UI, napisy filmowe `.srt`).
- **Skille wymagane przy ticketach HITL**: `grill-me` (`grilling`) oraz `domain-modeling` — każda zmiana nazwy własnej, terminu lub niejednoznaczna poprawka stylistyczna musi zostać skonsultowana z użytkownikiem wraz z rekomendacją agenta.
- **Kolejność prac**:
  1. Równoległy research: porównanie nazw z oficjalnymi polskimi wydaniami pudełkowymi + przegląd językowy podzielony na niezależne fragmenty.
  2. Konsultacje `grill-me` → aktualizacja `GLOSSARY.md` → finalny plan poprawek.
  3. Wdrożenie poprawek wyłącznie w warstwie tekstowej.
  4. Osobny ticket na później: regeneracja zmienionych kwestii dubbingowych w `local/snd/`.
- **Powiązana mapa projektu**: [Mapa spolszczenia Thief Remastered](./map.md).

## Decisions so far

- [Weryfikacja nazw własnych z oficjalnych polskich wydań pudełkowych Thief](./tickets/audit-01-research-oficjalne-tlumaczenie.md): Zestawiono `GLOSSARY.md` z wydaniami Cenega (*Thief Antologia* / *Deadly Shadows*), GOL i Wiki PL w [oficjalne-tlumaczenie-pl.md](./research/oficjalne-tlumaczenie-pl.md); główne punkty sporne to *Oszust vs Szachraj*, *Blackjack vs Pałka*, *Młotowcy vs Młotodzierżcy* oraz spolszczanie imion i lokacji.
- [Audyt językowy cz. 1: UI, cele misji, nazwy i opisy przedmiotów](./tickets/audit-02a-jezyk-ui-i-cele.md): Wykryto 20 pozycji (3 wysokiej wagi: *Kulturysta*, *Gorąca wskazówka*, *Kanister*) w [jezyk-ui-i-cele.md](./research/jezyk-ui-i-cele.md).
- [Audyt językowy cz. 2: Księgi, notatki i listy ([books/*])](./tickets/audit-02b-jezyk-ksiegi.md): Zebrano kalki, błędy sensu (*WODA PIĘTY*, *Sługę* zamiast *Służbę*, *quotes*) i uwagi stylistyczne w [jezyk-ksiegi.md](./research/jezyk-ksiegi.md).
- [Audyt językowy cz. 3: Dialogi i napisy ([subtitles], cz. 1)](./tickets/audit-02c-jezyk-dialogi-cz1.md): Zebrano błędy znaczeniowe, kalki idiomów i wpływ na dubbing WAV w [jezyk-dialogi-cz1.md](./research/jezyk-dialogi-cz1.md).
- [Audyt językowy cz. 4: Dialogi i napisy ([subtitles], cz. 2)](./tickets/audit-02d-jezyk-dialogi-cz2.md): Wykryto 31 pozycji (17 z wpływem na istniejące WAV) w [jezyk-dialogi-cz2.md](./research/jezyk-dialogi-cz2.md).
- [Audyt językowy cz. 5: Napisy do przerywników filmowych (movies/*_pl.srt)](./tickets/audit-02e-jezyk-napisy-filmowe.md): Zebrano kalki składniowe i wątpliwości z 27 plików `.srt` w [jezyk-napisy-filmowe.md](./research/jezyk-napisy-filmowe.md).
- [Konsultacja i zatwierdzenie GLOSSARY.md oraz nazw własnych (grill-me)](./tickets/audit-03-konsultacja-glossary-i-nazw.md): Zatwierdzono zmiany w [GLOSSARY.md](../GLOSSARY.md): `Szachraj` (zamiast `Oszust`), `Konstantyn`, `Wiktoria`, `Kwintus` / `Róg Kwintusa`, `burrick / burricki`, `łacher` (zamiast `taffer`, jak w wydaniu Cenegi) oraz doprecyzowanie `Mistrz Budowniczy`; bez zmian zostają `Blackjack`, `Młotowcy`, `Cutty`, `Cragscleft`, `Dayport`, `Kościany Skarbiec`.

## Not yet specified

- Dokładna lista konkretnych plików `.WAV` w `local/snd/`, które będą wymagały ponownej syntezy TTS po wdrożeniu poprawek tekstowych (wyłoni się po zamknięciu ticketu wdrożeniowego).

## Out of scope

- Bezpośrednia regeneracja plików `.WAV` w trakcie audytu tekstowego (odroczona do osobnego ticketu po zatwierdzeniu i wdrożeniu tekstu).
- Edycja oryginalnych archiwów `base.kpf` i `thief.kpf`.
