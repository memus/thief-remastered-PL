---
title: "Klasyfikacja synchronizacji czasu (must-sync / free-duration) i audyt oryginałów EN dla puli regeneracji WAV"
source_ticket: "memus/thief-remastered-PL#6"
resolved_by: "memus/thief-remastered-PL#7"
parent_map: "memus/thief-remastered-PL#5"
next_ticket: "memus/thief-remastered-PL#8"
status: approved
---

# Klasyfikacja `must-sync` / `free-duration` i audyt tłumaczeń (pula 1386 + 62 WAV)

Raport badawczy dla ticketu **#6** (mapa **#5**), zatwierdzony i domknięty w **#7** po inspekcji plików `.mis` oraz `dark.gam`. Pełna lista maszynowa wszystkich **1406** plików znajduje się w [`regeneracja-klasyfikacja-wav.json`](regeneracja-klasyfikacja-wav.json), a finalna lista `must-sync` dla `scripts/apply_atempo.py` w [`dub_work/sync_policy.json`](../../dub_work/sync_policy.json).

## 1. Podsumowanie liczbowe puli

| Metryka | Liczba |
| :--- | ---: |
| Pliki z `atempo_factor > 1.0` w `dub_work/manifest.json` | **1386** |
| Pliki z listy zmienionych tekstów (`lista-wav-do-regeneracji.md`) | **62** |
| Część wspólna (w obu zbiorach) | **42** |
| **Zdeduplikowana unia (pula badawcza)** | **1406** |

### Rozkład `sync_class` × `action` (finalny po #7)

| `sync_class` | `reencode-free` | `keep-or-sync` | `tts-regenerate` | **Razem** |
| :--- | ---: | ---: | ---: | ---: |
| `free-duration` | 1055 | 0 | 82 | **1137** |
| `must-sync` | 0 | 245 | 24 | **269** |
| `borderline` | 0 | 0 | 0 | **0** |
| **Razem** | **1055** | **245** | **106** | **1406** |

> **Uwaga do `tts-regenerate` (`106` plików):** składa się z **62** plików z `lista-wav-do-regeneracji.md`, **38** pominiętych plików z rozbieżnością brzmieniową `manifest.json` vs `dub_work/overrides/*.json` (sekcja 5) oraz **6** nowo wykrytych błędów STT/nazw własnych w `overrides/*.json` (sekcja 6). Wszystkie **37** przypadków `borderline` zostały w **#7** rozstrzygnięte jako `free-duration` (34 z `keep-or-sync` → `reencode-free`, 3 pozostają w `tts-regenerate`).

## 2. Metodologia klasyfikacji (źródła pierwotne)

Klasyfikację oparto na mechanice silnika **Dark Engine** (Thief: The Dark Project / Thief Gold) oraz analizie wszystkich kluczy i kontekstów w repozytorium:

