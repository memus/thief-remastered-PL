---
label: wayfinder:task
title: "Wdrożenie zatwierdzonych poprawek w plikach tekstowych"
parent: ../audyt-jezykowy-map.md
status: open
assignee:
blocked_by:
  - ./audit-04-plan-poprawek-i-konsultacja-niesnasek.md
mode: AFK
---

# Wdrożenie zatwierdzonych poprawek w plikach tekstowych

## Question

Wdrożyć wszystkie zatwierdzone zmiany z `roadmap/research/plan-poprawek-tekstowych.md` w warstwie tekstowej gry, zachowując niezmienniki repozytorium.

## Wymagania

- Zaktualizować `local/localization/loc_polish.txt` oraz `movies/*_pl.srt` / `movies/thief-ttm/*_pl.srt` (dla `.srt` obowiązkowo UTF-8 z BOM + CRLF), w tym zastąpić wszystkie wystąpienia `taffer` (i odmian) słowem `łacher` (jak w wydaniu Cenegi).
- Zaktualizować `dub_work/overrides/` w zakresie tekstu PL dla zmienionych linii (bez uruchamiania syntezy audio w tym tickecie).
- Zapisać dokładną listę zmienionych kluczy/plików WAV do późniejszej regeneracji w [Regeneracja zmienionych kwestii dubbingu w local/snd/](./audit-06-regeneracja-dubbingu-snd.md).
