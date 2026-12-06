---
label: wayfinder:task
title: "Regeneracja zmienionych kwestii dubbingu w local/snd/ (później)"
parent: ../audyt-jezykowy-map.md
status: open
assignee:
blocked_by:
  - ./audit-05-wdrozenie-poprawek-tekstowych.md
mode: AFK
---

# Regeneracja zmienionych kwestii dubbingu w local/snd/ (później)

## Question

Które pliki `.WAV` w `local/snd/<Głos>/Polish/` zmieniły tekst w wyniku audytu i wymagają ponownej syntezy TTS oraz wyrównania czasu trwania?

## Wymagania

- Wykorzystać listę zmienionych linii przekazaną z [Wdrożenie zatwierdzonych poprawek w plikach tekstowych](./audit-05-wdrozenie-poprawek-tekstowych.md).
- Dla zmienionych kwestii usunąć stare surowe `.mp3` z `dub_work/raw/`, wygenerować nowe audio przez `scripts/dub_voices.py` (z zachowaniem fonetyki z `GLOSSARY.md`, np. *„Garecie”*) i zweryfikować limit `duration_pl <= duration_en` (`scripts/apply_atempo.py`).
- Nie ruszać oryginalnych archiwów `base.kpf` i `thief.kpf`.