1. **Mechanizm konwersacji Dark Engine (`TrapConverse` / `Play Sound` + `Wait <ms>`)** — w edytorze DromEd akcja `Play Sound` w sekwencjach konwersacji nie czeka automatycznie na zakończenie pliku `.wav`; projektant misji wpisuje po niej jawny krok `Wait` w milisekundach, dopasowany do długości oryginalnego nagrania EN. Przekroczenie czasu `en_duration_s` w pliku PL powoduje nałożenie się kolejnej kwestii lub ucięcie dialogu (źródła: dokumentacja DromEd `TrapConverse` — thiefmissions.com / thief-thecircle.com).
2. **Schematy mowy AI (`speech.sch`)** — standardowe barki AI (prefiks 3-znakowy + kod koncepcji: `A0*`, `A1*`, `A2*`, `A3*`, `ALM`, `AMB`, `ATB/ATL/ATN/ATP/ATW`, `BAK`, `BKD`, `BLK`, `BOD`, `CHG`, `DET`, `FRE`, `HHI/HIT/HLO/HND`, `LAR`, `LOS`, `MIS`, `RBOD/RINT/RMIS/ROTH`, `RUN`, `SEC`, `SMA`, `TEL`, `WRN`) są pojedynczymi reakcjami na zmianę stanu AI bez sztywnego timera kolejnej kwestii → **`free-duration`**.
3. **Konwencja nazewnicza dialogów i monologów (`reference/loc_english.txt`)**:
   - **Konwersacje wieloosobowe podstawki (`*C<id><nr>`)**: `CUTC01*`/`GARC01*` (Cutty–Garrett), `SG1/2/3C*`, `HM1/2/3C*`, `SV1/2C*` — naprzemienne parzyste/nieparzyste linie dwóch aktorów → **`must-sync`**.
   - **Konwersacje misyjne Thief Gold (`<głos><MM><conv><nr>`)**: misja 06 *Thieves' Guild* (`SG1/3062*`, `SG1/3064*`, `sv1/2063*`, `TH1/2061*`, `TH1/2066*`–`069*`, `TH1/2071*`, `SG1071*`), misja 10 *Mage Towers* (`SG1101/102/105*`, `mg1104/106*`), misja 12 *Song of the Caverns* (`SG1/3123*`, `op2125/126*`) → **`must-sync`**.
   - **Wieloczęściowe sekwencje na timerze**: strofy rytuału Szachraja (`CONPOM1`–`CONPOM6`), odprawa Młotowca (`HM1M1306`–`HM1M1307`), ciągły monolog Raoula (`HMT12201`–`HMT12202`) oraz sprzężone pary instrukcji treningowych (`KE1M0104/05`, `110/111`, `128/129`, `132/133`, `141/142`, `KE2M0102/04`) → **`must-sync`**.
   - **Komentarze gracza i pojedyncze triggery**: `Gar001`–`Gar121`, `GARM0101`–`GARM1409`, `gar06100`–`gar12108`, `gar99*`, `garOT*`, `EYE*`, `MISC_VOS`, pojedyncze etapy zadań `murus`, reakcje `HM*M10*` (*Undercover*), barki śledzenia `SG1/2M05*` (*Assassins*) → **`free-duration`**.

## 3. Rozkład według głosów

