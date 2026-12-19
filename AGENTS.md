# AGENTS.md — Thief: The Dark Project Remastered (PL)

Przewodnik po repozytorium dla agentów AI pracujących nad polskim spolszczeniem i dubbingiem gry *Thief: The Dark Project Remastered* (silnik KEX).

## Gdzie szukać (Context Pointers)

- **Plan prac, specyfikacje i otwarte zadania**: otwarte zadania znajdują się w GitHub Issues (`memus/thief-remastered-PL`, zob. [`docs/agents/issue-tracker.md`](docs/agents/issue-tracker.md)); specyfikacje techniczne i dokumentacja znajdują się w `docs/`.
- **Terminologia, styl frakcji i fonetyka TTS**: czytaj [`GLOSSARY.md`](GLOSSARY.md) przed tłumaczeniem lub redakcją tekstu (`loc_polish.txt`, `movies/*_pl.srt`) oraz przed przygotowaniem lub korektą kwestii dubbingowych (`dub_work/overrides/`). Zawiera kanoniczne nazwy, listę form zakazanych (*Avoid*) i zapis fonetyczny dla syntezatora (np. *„Garecie”*).
- **Tłumaczenie tekstu i synchronizacja po patchach gry**:
  - `local/localization/loc_polish.txt` — główne polskie tłumaczenie (UI, księgi, cele, napisy dialogowe `.SUB`).
  - `reference/loc_english.txt` i `reference/base.kpf.sha256` — bazowa wersja angielska do porównań 3-way diff.
  - `movies/*_pl.srt` oraz `movies/thief-ttm/*_pl.srt` — napisy do przerywników filmowych.
  - `scripts/sync_loc.py` — wykrywanie zmian po aktualizacji gry (`--help` pokazuje tryby `--apply`, `--prune`, `--update-baseline`).
- **Pipeline dubbingu AI i jego stan**:
  - `scripts/dub_voices.py` — ekstrakcja WAV EN, STT (`scribe_v1`), merge z `loc_polish.txt`, klonowanie głosów i synteza TTS (ElevenLabs) oraz konwersja pod KEX.
  - `scripts/apply_atempo.py` — selektywne przyspieszanie kwestii `must-sync` (z `dub_work/sync_policy.json`), które przekraczają limit `sync_limit_s` (`max(EN, DE, FR)` z `thief.kpf`, fallback `duration_en`), oraz weryfikacja formatu i czasów WAV.
  - `dub_work/sync_policy.json` — zatwierdzona lista kwestii `must-sync` wymagających `duration_pl <= sync_limit_s` (`max(EN, DE, FR)` z `thief.kpf`; pozostałe kwestie mają status `free-duration`). Odświeżanie cache czasów: `scripts/populate_sync_limits.py`.
  - `dub_work/voice_profiles.json` — mapowanie głosów na `voice_id` w ElevenLabs i ustawienia modelu.
  - `dub_work/stt/` — cache transkrypcji EN (zdarzenia dźwiękowe i pauzy).
  - `dub_work/overrides/` — edytowalne skrypty kwestii PL (korekty tekstu, fonetyki i intonacji przed ponowną syntezą).
  - `dub_work/manifest.json` — idempotentny rejestr statusu każdego pliku `.wav`.

## Niezmienniki techniczne

- **Bezinwazyjna nakładka KEX**: wszystkie zasoby modyfikacji trafiają wyłącznie do `local/` i `movies/` (uruchamiane flagą `-local`). Oryginalne archiwa `base.kpf` i `thief.kpf` pozostają nietknięte.
- **Format i czas trwania audio**: każdy polski plik w `local/snd/<Głos>/Polish/*.WAV` musi mieć format `pcm_s16le` (16-bit, `22050 Hz`, `mono`). Wymóg synchronizacji czasu (`duration_pl <= sync_limit_s`, gdzie `sync_limit_s = max(EN, DE, FR)` z `thief.kpf`, z fallbackiem do `duration_en`) dotyczy wyłącznie kwestii oznaczonych jako `must-sync` w `dub_work/sync_policy.json` (sekwencje, gdzie kolejny plik audio uruchamiany jest bezpośrednio po zakończeniu bieżącego); pozostałe kwestie mają status `free-duration` (naturalne tempo bez przyspieszania).
- **Efekty post-processingu (`sound_profile`)**: `scripts/dub_voices.py` nie nakłada automatycznie efektów z pola `sound_profile` w `dub_work/voice_profiles.json`. Po każdej regeneracji plików `.wav` dla `GUARD1`, `GUARD2`, `GUARD3` (profil `cave_v2` — dyskretny pogłos jaskini — przez `scripts/apply_sound_profile.py`), `mage1`, `mage2` (profil `mage_cCc_tight_shorter` — `cave_v2` + zwarte `c→C→c`: reverse pre-echo `250 ms` + echo po słowie `220/440 ms`) oraz innych głosów z `sound_profile` (`murus`, `Ramirez`) należy ręcznie nałożyć zdefiniowany tam łańcuch FX, a następnie ponownie uruchomić `scripts/apply_atempo.py` dla kwestii `must-sync` (ogon pogłosu/echa wydłuża nagranie).
- **Kodowanie napisów `.srt`**: pliki `movies/*_pl.srt` i `movies/thief-ttm/*_pl.srt` zapisuj w **UTF-8 z BOM** oraz końcami linii **CRLF**.
- **Higiena repozytorium**: wygenerowane pliki audio (`.wav`, `.mp3`), tymczasowe katalogi `dub_work/raw|src|ref/`, sekrety `.env` i paczki `.zip` pozostają poza Gitem (`.gitignore`).

## Agent skills

### Issue tracker

GitHub Issues on `memus/thief-remastered-PL` (via `gh`). See `docs/agents/issue-tracker.md`.

### Triage labels

Default canonical labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context (`GLOSSARY.md` + `docs/adr/` at repo root). See `docs/agents/domain.md`.
