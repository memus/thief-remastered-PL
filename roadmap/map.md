---
label: roadmap:map
title: Mapa spolszczenia Thief Remastered
status: open
---

# Mapa spolszczenia Thief Remastered

## Destination

Działające, czyste spolszczenie (katalog `local/` + flaga uruchomieniowa `-local`) dodające język „Polski” (`id = "pl"`) oraz polski dubbing głosowy `.wav` (nadpisywany w `local/snd/`) do *Thief: The Dark Project Remastered* bez modyfikowania oryginalnych archiwów `base.kpf` i `thief.kpf` — ze zweryfikowanym działaniem w silniku KEX, spójnym słownikiem terminologii (`GLOSSARY.md`) oraz pipeline'em dubbingu WAV (`scripts/dub_voices.py` + `scripts/apply_atempo.py`).

## Notes

- **Domena**: lokalizacja gry *Thief: The Dark Project Remastered* (silnik KEX, Nightdive Studios).
- **Stan prac**: wersja **v1.0** (tekst, czcionki, napisy `.srt` i dubbing podstawki + Thief Gold `D1`–`D6`) została ukończona. Pozostały zakres na **v1.1** to dubbing dodatku *The Tarnished Mirror* w [Dubbing v1.1: The Tarnished Mirror (thief-ttm)](./tickets/v1.1-dubbing-thief-ttm.md).
- **Źródło tekstów gry**: `localization/loc_english.txt` wewnątrz `base.kpf` (~7413 linii; obejmuje UI, książki, przedmioty, cele i napisy dialogowe `.SUB`).
- **Źródło audio głosów**: `thief.kpf` (`snd/<Głos>/English/*.wav`) oraz `fms/thief-ttm.kpf` (`snd/<Głos>/*.wav` — ~1388 plików WAV mowy NPC i Garretta).
- **Selektywna synchronizacja czasu trwania WAV (`must-sync` vs `free-duration`)**: wymóg `duration_pl <= duration_en` obowiązuje wyłącznie dla kwestii oznaczonych jako `must-sync` w `dub_work/sync_policy.json` (konwersacje i sekwencje skryptowane, gdzie kolejny plik audio uruchamiany jest bezpośrednio po zakończeniu bieżącego). Pozostałe kwestie (`free-duration`) zachowują naturalne tempo bez przyspieszania.

## Decisions so far

- **Słownik i styl**: Kanon nazw i stylów frakcji utrzymywany w [GLOSSARY.md](../GLOSSARY.md) (Młotowcy/Strażnicy/Poganie, Budowniczy/Oszust, oryginalne imiona i gatunki potworów z polską odmianą, blackjack, fonetyka *„Garecie”* dla TTS).
- **Mechanizm ładowania w KEX**: Nakładka `local/localization/loc_polish.txt` + parametr uruchomieniowy `-local` (bez modyfikacji `base.kpf` i `thief.kpf`).
- **Czcionki ksiąg**: 7 definicji VFONT `local/books/<styl>/pl/TEXTFONT.FON` ze wbudowanymi czcionkami `Quintessential-Regular.ttf` (`size=15`) i `FuzzyBubbles-Bold.ttf` (`size=17`).
- **Napisy filmowe `.srt`**: 27 plików `movies/*_pl.srt` i `movies/thief-ttm/*_pl.srt` w UTF-8 z BOM + CRLF.
- **Synchronizacja po patchach**: 3-way diff z bazowym `reference/loc_english.txt` przez `scripts/sync_loc.py`.
- **Pipeline dubbingu WAV**: `local/menu/options_game.rml` + `$voiceLanguagePolish` (`snd_voice_language = "polish"`), `local/snd/<Głos>/Polish/*.WAV` (`pcm_s16le`, 16-bit, `22050 Hz`, `mono`); klonowanie z `mods/t1rsfx.kpf`, STT `scribe_v1` (`dub_work/stt/`), merge z `loc_polish.txt` (`dub_work/overrides/`), TTS `eleven_v4` / `eleven_v4_turbo` oraz selektywne wyrównanie czasów `scripts/apply_atempo.py` na podstawie `dub_work/sync_policy.json`.

## Not yet specified

- Ewentualny polski dubbing ścieżek audio filmów przerywnikowych (`movies/*.ogv` / `.mp4`).

## Out of scope

- Graficzna edycja tekstur map misji z wrysowanymi nazwami pomieszczeń.
- Bezpośrednie modyfikowanie oryginalnego archiwum `base.kpf` — spolszczenie żyje wyłącznie jako nakładkowy katalog `local/` (ładowany przez `-local`).
- Tłumaczenie opisów eksponatów w Vault (`t1vault.kpf`) — poza zakresem `loc_polish.txt` (tłumaczymy jedynie etykiety interfejsu w `[rmlui/vault]`).