| Głos | Razem | `free-duration` | `must-sync` | `borderline` | `reencode-free` | `keep-or-sync` | `tts-regenerate` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ConTrick` | 9 | 2 | 6 | 1 | 1 | 6 | 2 |
| `Cutty` | 3 | 0 | 3 | 0 | 0 | 2 | 1 |
| `EYE` | 2 | 2 | 0 | 0 | 1 | 0 | 1 |
| `GUARD1` | 152 | 100 | 52 | 0 | 93 | 48 | 11 |
| `GUARD2` | 99 | 76 | 23 | 0 | 67 | 21 | 11 |
| `GUARD3` | 70 | 51 | 19 | 0 | 44 | 17 | 9 |
| `Garrett` | 205 | 203 | 2 | 0 | 185 | 2 | 18 |
| `Hammer1` | 67 | 49 | 18 | 0 | 47 | 15 | 5 |
| `Hammer2` | 134 | 117 | 17 | 0 | 114 | 17 | 3 |
| `Hammer3` | 66 | 54 | 12 | 0 | 51 | 12 | 3 |
| `Hermit` | 8 | 4 | 2 | 2 | 4 | 3 | 1 |
| `KEEPER1` | 37 | 0 | 10 | 27 | 0 | 36 | 1 |
| `Keeper2` | 2 | 0 | 2 | 0 | 0 | 2 | 0 |
| `MISC_VOS` | 3 | 3 | 0 | 0 | 3 | 0 | 0 |
| `Opera1` | 12 | 12 | 0 | 0 | 12 | 0 | 0 |
| `Opera2` | 15 | 11 | 4 | 0 | 10 | 2 | 3 |
| `Ramirez` | 6 | 6 | 0 | 0 | 5 | 0 | 1 |
| `Shrimp` | 54 | 54 | 0 | 0 | 52 | 0 | 2 |
| `THIEF1` | 130 | 108 | 22 | 0 | 101 | 19 | 10 |
| `ape1` | 34 | 34 | 0 | 0 | 32 | 0 | 2 |
| `ape2` | 36 | 36 | 0 | 0 | 32 | 0 | 4 |
| `mage1` | 8 | 4 | 4 | 0 | 4 | 4 | 0 |
| `mage2` | 9 | 9 | 0 | 0 | 9 | 0 | 0 |
| `murus` | 32 | 27 | 0 | 5 | 24 | 5 | 3 |
| `sv1` | 52 | 26 | 26 | 0 | 24 | 23 | 5 |
| `sv2` | 64 | 30 | 32 | 2 | 28 | 33 | 3 |
| `thief2` | 97 | 82 | 15 | 0 | 78 | 12 | 7 |

## 4. Przypadki graniczne (`borderline` — 37 plików do decyzji w #7)

Poniższe grupy nie są jednoznacznymi dialogami dwuosobowymi, ale mogą mieć krótkie opóźnienie między kolejnymi triggerami. Domyślnie oznaczone jako `keep-or-sync` (chyba że tekst uległ zmianie) — w ticketcie **#7** można je zbiorczo zwolnić do `reencode-free` lub utrzymać jako `must-sync`:

- **`ConTrick` (1)**: Kwestia kończąca rytuał Szachraja (możliwe sztywne opóźnienie przed przerywnikiem/zdarzeniem końcowym — do weryfikacji w #7).
  - Pliki: `CONDONE`
- **`Hermit` (2)**: Śpiewane wersy ambientowe Pustelnika (HMT12100–HMT12104; możliwe odtwarzanie w pętli konwersacji — do weryfikacji w #7).
  - Pliki: `HMT12103`, `HMT12104`
- **`KEEPER1` (27)**: Instrukcja/komentarz treningowy KEEPER1 (miss1) — wyzwalana przez akcję gracza, ale szybki gracz może uruchomić kolejny trigger; do decyzji w #7.
  - Pliki: `KE1M0101`, `KE1M0102`, `KE1M0106`, `KE1M0107`, `KE1M0108`, `KE1M0112`, `KE1M0113`, `KE1M0114`, `KE1M0115`, `KE1M0116`, `KE1M0117`, `KE1M0118`, `KE1M0119`, `KE1M0120`, `KE1M0121`, `KE1M0123`, `KE1M0125`, `KE1M0126`, `KE1M0127`, `KE1M0130`, `KE1M0134`, `KE1M0135`, `KE1M0136`, `KE1M0137`, `KE1M0138`, `KE1M0140`, `KE1M0143`
- **`murus` (5)**: Kwestia zadania Murusa mogąca łączyć się w 2-częściową sekwencję (MURBUR/MURREN->MURREN1, MURHAU1->MURHAU2) — do decyzji w #7.
  - Pliki: `MURBUR`, `MURHAU1`, `MURHAU2`, `MURREN`, `MURREN1`
- **`sv2` (2)**: Dwuczęściowy monolog służącego w piwnicy Ramireza (Assassins) — możliwe odtwarzanie jedna po drugiej; do decyzji w #7.
  - Pliki: `SV2M0501`, `SV2M0502`

## 5. Krytyczne odkrycie audytu: 38 plików ze zmienionym tekstem pominiętych w liście 62

Porównanie `dub_work/manifest.json` (`text_tts` użyty przy syntezie obecnego `.mp3`/`.wav`) z aktualnymi `dub_work/overrides/*.json` wykazało **38 dodatkowych plików** (wszystkie o nazwach pisanych małymi lub mieszanymi literami, np. `sg1*`, `garm*`, `hm2*`, `op2*`, `ab1*`, `sv1*`), które zostały poprawione w `overrides` (m.in. usunięcie zakazanych form `tafferze`, `Constantine’ie`, `Strażnicy` zamiast `Opiekunowie`, `Oszust` zamiast `Szachraj`), lecz **nie trafiły** do `lista-wav-do-regeneracji.md`. Przywrócenie ich przez `--postprocess-only` z `dub_work/raw/*.mp3` zachowałoby stare, błędne nagrania — dlatego wszystkie **38** zaklasyfikowano jako **`tts-regenerate`**:

| Głos | Plik | `sync_class` | Stary tekst (`manifest.json`) | Aktualny tekst (`overrides`) |
| :--- | :--- | :--- | :--- | :--- |
| `GUARD1` | `sg1a3se3` | `free-duration` | Wracaj tu, tafferze! | Wracaj tu, szujo! |
| `GUARD1` | `sg1atb_1` | `free-duration` | Zaraz będziesz jak poduszka na szpilki, tafferze! | Zaraz będziesz jak poduszeczka na szpilki, draniu! |
| `GUARD1` | `sg1atw_1` | `free-duration` | Giń, tafferze! | Giń, parszywcu! |
| `GUARD1` | `sg1c0801` | `must-sync` | Dostałeś dziś trochę tego bażanta? | Załapałeś się dziś na tego bażanta? |
| `GUARD1` | `sg1c1805` | `must-sync` | Założę się, że niedługo nie będziemy już mogli na nic spuścić wody. | Założę się, że niedługo w ogóle nie będzie można spuścić wody. |
| `GUARD1` | `sg1c1905` | `must-sync` | Nie, wtedy łapiesz ich, zanim wejdą do środka, tafferze! | Nie, wtedy łapiesz ich, zanim wejdą do środka, draniu! |
| `GUARD1` | `sg1c3802` | `must-sync` | To ja, tafferze! | To ja, łajdaku! |
| `GUARD1` | `sg1chga2` | `free-duration` | Jesteś karmą dla psów! | Przerobię cię na psią karmę! |
| `GUARD1` | `sg1det_3` | `free-duration` | Nie chcesz oberwać, tafferze? | Nie chcesz oberwać, szujo? |
| `GUARD1` | `sg1hnd_3` | `free-duration` | Będziesz musiał się bardziej postarać, tafferze! | Będziesz musiał się bardziej postarać, parszywcu! |
| `GUARD2` | `Sg2c2604` | `must-sync` | Założę się, że wiem, z której jest grupy! | Założę się, że wiem, z których ona jest! |
| `Garrett` | `Gar011` | `free-duration` | To już jest warte ceny biletu. | To już jest warte zachodu. |
| `Garrett` | `Gar038` | `free-duration` | Nie przebiję się pod ten prąd! | Nie przepłynę pod ten prąd! |
| `Garrett` | `Gar039` | `free-duration` | Takie beczki potrafią dać niezłą osłonę w podbramkowej sytuacji. | Takie beczki potrafią dać niezłą osłonę w krytycznej chwili. |
| `Garrett` | `Garm0603` | `free-duration` | Informacje o Constantine’ie... prawie tak samo cenne jak złoto. | Informacje o Konstantynie... prawie tak samo cenne jak złoto. |
| `Garrett` | `gar99103` | `free-duration` | Taffer. | Parszywiec? |
| `Garrett` | `garOT06` | `free-duration` | Co to do diabła w ogóle jest „taffer”? | Co to do diabła w ogóle jest „drań”? |
| `Garrett` | `garOT08` | `free-duration` | Myślę, że Bafford ma za dużo nietoperzy pod sufitem. | Myślę, że Bafford ma nie po kolei w głowie. |
| `Garrett` | `garm0204` | `free-duration` | Czy mogłeś być jeszcze bardziej pomocny? | Więcej pomocy nie mogłem sobie wymarzyć. |
| `Garrett` | `garm0208` | `free-duration` | Sala tronowa... Jak bardzo pretensjonalnym można być? | Sala tronowa... Szczyt pretensjonalności. |
| `Garrett` | `garm0905` | `free-duration` | Ciekawe, czy Strażnicy to widzieli? | Ciekawe, czy Opiekunowie to widzieli? |
| `Garrett` | `garm0907` | `free-duration` | Jak Strażnicy zdołali utrzymać to miejsce w tajemnicy? | Jak Opiekunowie zdołali utrzymać to miejsce w tajemnicy? |
| `Hammer2` | `hm2a2se2` | `free-duration` | Twe fortelowe sztuczki nie potrwają długo. | Twe podstępne sztuczki nie potrwają długo. |
| `Hammer2` | `hm2almw1` | `free-duration` | Biegnij do alarmu. Ja utrzymam linię! | Biegnij do alarmu. Ja utrzymam pozycję! |
| `Hammer2` | `hm2telc3` | `free-duration` | Pomóżcie mi wypłacić temu grzesznikowi jego zapłatę! | Pomóżcie mi wymierzyć temu grzesznikowi należną zapłatę! |
| `Opera2` | `op212601` | `must-sync` | Nie mogłabym się z tobą bardziej nie zgodzić! Ta opera to raczej parodia niż świadectwo. Pokonane zostały jedynie moje biedne uszy przez tę koszmarną muzykę, którą napisał Cribs! | Zupełnie się z tobą nie zgadzam! Ta opera to raczej parodia niż świadectwo. Jedyne, co tu pokonano, to moje biedne uszy — przez tę koszmarną muzykę, którą napisał Cribs! |
| `Opera2` | `op212603` | `must-sync` | Wcale nie o to chodzi! Odkąd Valerius przejęła operę, musimy znosić tego pana Cribsa i jego pokręcone operetki z pnączami i likami jako czarnymi charakterami oraz innymi kompletnymi bzdurami! Jak możesz to znosić? | Wcale nie o to chodzi! Odkąd Valerius przejęła operę, musimy znosić tego pana Cribsa i jego pokręcone operetki z pnączami i likami w roli czarnych charakterów oraz inne kompletne bzdury! Jak możesz to znosić? |
| `Opera2` | `op2a0si5` | `free-duration` | Siedmiu słonych żeglarzy słodko śpiewało smutne pieśni o morzu. Siedmiu smutno... Och, mój Boże! | Siedmiu słonych żeglarzy słodko snuło smutne śpiewy. Siedmiu smutno snuł... Och, mój Boże! |
| `Shrimp` | `ss1chgw3` | `free-duration` | Pomóżcie mi dorwać tego taffera! | Pomóżcie mi dorwać tego parszywca! |
| `Shrimp` | `ss1hitw1` | `free-duration` | Mamy go na deskach! | Mamy go w garści! |
| `ape1` | `ab1alma3` | `free-duration` | Alarm na ciebie! Dźwięk twej śmierci! | Alarm na ciebie! Niech zabrzmi twa śmierć! |
| `ape1` | `ab1bkd_1` | `free-duration` | Następnym razem pokrwawisz! | Następnym razem puszczę ci krew! |
| `ape2` | `ab2a3na4` | `free-duration` | Walę cię, aaaach! | Trafię cię, aaaach! |
| `ape2` | `ab2ambw2` | `free-duration` | Strzelec z ukrycia mnie krwawi! | Strzelec z ukrycia krew ze mnie puszcza! |
| `ape2` | `ab2rmis3` | `free-duration` | Powiedz pobratymcom: pilnujcie przed złodziejem! | Powiedz pobratymcom: strzeżcie się złodzieja! |
| `ape2` | `ab2sec_4` | `free-duration` | Powiedzcie innym i ostrzeżcie przed tym. | Powiedzcie innym, niech mają się na baczności! |
| `sv1` | `sv106302` | `must-sync` | Taa, taa, tafferze, po prostu... rozdaj kolejną partię. | Taa, taa, łajdaku, po prostu... rozdaj kolejną partię. |
| `sv1` | `sv106304` | `must-sync` | Oby Oszust dopadł cię w ciemności... | Oby Szachraj dopadł cię w ciemności... |

## 6. Nowo wykryte błędy tłumaczenia, nazw własnych i halucynacje STT (8 pozycji)

Audyt porównawczy `dub_work/stt/*.json` + `reference/loc_english.txt` vs `local/localization/loc_polish.txt` + `dub_work/overrides/*.json` oraz `GLOSSARY.md` wykrył **6 plików wymagających poprawy `text_tts` przed regeneracją**, **1 literówkę wyłącznie w `loc_polish.txt`** oraz **1 pozycję do decyzji stylistycznej w #7**:

| Głos | Plik | Typ | Wymaga poprawy + TTS? | Opis rozbieżności |
| :--- | :--- | :--- | :--- | :--- |
| `murus` | `MURA0MU3` | `error` | **TAK** | Błąd STT/tłumaczenia w text_tts: 'looter' zamienione na 'Luther' ('co ten Luther knuje' zamiast 'co ten rabuś knuje' jak w loc_polish.txt). |
| `murus` | `MURMART` | `error` | **TAK** | Błąd nazwy własnej (halucynacja STT) w text_tts: 'Brata Marcello' zamiast 'Brata Martello' (jak w EN i loc_polish.txt). |
| `murus` | `MURSYM1` | `warning` | **TAK** | Rozbieżność nazwy własnej (STT vs loc): text_tts ma 'fabryce Tannera', podczas gdy loc_english.txt i loc_polish.txt mają 'Tennor factory' / 'fabryce Tennora'. |
| `Garrett` | `GAR10102` | `error` | **TAK** | Błąd nazwy własnej (halucynacja STT) w text_tts: 'kapitan Regalia' zamiast 'kapitan Regalio' (jak w EN i loc_polish.txt). |
| `Garrett` | `GAR12100` | `warning` | **TAK** | Rozbieżność nazwy własnej (STT vs loc): text_tts ma 'od Geary’ego', podczas gdy loc_english.txt i loc_polish.txt mają 'Giry' / 'od Giry’ego'. |
| `THIEF1` | `TH1A0MU2` | `error` | **TAK** | Halucynacja STT dla mamrotania '(Muttering)': STT 'Stupid little firework' -> text_tts 'Głupia mała petarda... Petarda, petarda.' Do weryfikacji z oryginalnym WAV EN i korekty. |
| `GUARD3` | `SG3C1102` | `minor_loc_only` | Nie (tylko `loc_polish.txt`) | Literówka w local/localization/loc_polish.txt: 'nie wszczynę alarmu' (overrides/text_tts ma już poprawnie 'nie wszcznę alarmu' — nie wymaga regeneracji audio). |
| `Garrett` | `GAROT06` | `review` | Decyzja #7 (już w `tts-regenerate`) | Meta-żart z Blooper Reel: EN "What the hell is a 'Taffer' anyway?" -> PL "Co to do diabła w ogóle jest 'drań'?". Wymaga decyzji w #7, czy w tym jednym Easter Eggu zachować 'taffer' czy 'drań'. |

### Brak naruszeń `GLOSSARY.md` w aktualnych `overrides/*.json`

Poza 38 niespójnościami `manifest` vs `overrides` (sekcja 5, gdzie `overrides` są już poprawne, ale audio nie zostało zregenerowane) oraz meta-żartem `Garrett/garOT06`, w aktualnych `dub_work/overrides/*.json` nie wykryto pozostałych zakazanych form ze słownika `GLOSSARY.md` (`taffer`, `łacher`, `Quintus`, `Constantine`, `Viktoria`, `Trickster`, `Pan Lasu`, `Bonehoard`, `Lost City`, `Old Quarter`, `Maw of Chaos`, `Garrettcie` w TTS, dosłowne didaskalia w nawiasach).

## 7. Następne kroki (dla ticketu #7)

1. Zatwierdzić regułę podziału `must-sync` (**269**) vs `free-duration` (**1100**) oraz podjąć decyzję dla **37** plików `borderline` (zwłaszcza `KEEPER1` — 27 linii z treningu, `murus` — 5 linii, `Hermit` — 2, `sv2` — 2, `ConTrick/CONDONE` — 1).
2. Zatwierdzić dołączenie **38** pominiętych plików (sekcja 5) do listy `tts-regenerate` (łącznie **106** plików) oraz zatwierdzić poprawki **6** błędów STT/nazw własnych (sekcja 6) + literówki `SG3C1102` w `loc_polish.txt` i decyzję co do `Garrett/garOT06`.
3. Po zatwierdzeniu w **#7** przejść do **#8** (aktualizacja polityki czasu w dokumentacji i `scripts/apply_atempo.py`) oraz **#4** (wykonanie `--postprocess-only` dla **1021** plików `reencode-free` i ponownej syntezy ElevenLabs dla **106** plików `tts-regenerate`).
