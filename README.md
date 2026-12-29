# Thief: The Dark Project Remastered — Polskie Spolszczenie i Dubbing

Nieoficjalne polskie tłumaczenie oraz dubbing do gry **Thief: The Dark Project Remastered** (silnik KEX).

Mod działa całkowicie bezinwazyjnie za pomocą parametru uruchomieniowego `-local` — **nie modyfikuje oryginalnych plików gry** (`base.kpf`, `thief.kpf`).

---

## Pobieranie (Paczki v1.2.3 / dubbing v1.6)

Projekt jest podzielony na **dwie niezależne paczki** dostępne w ramach wydania [`v1.2.3`](https://github.com/memus/thief-remastered-PL/releases/tag/v1.2.3), dzięki czemu możesz zainstalować samo spolszczenie tekstowe albo połączyć je z polskim dubbingiem:

1. **Spolszczenie tekstowe i napisy (`thief_remastered_pl_v1.2.3.zip`)**
   - Link do pobrania: [pobierz](https://github.com/memus/thief-remastered-PL/releases/download/v1.2.3/thief_remastered_pl_v1.2.3.zip)
   - Zawiera: pełne tłumaczenie interfejsu, ksiąg, celów misji, napisów dialogowych oraz napisów do przerywników filmowych.

2. **Polski dubbing AI (`thief_remastered_pl_dubbing_v1.6.zip`)** *(opcjonalnie, zalecana wcześniejsza instalacja paczki tekstowej)*
   - Link do pobrania: [pobierz](https://github.com/memus/thief-remastered-PL/releases/download/v1.2.3/thief_remastered_pl_dubbing_v1.6.zip)
   - Zawiera: polskie kwestie mówione w formacie WAV (PCM 16-bit, 22050 Hz, mono).

> [!NOTE]
> **Dubbing został wykonany przy użyciu AI (ElevenLabs)** i wciąż może wymagać poprawek w poszczególnych kwestiach (m.in. intonacji, akcentu czy wymowy niektórych nazw własnych). Paczka dubbingowa `dubbing-v1.6` jest w pełni kompatybilna z paczką tekstową `v1.2.3`.

> [!IMPORTANT]
> **Stan prac nad dodatkiem *The Tarnished Mirror* (`thief-ttm`):**
> Tekst, interfejs, księgi oraz napisy do dialogów i przerywników filmowych dla dodatku *The Tarnished Mirror* są **w pełni przetłumaczone** i znajdują się w paczce tekstowej `v1.2.3`.
> **Brakuje jeszcze dubbingu audio dla *The Tarnished Mirror*** — kwestie mówione do tego dodatku są planowane w kolejnej aktualizacji paczki dubbingowej.

---

## Co zostało przetłumaczone?

### Paczka 1: Tekst i napisy
- **Interfejs, księgi, cele misji i napisy dialogowe (`.SUB`)** — `local/localization/loc_polish.txt` dla kampanii głównej oraz dodatku *The Tarnished Mirror*.
- **Czcionki ksiąg i zwojów** — `local/books/*/pl/TEXTFONT.FON` (7 zestawów czcionek z pełną obsługą polskich znaków diakrytycznych).
- **Napisy do przerywników filmowych (`.srt`)**:
  - `movies/*_pl.srt` — 21 plików dla kampanii głównej,
  - `movies/thief-ttm/*_pl.srt` — 6 plików dla dodatku *The Tarnished Mirror*.

### Paczka 2: Polski dubbing (v1.6)
- **27 zestawów głosów** (`local/snd/<Głos>/Polish/*.wav`) z podstawowej kampanii *Thief: The Dark Project* oraz misji *Thief Gold* (m.in. Garrett, postacie fabularne, Straż, Młotowcy, Poganie, Złodzieje, Służba, Magowie, Goście Opery, Pustelnik).
- Dźwięki niewerbalne, śpiew operowy oraz głosy istot nieludzkich pozostają w oryginalnej angielskiej wersji językowej.
- **Co poprawiono w `dubbing-v1.6` ([#35](https://github.com/memus/thief-remastered-PL/issues/35)):**
  - Pełny przegląd odsłuchowy i korekta brzmienia, wymowy oraz intonacji dla **Magów** (`mage1` — 96 plików, `mage2` — 102 pliki; nowy profil FX `mage_cCc_tight_shorter` oraz uzupełnienie 11 kwestii konwersacyjnych w `sync_policy.json`).
  - Pełne odświeżenie **Ducha Brata Murusa** (`murus` — 35 plików; nowy profil FX `murus_cCc_crypt_light` bez chorusa z wyraźnym `c→C→c`, zamknięcie wcześniej oflagowanych kwestii).
  - Przebudowa 3 kwestii specjalnych w **`MISC_VOS`** (`Gh1gold.wav` — nowy głos `Gh1gold_PL_DryBaritone` i silnik `cinematic_dark_chamber_v1` `v3_deep_stone_hall`, `Fac001.wav` — `v1_cCc_crypt_clear` z demonicznym sub-growlem, `Hh1m0401.wav` — `v2_balanced`). Pliki `STATUEM*` i `Renthank.wav` pozostają bez zmian.
  - Punktowe poprawki w pozostałych głosach: `GUARD3` (16), `GUARD2` (10), `GUARD1` (8), `Garrett` (5), `THIEF1` (3), `Hammer2` (3), `Hammer1` (2), `sv1` (2), `thief2` (2), `Opera1` (1), `KEEPER1` (1), `Cutty` (1), `ape1` (1), `ape2` (1).
- **Co poprawiono w `dubbing-v1.5` ([#34](https://github.com/memus/thief-remastered-PL/issues/34)):**
  - Pełny przegląd odsłuchowy i korekta brzmienia, wymowy oraz intonacji dla **Gości Opery** (`Opera1`, `Opera2` — nowy głos dla `Opera1`, pogłos `cave_v2`, śpiew operowy pozostawiony w oryginale), **Opiekunów** (`KEEPER1`, `Keeper2`) oraz **Służby** (`sv1`, `sv2` — pogłos `cave_v2` dla `sv1`).
  - Uzupełniono dyskretny pogłos `cave_v2` w części kwestii `Hammer1` i `Hammer2` oraz ujednolicono wymowę *Shalebridge* → **„Szejlbridż”**.
- **Co poprawiono w `dubbing-v1.4.1`:**
  - Naturalniejsze tempo dialogów (`max(EN, DE, FR)`) dla **34** wcześniej przyspieszonych kwestii (`GUARD1`, `GUARD2`, `GUARD3`, `Hammer1`, `Hammer2`).
  - Poprawki wymowy i kwestii w `GUARD1` (`SG106400.WAV`, `SG106402.WAV`), `Hammer1` (`HM1C0601.WAV`) oraz 9 kwestii konwersacyjnych `THIEF1` (m.in. `TH106702.WAV`, `TH106806.WAV`).
- **Co poprawiono w `dubbing-v1.4`:**
  - Pełny przegląd odsłuchowy i korekta brzmienia, wymowy oraz intonacji dla **`Hammer2`** i **`Hammer3`** (dokończenie frakcji Młotowców) oraz **`THIEF1`** i **`thief2`**.
  - Uzupełniono brakującą kwestię dla **`Garrett`** oraz poprawiono tempo części kwestii dialogowych.
- **Co poprawiono w `dubbing-v1.3.1`:**
  - Pełny przegląd odsłuchowy, korekta brzmienia oraz dyskretne echo lochów (`cave_v2`) dla **`Hammer1`**, a także częściowe poprawki dla **`Hammer2`**.
  - Aktualizacja nazwy własnej *Donald* → **„Donal”** oraz pojedyncze poprawki kwestii w `GUARD1`, `GUARD2`, `Shrimp` i `Garrett`.
- **Co poprawiono w `dubbing-v1.3` ([#32](https://github.com/memus/thief-remastered-PL/issues/32)):**
  - Pełny przegląd odsłuchowy i korekta brzmienia, wymowy oraz intonacji dla głównych głosów: **`Garrett`**, **`Cutty`**, **`GUARD1`**, **`GUARD2`**, **`GUARD3`** (a także poprawki dla `ape1` i wybranych kwestii innych głosów).
  - Dodano dyskretne echo lochów dla strażników (`GUARD1`, `GUARD2`, `GUARD3`).
  - Ujednolicono wymowę i tekst wyzwiska *taffer* → **„szuja”** w całym dubbingu (zgodnie z paczką tekstową `v1.1.1`).
- **Planowane kolejne aktualizacje dubbingu (korekta brzmienia i wymowy kolejnych głosów):**
  - **`v1.7`** ([#36](https://github.com/memus/thief-remastered-PL/issues/36)) — Pozostałe postacie pojedyncze i specjalne: `Shrimp`, `Hermit`, `Ramirez`, `ConTrick`, `EYE` (`murus` oraz przebudowane kwestie `MISC_VOS` wydane już w `v1.6`)
  - **`v1.8`** ([#37](https://github.com/memus/thief-remastered-PL/issues/37)) — Bestie / Małpoludy: `ape1`, `ape2` (287 kwestii)
  - **`v2.0`** ([#2](https://github.com/memus/thief-remastered-PL/issues/2)) — Dubbing dodatku *The Tarnished Mirror* (`thief-ttm`, ~1388 plików WAV)

---

## Instalacja (Steam / Windows / Linux)

1. **Rozpakuj wybraną paczkę** (lub obie) bezpośrednio do głównego katalogu gry — tam, gdzie znajdują się pliki `base.kpf` oraz `thief.kpf` (np. `.../steamapps/common/Thief The Dark Project Remastered/`).
   - Po rozpakowaniu paczki tekstowej w katalogu gry powinny znaleźć się `local/localization/`, `local/books/` oraz pliki `*_pl.srt` w `movies/` i `movies/thief-ttm/`.
   - Po rozpakowaniu paczki dubbingu pojawi się dodatkowo katalog `local/snd/`.
2. **Dodaj parametr uruchomieniowy `-local`**:
   - **Steam:** kliknij grę prawym przyciskiem myszy → *Właściwości* → *Ogólne* → *Opcje uruchamiania* i wpisz:
     ```text
     %command% -local
     ```
   - **Poza Steam (skrót na pulpicie):** dopisz `-local` na końcu pola *Element docelowy*.
3. **Uruchom grę**, wejdź w `Options -> Game -> Language` i wybierz **Polski**.
   - Aby widzieć polskie napisy w dialogach i filmach, upewnij się, że w opcjach gry włączone są napisy (*Subtitles*).

### Odinstalowanie
- Usuń z katalogu gry folder `local/`, pliki `movies/*_pl.srt`, `movies/thief-ttm/*_pl.srt` oraz pliki `README_PL.txt` / `README_DUBBING_PL.txt`.
- Usuń `%command% -local` z opcji uruchamiania gry.

---

## Struktura repozytorium

Repozytorium zawiera źródła tłumaczenia oraz narzędzia używane do budowy i weryfikacji modyfikacji (same gotowe archiwa `.zip` dystrybuowane są osobno w wydaniach):

- `local/` — pliki lokalizacyjne (`localization/`), czcionki (`books/`), grafiki menu (`menu/`) oraz struktura docelowa dubbingu (`snd/`).
- `movies/` — polskie napisy `.srt` do przerywników filmowych (kampania główna oraz `thief-ttm/`).
- `scripts/` — skrypty narzędziowe:
  - `sync_loc.py` — synchronizacja i weryfikacja tłumaczenia tekstowego względem plików gry,
  - `dub_voices.py` — generowanie kwestii dubbingowych (ElevenLabs) i konwersja do formatu KEX WAV,
  - `apply_atempo.py` — selektywne dopasowanie długości kwestii `must-sync` (FFmpeg `atempo`) oraz weryfikacja formatu i czasów WAV.
- `dub_work/` — metadane i konfiguracje dla poszczególnych głosów (manifesty, mapowania, nadpisania).
- `docs/` — dokumentacja projektu, specyfikacje (`specs/`) oraz wytyczne dla agentów (`agents/`); bieżące zadania znajdują się w GitHub Issues.
- `GLOSSARY.md` — słownik pojęć, nazw własnych, zasad fonetycznych oraz stylu frakcji w świecie *Thief*.
- `AGENTS.md` — przewodnik dla agentów AI ze wskazówkami, gdzie szukać dokumentacji, słownika, skryptów i otwartych zadań.

---

## Proces tłumaczenia i dubbingu AI

Repozytorium jest przygotowane do pracy wspomaganej przez modele AI (zarówno przy tłumaczeniu tekstu, jak i przy generowaniu dubbingu). Cały proces przebiega etapowo:

1. **Tłumaczenie tekstu i napisów (`GLOSSARY.md` + `reference/` + `scripts/sync_loc.py`)**
   - Punktem odniesienia jest oryginalny plik `reference/loc_english.txt`.
   - Tłumaczenie do `local/localization/loc_polish.txt` oraz napisów `.srt` w `movies/` odbywa się z zachowaniem spójności terminologicznej zdefiniowanej w `GLOSSARY.md`.
   - Po aktualizacjach gry skrypt `scripts/sync_loc.py` porównuje zmiany względem wersji bazowej i wskazuje nowe lub zmienione wpisy do przetłumaczenia.

2. **Pipeline dubbingu AI (`scripts/dub_voices.py` + `scripts/apply_atempo.py` + `dub_work/`)**
   - **Analiza oryginału (STT):** oryginalne pliki `.wav` są transkrybowane przez ElevenLabs (`scribe_v1`) z oznaczeniem zdarzeń dźwiękowych (np. kaszel, śmiech, westchnienie) oraz pauz między słowami.
   - **Przygotowanie kwestii (Merge):** transkrypcja angielska jest łączona z polskimi napisami z `loc_polish.txt` i regułami fonetycznymi z `GLOSSARY.md`, tworząc edytowalne skrypty kwestii.
   - **Klonowanie i synteza (TTS):** głosy oryginalnych aktorów są klonowane w ElevenLabs, a następnie syntezowane po polsku.
   - **Post-processing audio:** wygenerowane nagrania są normalizowane pod kątem głośności, konwertowane do formatu wymaganego przez silnik KEX (`PCM 16-bit, 22050 Hz, mono`) oraz selektywnie przyspieszane (`apply_atempo.py` + `dub_work/sync_policy.json`) wyłącznie dla kwestii `must-sync`, w których kolejny plik audio uruchamiany jest bezpośrednio po zakończeniu bieżącego (`duration_pl <= duration_en`). Pozostałe kwestie (`free-duration`) zachowują naturalne tempo.

### Rola kluczowych plików i katalogów AI

- **`GLOSSARY.md`** — kanoniczny słownik pojęć, nazw własnych, lokacji, artefaktów oraz stylu wypowiedzi poszczególnych frakcji (np. Młotowcy, Poganie, Opiekunowie). Zawiera również listę form zakazanych (*Avoid*) oraz zasady zapisu fonetycznego dla syntezatora TTS (np. zapis *„Garecie”* w wołaczu zamiast *„Garrettcie”*, aby uniknąć nienaturalnej wymowy).
- **`dub_work/`** — katalog roboczy i stanowy całego pipeline'u dubbingowego:
  - `voice_profiles.json` — mapa głosów powiązanych z `voice_id` w ElevenLabs, próbkami użytymi do klonowania i ustawieniami modelu;
  - `stt/` — pamięć podręczna (cache) wyników rozpoznawania mowy z oryginalnych nagrań EN;
  - `overrides/` — wygenerowane zestawy kwestii łączące STT i `loc_polish.txt`, w których można nanosić ręczne lub wspomagane przez AI poprawki tekstu, fonetyki i emocji przed ponowną syntezą;
  - `manifest.json` — rejestr postępu prac śledzący status każdego pojedynczego pliku `.wav` (idempotentne wznawianie generowania);
  - tymczasowe katalogi robocze (`raw/`, `src/`, `ref/`) są ignorowane przez Git (`.gitignore`).
- **`AGENTS.md`** — punkt wejścia dla agentów AI wskazujący kluczowe pliki, skrypty oraz niezmienniki techniczne projektu.

---

## Licencja

Projekt udostępniany jest na licencji [MIT](LICENSE).

