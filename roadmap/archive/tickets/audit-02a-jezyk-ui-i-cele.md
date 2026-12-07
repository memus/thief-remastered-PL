---
label: wayfinder:research
title: "Audyt językowy cz. 1: UI, cele misji, nazwy i opisy przedmiotów"
parent: ../audyt-jezykowy-map.md
status: closed
assignee:
blocked_by: []
mode: AFK
---

# Audyt językowy cz. 1: UI, cele misji, nazwy i opisy przedmiotów

## Question

Jakie zwroty, idiomy, kalki z języka angielskiego lub nieścisłości kontekstowe w sekcjach UI, celów misji oraz nazw/opisów przedmiotów w [loc_polish.txt](../../local/localization/loc_polish.txt) brzmią nienaturalnie po polsku albo mają inny sens za granicą niż w Polsce?

## Zakres pliku

- `local/localization/loc_polish.txt`:
  - linie 1–1218 (`[rmlui/*]` oraz `[intrface/*]`),
  - linie 2104–3046 (`[intrface/automap..simmenu]`, `[intrface/miss1..18/goals]`, `[strings/*]`),
  - linie 7343–7412 (`[intrface/miss21..24/goals]`, `[campaigninfo]`).
- Porównanie z oryginałem w [loc_english.txt](../../reference/loc_english.txt) i zasadami w [GLOSSARY.md](../../GLOSSARY.md).

## Wymagania

- Nie edytować `loc_polish.txt`.
- Zapisać listę znalezisk (klucz / numer linii, tekst EN, obecny tekst PL, problem, proponowana poprawka + krótka argumentacja) w `roadmap/research/jezyk-ui-i-cele.md`.
