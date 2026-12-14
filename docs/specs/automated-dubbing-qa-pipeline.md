# Specyfikacja techniczna: Zautomatyzowany pipeline QA dubbingu AI

**Status**: Zatwierdzona specyfikacja architektoniczna (domknięcie mapy [#49](https://github.com/memus/thief-remastered-PL/issues/49))  
**Źródła decyzji**: [#50](https://github.com/memus/thief-remastered-PL/issues/50) (ElevenLabs v4/v4_turbo), [#51](https://github.com/memus/thief-remastered-PL/issues/51) (lokalna analiza emocji/prozodii), [#52](https://github.com/memus/thief-remastered-PL/issues/52) (reconcile i TUI), [#53](https://github.com/memus/thief-remastered-PL/issues/53) (pętla QA, eskalacja i leksykon TTS), [#54](https://github.com/memus/thief-remastered-PL/issues/54) (architektura dostarczenia i niezmienniki KEX).

---

## 1. Cel i założenia nienegocjowalne

Zautomatyzowanie iteracyjnej poprawy, syntezy i wstępnej weryfikacji jakości (QA) polskiego dubbingu AI dla *Thief: The Dark Project Remastered* (silnik KEX), z pełną kompatybilnością wsteczną wobec istniejącego workflow paczek (`scripts/review_wavs.py`, `scripts/batch_queue.py`).

### Niezmienniki
1. **Koszty zewnętrzne**: całą logikę, tłumaczenie/adaptację PL, dobór Audio Tags, decyzje QA i pętlę poprawek wykonuje `agy` na tokenach z subskrypcji. Jedynym płatnym zewnętrznym API jest ElevenLabs (`eleven_v4` / `eleven_v4_turbo`). STT (`faster-whisper`), VAD (`silero-vad`) i SER (`audEERING` ONNX) działają w 100% lokalnie.
2. **Bezinwazyjna nakładka KEX**: zasoby modyfikacji trafiają wyłącznie do `local/` i `movies/`; oryginalne archiwa `base.kpf` i `thief.kpf` pozostają nietknięte.
3. **Format i polityka czasu audio**: każdy docelowy plik w `local/snd/<Voice>/Polish/*.WAV` musi mieć format `pcm_s16le`, `22050 Hz`, `mono`. Wymóg `duration_pl <= duration_en` dotyczy wyłącznie linii `must-sync` z `dub_work/sync_policy.json`.
4. **Nadrzędność akceptacji człowieka**: `dub_work/review_state.json` i `dub_work/batch_queue.json` pozostają źródłem prawdy dla decyzji człowieka. Pipeline nigdy nie regeneruje linii o statusie `human_accepted`.
5. **Ochrona `GLOSSARY.md` i `loc_polish.txt`**: `agy` nigdy nie modyfikuje `GLOSSARY.md` ani `local/localization/loc_polish.txt`, ani nie zatwierdza samodzielnie wpisów w `dub_work/tts_lexicon.json`.
6. **Zero hardcodowanych ścieżek**: wszystkie katalogi robocze, pliki stanu i ścieżka gry są konfigurowalne przez zmienne środowiskowe / plik `.env` / argumenty CLI.

---

## 2. Architektura systemu i konfiguracja

Dedykowana architektura pod strukturę repozytorium Thief (`dub_work/`, `local/snd/`, `overrides/`, `voice_profiles.json`, `sync_policy.json`, `GLOSSARY.md`) — bez nadmiarowej warstwy generycznej i adapterów (YAGNI).

```mermaid
flowchart LR
    AGY["agy + Skill<br/>(.agents/skills/dub-qa-pipeline)"] -->|MCP stdio JSON| MCP["Serwer MCP<br/>(scripts/dub_mcp_server.py)"]
    MCP --> PY["Lokalne moduły Python + CLI<br/>(scripts/dub_pipeline/)"]
    MCP -->|HTTPS TTS| EL["ElevenLabs API<br/>(eleven_v4 / v4_turbo)"]
    PY --> QA["Lokalne QA<br/>silero-vad, faster-whisper, audEERING"]
    PY --> KEX["Post-processing KEX<br/>pcm_s16le → sound_profile → atempo"]
    PY <--> STATE["Stan AI i kandydujące WAV<br/>pipeline_state.json, tts_lexicon.json, candidates/"]
    PY <--> HUMAN["Stan człowieka<br/>review_state.json, batch_queue.json"]
    HUMAN <--> TUI["scripts/review_wavs.py<br/>(--batch, tagi AI, klawisz C)"]
```

### 2.1 Podział odpowiedzialności
- **Lokalne moduły Python + CLI (`scripts/dub_pipeline/` + istniejące `scripts/`)**:
  - `config.py` — rozstrzyganie wszystkich ścieżek ze zmiennych środowiskowych / `.env` / CLI (reużywa `scripts/game_paths.py`).
  - `lexicon.py` — ładowanie/zapis `tts_lexicon.json`, wspólny moduł normalizacji tekstu (`normalize_text`, `compute_metrics`, `classify_issue` wydzielony z `scripts/audit_whisper.py`), aplikowanie reguł `respelling` na `text_tts`.
  - `state.py` — `pipeline_state.json`, normalizacja kluczy `<voice_lower>/<stem_lower>`, `reconcile`, budowanie i dopełnianie paczek (`next_batch`), zarządzanie `dub_work/candidates/`.
  - `tts_client.py` — protokół `TTSClient`, produkcyjna implementacja ElevenLabs (`eleven_v4` / `eleven_v4_turbo`) oraz `FakeTTSClient` dla testów i trybu dry-run.
  - `qa_engine.py` — 3-warstwowy silnik QA (Warstwa 1: `silero-vad` + clipping/ucięcie na surowym TTS; Warstwa 2: `faster-whisper` z opcjonalnym 2. przejściem `initial_prompt`, prognoza `atempo`, rejestr per-voice; Warstwa 3: `audEERING` ONNX Arousal z-score) + ranking leksykograficzny kandydatów.
  - `kex_postprocess.py` — deterministyczny łańcuch deploymentu kandydata: konwersja `pcm_s16le 22050 Hz mono` → `apply_sound_profile.py` (jeśli głos ma `sound_profile`) → `apply_atempo.py` → `apply_atempo.py --verify`.
  - `calibration.py` (i CLI `scripts/calibrate_qa_thresholds.py`) — offline'owa kalibracja baseline'ów per-voice z `review_state.json`.
  - Każdy moduł działa standalone z CLI i jest testowalny bez serwera MCP.
- **Serwer MCP (`scripts/dub_mcp_server.py`)**: cienka fasada `stdio` nad `scripts/dub_pipeline/*`, bez własnej logiki biznesowej; zwraca ustrukturyzowany JSON.
- **Reusable skill (`.agents/skills/dub-qa-pipeline/SKILL.md`)**: orkiestrator dla `agy` realizujący pętlę paczek, tłumaczenie/adaptację PL, dobór Audio Tags, interpretację metryk QA, dobór szczebla eskalacji `(a)/(b)/(c)` i przekazanie paczki do TUI.

### 2.2 Zmienne środowiskowe (zero hardcodowanych ścieżek)

| Zmienna | Domyślna wartość (względem `THIEF_REPO_DIR`) | Przeznaczenie |
|---|---|---|
| `THIEF_REPO_DIR` | katalog główny repozytorium | Bazowy katalog projektu |
| `THIEF_GAME_DIR` | auto-discovery (`scripts/game_paths.py`) | Katalog instalacji gry (`thief.kpf`, `base.kpf`) |
| `THIEF_DUB_WORK_DIR` | `<REPO>/dub_work` | Katalog roboczy dubbingu |
| `THIEF_LOCAL_SND_DIR` | `<REPO>/local/snd` | Docelowe pliki WAV KEX |
| `THIEF_OVERRIDES_DIR` | `<DUB_WORK>/overrides` | Skrypty kwestii `<Voice>.json` |
| `THIEF_STT_DIR` | `<DUB_WORK>/stt` | Cache transkrypcji EN (`scribe_v1`) |
| `THIEF_CANDIDATES_DIR` | `<DUB_WORK>/candidates` | Surowe warianty WAV kandydatów |
| `THIEF_VOICE_PROFILES` | `<DUB_WORK>/voice_profiles.json` | Profile ElevenLabs + `sound_profile` |
| `THIEF_SYNC_POLICY` | `<DUB_WORK>/sync_policy.json` | Lista kwestii `must-sync` |
| `THIEF_REVIEW_STATE` | `<DUB_WORK>/review_state.json` | Rejestr akceptacji człowieka (4 pola) |
| `THIEF_REVIEW_EXPORT` | `<DUB_WORK>/review_flagged.txt` | Eksport oflagowanych linii |
| `THIEF_BATCH_QUEUE` | `<DUB_WORK>/batch_queue.json` | Współdzielona kolejka paczki dla TUI |
| `THIEF_PIPELINE_STATE` | `<DUB_WORK>/pipeline_state.json` | Stan roboczy pipeline'u AI |
| `THIEF_TTS_LEXICON` | `<DUB_WORK>/tts_lexicon.json` | Leksykon fonetyczny TTS i STT |
| `THIEF_QA_BASELINES` | `<DUB_WORK>/qa_baselines.json` | Skalibrowane progi Warstw 2–3 per głos |
| `THIEF_GLOSSARY_PATH` | `<REPO>/GLOSSARY.md` | Kanon terminologii (read-only dla AI) |
| `THIEF_GLOSSARY_PROPOSALS` | `<DUB_WORK>/glossary_proposals.md` | Propozycje nowych terminów do przeglądu człowieka |
| `ELEVENLABS_API_KEY` | z `.env` / env | Klucz API ElevenLabs |
| `THIEF_TTS_MOCK` | `0` (`1` = `FakeTTSClient`) | Tryb testowy / dry-run bez zużycia kredytów |

### 2.3 Środowisko wykonawcze Python
Zgodnie z ustaleniami z [#51](https://github.com/memus/thief-remastered-PL/issues/51), dla komponentów ML (`faster-whisper`, `silero-vad`, `onnxruntime`/`audonnx`, `mcp`) należy używać dedykowanego środowiska `venv` na Pythonie **3.11 lub 3.12** (np. `.venv-qa/` poza Gitem). Skrypty podstawowe (`review_wavs.py`, `batch_queue.py`, `apply_atempo.py`) pozostają kompatybilne z systemowym Pythonem.

---

## 3. Model danych i kontrakty plików stanu

### 3.1 Normalizacja kluczy
Kanonicznym kluczem linii w `pipeline_state.json` jest `<voice_lower>/<stem_lower>` (np. `hammer3/hm3m1011`). Wszystkie porównania zbiorów podczas `reconcile` są case-insensitive po tym kluczu (odporność na `.WAV` vs `.wav`), natomiast zapisy do `review_state.json` i `batch_queue.json` zachowują oryginalny string ścieżki z dysku/stanu.

### 3.2 `dub_work/pipeline_state.json`
Zapisywany wyłącznie atomowo (`.tmp` + `os.replace`).

```json
{
  "schema_version": 1,
  "updated_at": "2026-12-14T16:30:00+0100",
  "lines": {
    "hammer3/hm3m1011": {
      "path": "local/snd/Hammer3/Polish/hm3m1011.wav",
      "voice": "Hammer3",
      "stem": "hm3m1011",
      "status": "qa_passed",
      "attempt_budget": 3,
      "attempts_used_in_turn": 2,
      "active_candidate": "cand_02",
      "deployed_candidate": "cand_02",
      "escalation_reason": null,
      "human_note": null,
      "synonym_substitutions": [],
      "candidates": [
        {
          "id": "cand_01",
          "wav_path": "dub_work/candidates/Hammer3/hm3m1011/cand_01.wav",
          "text_tts": "[sternly] Stój, Garrettcie!",
          "model_id": "eleven_v4_turbo",
          "voice_settings": { "stability": 0.45, "similarity_boost": 0.75 },
          "seed": 12345,
          "escalation_step": "initial",
          "lexicon_rule_ids": [],
          "qa": {
            "layer1_hard_fail": false,
            "layer1_flags": [],
            "whisper_severity": "minor",
            "whisper_cer": 0.14,
            "whisper_wer": 0.5,
            "whisper_hyp": "stój garet cie",
            "whisper_prompt_confirmed": true,
            "duration_raw_s": 1.62,
            "duration_en_s": 1.50,
            "predicted_atempo": 1.12,
            "sync_mode": "must_sync",
            "register_en": "shout",
            "register_pl": "shout",
            "arousal_z_delta": 0.41,
            "warnings": [],
            "passed": false
          },
          "created_at": "2026-12-14T16:28:10+0100"
        }
      ],
      "updated_at": "2026-12-14T16:29:45+0100"
    }
  }
}
```

Dozwolone wartości `status`: `pending`, `qa_passed`, `manual_review`, `human_accepted`.

### 3.3 `dub_work/tts_lexicon.json`

```json
{
  "schema_version": 1,
  "updated_at": "2026-12-14T16:30:00+0100",
  "entries": [
    {
      "id": "lex_garrettcie_garecie",
      "canonical": "Garrettcie",
      "target": "Garecie",
      "kind": "respelling",
      "scope": "global",
      "status": "approved",
      "source": { "voice": "GLOBAL", "stem": "GLOSSARY", "date": "2026-12-14" },
      "candidate_ref": null,
      "note": "Migracja z GLOSSARY.md — unika podwojonego 'tt' przed 'c'."
    },
    {
      "id": "lex_krew_kref_hammer2",
      "canonical": "krew",
      "target": "kref",
      "kind": "respelling",
      "scope": ["Hammer2"],
      "status": "approved",
      "source": { "voice": "Hammer2", "stem": "HM2HIT_3", "date": "2026-12-14" },
      "candidate_ref": null,
      "note": "Angielski klon wymawiał '-w' jako 'kreł'."
    },
    {
      "id": "lex_dejport_dayport",
      "canonical": "dayport",
      "target": "dejport",
      "kind": "stt_equivalent",
      "scope": "global",
      "status": "approved",
      "source": { "voice": "GLOBAL", "stem": "audit_whisper", "date": "2026-12-14" },
      "candidate_ref": null,
      "note": "Migracja z PHONETIC_EQUIVALENTS — działa wyłącznie w normalizacji Whispera."
    }
  ]
}
```

- `kind`:
  - `respelling` — automatycznie podmieniane w `text_tts` (dla wpisów `approved` pasujących do `scope`) ORAZ rejestrowane jako równoważnik w normalizacji Whispera.
  - `stt_equivalent` — działa wyłącznie w normalizacji Whispera (nie zmienia `text_tts`).
- `status`: `proposed` (dodawane przez `agy` przez `dub_lexicon_propose`) → `approved` (promowane wyłącznie przez `reconcile` po akceptacji człowieka `fixed` / `reviewed` dla powiązanego kandydata) lub `rejected` (wycofywane przez `reconcile`, gdy zwyciężył inny kandydat lub linia wróciła bez tej reguły).

### 3.4 `dub_work/batch_queue.json` i `dub_work/review_state.json`
- `review_state.json`: schemat 4-polowy (`flagged`, `reviewed`, `last_file`, `updated_at`) pozostaje niezmieniony.
- `batch_queue.json`: `items[]` zachowuje dotychczasowe pola (`path`, `status`, opcjonalnie `note`) oraz dopuszcza opcjonalne pola pomocnicze dla TUI:
  - `ai_status`: `"qa_passed" | "manual_review" | null`
  - `ai_note`: zwięzłe podsumowanie QA / powód eskalacji (max 120 znaków)
- `batch_queue.set_item_status()` modyfikuje `status` i `note` in-place, zachowując `ai_status` i `ai_note`.

---

## 4. Kontrakt `reconcile`, 3-warstwowy potok QA i integracja TUI

### 4.1 Reguła `human_accepted` i kolejność `reconcile`
Linia otrzymuje twardą blokadę `human_accepted` wyłącznie gdy:
`(status == "fixed" w batch_queue.json LUB klucz ∈ reviewed w review_state.json) ORAZ (klucz ∉ flagged w review_state.json) ORAZ (status != "rework" w batch_queue.json)`.

Flaga do poprawy zawsze wygrywa: ponowne oznaczenie linii jako `flagged` (`X`) lub `rework` zdejmuje blokadę `human_accepted`.

Kroki `reconcile`:
1. Wczytanie `review_state.json`, `batch_queue.json`, `pipeline_state.json`, `tts_lexicon.json` i znormalizowanie kluczy `<voice_lower>/<stem_lower>`.
2. Dla każdej linii nowo spełniającej warunek `human_accepted`:
   - jeśli `active_candidate != deployed_candidate` (człowiek przełączył wariant klawiszem `C` w TUI), uruchom pełny łańcuch KEX (`pcm_s16le 22050 Hz mono` → `apply_sound_profile.py` → `apply_atempo.py` → `--verify`) dla surowego pliku `active_candidate`, podmień plik w `local/snd/<Voice>/Polish/` i zaktualizuj `text_tts` w `dub_work/overrides/<Voice>.json`,
   - w `tts_lexicon.json` promuj wpisy `proposed` powiązane ze zwycięskim kandydatem do `approved`, a wpisy `proposed` powiązane wyłącznie z odrzuconymi kandydatami tej linii oznacz jako `rejected`,
   - usuń katalog `dub_work/candidates/<Voice>/<STEM>/`,
   - ustaw status linii w `pipeline_state.json` na `human_accepted`.
3. Dla linii ponownie oflagowanych (`flagged` / `rework`), które miały `human_accepted`: zdejmij blokadę (`status = "pending"`, zresetuj `attempts_used_in_turn = 0`, zachowaj `human_note`).
4. Usuń pozycje o statusie `fixed` z `batch_queue.json`.

### 4.2 Priorytet doboru paczki (`next_batch`)
Po `reconcile` pipeline dopełnia paczkę dla `<Voice>` do `limit` (domyślnie `5`), pomijając `human_accepted`:
1. `rework` z aktywnego `batch_queue.json` (z zachowaniem kolejności i `note`),
2. `flagged` z `review_state.json` dla `<Voice>` (nieobecne jeszcze w paczce),
3. `unreviewed` (obecne na dysku / w manifeście głosu, nieobecne w `reviewed` ani `flagged`).

Obsługiwane tryby filtrowania: `priority` (domyślny, 1→2→3), `flagged_only` (1→2), `unreviewed_only` (tylko 3).

### 4.3 3-warstwowy potok QA (na surowym TTS z `candidates/`)
1. **Warstwa 1 (Hard Fail — surowy WAV z ElevenLabs, przed `dub_voices.py` / `alimiter` / `silenceremove`)**:
   - Clipping: `max(|y|) >= 0.99`.
   - Pusta mowa: `silero-vad` z obniżonym progiem aktywacji `0.25–0.30` (z histerezą) + fallback energetyczny `RMS > noise_floor + 10 dB`. Brak ślepego odrzutu `< 150 ms` dla 1-sylabowych okrzyków i szeptów.
   - Ucięta końcówka: aktywny VAD (`vad_in_tail`) lub fallback energetyczny (`energy_in_tail`: `RMS_50ms > max(noise_floor + 10 dB, -55 dBFS)` dla cichych szeptów poniżej progu VAD) w ostatnich `50 ms` bez spadku RMS (na surowym pliku, przed `silenceremove`).
2. **Warstwa 2 (Język, czas i rejestr)**:
   - Lokalny `faster-whisper` (`language="pl"`) + współdzielona normalizacja z `tts_lexicon.json`.
   - **Ochrona krótkich kwestii (`<= 2` słowa lub `< 1.0 s`)**: wynik Whispera nigdy nie powoduje samodzielnego odrzutu; służy wyłącznie jako Soft Warning w rankingu.
   - **Potwierdzenie błędu lokalnego**: przed wejściem na szczebel `(b)` pipeline wykonuje bezpłatne 2. przejście Whispera na tym samym WAV z `initial_prompt` zawierającym oczekiwane słowo / termin z `GLOSSARY.md`. Błąd jest potwierdzony tylko gdy oba przejścia go wykazują.
   - **Prognozowany `atempo` dla `must-sync`**: obliczany z surowego czasu PL + estymowanego ogona `sound_profile` (jeśli skonfigurowany). Próg automatycznej akceptacji: `predicted_atempo <= 1.30`. Powyżej `1.30` kandydat nie przechodzi automatycznie i po wyczerpaniu budżetu trafia do `manual_review`. Dla `free-duration` obowiązuje luźne ostrzeżenie `0.5x–2.0x`.
   - **Rejestr (`whisper | normal | shout`)**: liczony na klatkach aktywnych VAD (po filtrze górnoprzepustowym `80–100 Hz`) względem baseline'u danego głosu (`qa_baselines.json`).
3. **Warstwa 3 (Soft Warning / Ranking — SER)**:
   - `Arousal` z `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` (ONNX, licencja wyłącznie non-commercial/research).
   - Porównanie po z-score względem baseline'u głosu (`|Δz_arousal| > próg_P95` → Soft Warning).

### 4.4 Budżet, eskalacja i ranking leksykograficzny
- Wspólny budżet prób na linię w turze: domyślnie `3` (opcjonalnie `4` per głos/flaga).
- Dobór szczebla eskalacji wg typu błędu:
  - błąd globalny (ucięcie, halucynacja, zła prozodia, `atempo > 1.30`) → `(a)` korekta `stability` / `similarity_boost` / `seed` / interpunkcji / Audio Tags (uwaga: `eleven_v4` / `v4_turbo` ignorują `style`, `speed`, `use_speaker_boost`),
  - błąd lokalny (1–2 słowa po potwierdzeniu 2. przejściem Whispera) → od razu `(b)` zapis fonetyczny wyłącznie w `text_tts` (+ `dub_lexicon_propose`),
  - porażka `(b)` na tym samym słowie → `(c)` kontrolowana podmiana pojedynczego słowa na synonim wyłącznie w `text_tts` (`loc_pl` bez zmian, wpis do `synonym_substitutions`, brak wpisu do `tts_lexicon.json`). **Twardy zakaz** dla terminów z `GLOSSARY.md` i słów rejestru frakcji (*„Zaprawdę”*, *„ino”*, *„dyć”*) — po porażce `(b)` natychmiastowe `manual_review`.
- Ranking leksykograficzny kandydatów (od najważniejszego):
  1. brak Hard Fail z Warstwy 1,
  2. najniższa `whisper_severity` (`ok < minor < high`) i najniższy `whisper_cer`,
  3. zgodność czasu z `sync_policy` (`must_sync`: `predicted_atempo <= 1.30`, im bliżej `1.0` tym lepiej),
  4. najmniejszy rozjazd rejestru i `|Δz_arousal|`.

### 4.5 Integracja z `scripts/review_wavs.py`
- Wyświetlanie badge'y `[AI✓]` (`qa_passed`) i `[AI!]` (`manual_review`) w widoku `--batch` oraz pełnej listy (w pełnej liście *po* strefie klikalnych kolumn myszy `mx <= 6` i `mx <= 9`, co gwarantuje 100% zgodności z obecnymi testami TUI).
- Górny panel informacyjny pokazuje `Kandydat: k/N [AI✓|AI!]` oraz podsumowanie QA / powód eskalacji.
- Klawisz `C`: przełącza `active_candidate` cyklicznie (`1 → 2 → … → N`) w `pipeline_state.json`, odświeża podgląd `text_tts` i odtwarza przez `mpv` surowy WAV z `dub_work/candidates/<Voice>/<STEM>/` — bez modyfikowania `local/snd/` podczas pracy TUI.

---

## 5. Szczegółowy schemat narzędzi serwera MCP (`scripts/dub_mcp_server.py`)

Serwer uruchamiany jest lokalnie przez transport `stdio` (z konfigurowalnym zestawem zmiennych z §2.2). Każde narzędzie zwraca obiekt JSON o spójnej obwiedni:

- Sukces: `{"ok": true, "data": { ... }}`
- Błąd: `{"ok": false, "error": {"code": "<ERROR_CODE>", "message": "...", "details": {...}, "retryable": false}}`

### 5.1 Kody błędów MCP

| Kod | Retryable | Znaczenie |
|---|---|---|
| `INVALID_ARGUMENT` | `false` | Brakujące lub nieprawidłowe parametry wejściowe |
| `ENV_NOT_CONFIGURED` | `false` | Brak wymaganej zmiennej środowiskowej (np. `ELEVENLABS_API_KEY`, `THIEF_GAME_DIR`) |
| `VOICE_NOT_FOUND` | `false` | Głos nie istnieje w `voice_profiles.json` ani na dysku |
| `LINE_NOT_FOUND` | `false` | Nie znaleziono linii / kandydata dla podanego `voice` + `stem` |
| `HUMAN_ACCEPTED_LOCKED` | `false` | Próba syntezy lub nadpisania linii ze statusem `human_accepted` |
| `BUDGET_EXHAUSTED` | `false` | Osiągnięto limit prób (`attempt_budget`) dla linii w bieżącej turze |
| `GLOSSARY_TERM_PROTECTED` | `false` | Próba podmiany synonimu w (c) na chronionym terminie z `GLOSSARY.md` |
| `TTS_RATE_LIMITED` | `true` | Limit zapytań / 429 z API ElevenLabs |
| `TTS_API_ERROR` | `true` | Błąd sieciowy lub 5xx API ElevenLabs |
| `KEX_VERIFY_FAILED` | `false` | Wygenerowany plik nie przeszedł `apply_atempo.py --verify` |
| `STATE_CONFLICT` | `true` | Niespójność lub równoległa modyfikacja pliku stanu |

### 5.2 Katalog narzędzi MCP

#### 1. `dub_reconcile`
Uzgadnia stan człowieka (`review_state.json`, `batch_queue.json`) ze stanem AI (`pipeline_state.json`, `tts_lexicon.json`, `candidates/`). Idempotentne.
- **Wejście**:
  ```json
  {
    "voice": "Hammer3",
    "dry_run": false
  }
  ```
  (`voice` opcjonalny — brak oznacza uzgodnienie wszystkich głosów).
- **Wyjście (`data`)**:
  ```json
  {
    "newly_accepted": ["hammer3/hm3m1011"],
    "reopened_for_rework": ["hammer3/hm3bak_1"],
    "kex_finalized_from_candidate_switch": ["hammer3/hm3m1011"],
    "lexicon_promoted": ["lex_garrettcie_garecie"],
    "lexicon_rejected": [],
    "candidates_cleaned": ["dub_work/candidates/Hammer3/hm3m1011"],
    "fixed_removed_from_queue": 1
  }
  ```

#### 2. `dub_next_batch`
Uruchamia `reconcile` (domyślnie `true`), dopełnia paczkę dla głosu i zwraca pełny pakiet kontekstowy potrzebny `agy` do tłumaczenia/adaptacji.
- **Wejście**:
  ```json
  {
    "voice": "Hammer3",
    "limit": 5,
    "mode": "priority",
    "run_reconcile": true,
    "attempt_budget": 3
  }
  ```
  (`mode`: `"priority" | "flagged_only" | "unreviewed_only"`).
- **Wyjście (`data`)**:
  ```json
  {
    "batch_id": "2026-12-14T16:30:00+0100",
    "voice": "Hammer3",
    "voice_profile": {
      "model_id": "eleven_v4_turbo",
      "sound_profile": "cave_v2",
      "default_voice_settings": { "stability": 0.5, "similarity_boost": 0.75 }
    },
    "has_calibrated_baseline": true,
    "reconcile_summary": { "...": "..." },
    "items": [
      {
        "key": "hammer3/hm3bak_1",
        "stem": "HM3BAK_1",
        "path": "local/snd/Hammer3/Polish/HM3BAK_1.WAV",
        "source_bucket": "rework",
        "human_note": "Zbyt szybkie i zjadło końcówkę",
        "stt_en": "...",
        "loc_en": "...",
        "loc_pl": "...",
        "current_text_tts": "...",
        "en_wav_path": "dub_work/src/Hammer3/HM3BAK_1.WAV",
        "en_duration_s": 2.41,
        "sync_mode": "free_duration",
        "attempt_budget": 3,
        "attempts_used": 0,
        "applicable_lexicon_rules": [
          { "id": "lex_garrettcie_garecie", "canonical": "Garrettcie", "target": "Garecie" }
        ]
      }
    ]
  }
  ```

#### 3. `dub_synthesize_candidate`
Generuje surowy plik WAV kandydata w `dub_work/candidates/<Voice>/<STEM>/cand_XX.wav` (z automatycznym zaaplikowaniem zatwierdzonych reguł `respelling` z `tts_lexicon.json`). Sprawdza blokadę `human_accepted` oraz budżet prób.
- **Wejście**:
  ```json
  {
    "voice": "Hammer3",
    "stem": "HM3BAK_1",
    "text_tts": "[sternly] Cofnij się, Garecie!",
    "escalation_step": "initial",
    "model_id": null,
    "voice_settings": { "stability": 0.45, "similarity_boost": 0.75, "clone_strength": null },
    "seed": 42,
    "previous_text": null,
    "next_text": null,
    "applied_lexicon_rule_ids": ["lex_garrettcie_garecie"],
    "synonym_substitution": null
  }
  ```
  (`escalation_step`: `"initial" | "a_params" | "b_phonetic" | "c_synonym"`; `voice_settings` odrzuca/ignoruje niewspierane pola `style`/`speed`/`use_speaker_boost` z ostrzeżeniem).
- **Wyjście (`data`)**:
  ```json
  {
    "candidate_id": "cand_01",
    "wav_path": "dub_work/candidates/Hammer3/HM3BAK_1/cand_01.wav",
    "effective_text_tts": "[sternly] Cofnij się, Garecie!",
    "model_id": "eleven_v4_turbo",
    "chars_billed": 31,
    "attempts_used": 1,
    "attempts_remaining": 2
  }
  ```

#### 4. `dub_evaluate_candidate`
Uruchamia lokalne Warstwy 1–3 QA na surowym pliku kandydata i aktualizuje ranking leksykograficzny linii.
- **Wejście**:
  ```json
  {
    "voice": "Hammer3",
    "stem": "HM3BAK_1",
    "candidate_id": "cand_01",
    "confirm_words_with_prompt": []
  }
  ```
  (Gdy `confirm_words_with_prompt` jest niepuste, wykonuje darmowe 2. przejście Whispera z `initial_prompt` dla potwierdzenia błędu lokalnego przed wejściem na szczebel `(b)`).
- **Wyjście (`data`)**:
  ```json
  {
    "candidate_id": "cand_01",
    "passed": false,
    "recommended_action": "confirm_local_error",
    "warnings": [],
    "layer1": { "hard_fail": false, "flags": [], "peak_abs": 0.78, "vad_speech_s": 1.44, "tail_clipped": false },
    "layer2": {
      "short_utterance_guard": false,
      "whisper_severity": "minor",
      "whisper_cer": 0.12,
      "whisper_wer": 0.33,
      "whisper_hyp": "...",
      "whisper_prompt_hyp": null,
      "suspect_words": ["budowniczego"],
      "duration_raw_s": 1.72,
      "duration_en_s": 1.60,
      "sync_mode": "must_sync",
      "predicted_atempo": 1.15,
      "atempo_exceeds_limit": false,
      "register_en": "shout",
      "register_pl": "shout",
      "register_mismatch": false
    },
    "layer3": {
      "arousal_en": 0.71,
      "arousal_pl": 0.68,
      "arousal_z_delta": 0.35,
      "soft_warning": false
    },
    "ranking": ["cand_01"]
  }
  ```

#### 5. `dub_deploy_candidate`
Przepuszcza wybranego (lub najlepszego z rankingu) kandydata przez pełny łańcuch KEX do `local/snd/<Voice>/Polish/`, zapisuje `text_tts` do `dub_work/overrides/<Voice>.json` oraz ustawia status linii w `pipeline_state.json` i `batch_queue.json` (`ready_to_listen`, `ai_status`, `ai_note`).
- **Wejście**:
  ```json
  {
    "voice": "Hammer3",
    "stem": "HM3BAK_1",
    "candidate_id": null,
    "final_ai_status": "qa_passed",
    "ai_note": "OK po 2 próbach (korekta fonetyczna)",
    "mark_ready_to_listen": true
  }
  ```
- **Wyjście (`data`)**:
  ```json
  {
    "key": "hammer3/hm3bak_1",
    "deployed_candidate": "cand_02",
    "output_wav": "local/snd/Hammer3/Polish/HM3BAK_1.WAV",
    "kex_verified": true,
    "applied_sound_profile": "cave_v2",
    "applied_atempo": 1.0,
    "final_duration_s": 2.38,
    "batch_queue_status": "ready_to_listen",
    "ai_status": "qa_passed"
  }
  ```

#### 6. `dub_lexicon_propose`
Dodaje wpis ze statusem `proposed` do `dub_work/tts_lexicon.json`. Nigdy nie ustawia `approved`.
- **Wejście**:
  ```json
  {
    "canonical": "Cragscleft",
    "target": "Kragskleft",
    "kind": "respelling",
    "scope": "global",
    "voice": "Hammer3",
    "stem": "HM3BAK_1",
    "candidate_id": "cand_02",
    "note": "Wymowa nazwy więzienia w eleven_v4_turbo"
  }
  ```
- **Wyjście (`data`)**: `{"entry_id": "lex_cragscleft_kragskleft", "status": "proposed", "duplicate": false}`.

#### 7. `dub_glossary_propose`
Dopisuje propozycję nowego terminu ze świata gry do `dub_work/glossary_proposals.md` (nigdy nie edytuje `GLOSSARY.md`).
- **Wejście**: `{"term_en": "...", "proposed_pl": "...", "context_voice": "Hammer3", "context_stem": "HM3BAK_1", "rationale": "..."}`.
- **Wyjście (`data`)**: `{"proposals_file": "dub_work/glossary_proposals.md", "appended": true}`.

#### 8. `dub_voice_status`
Zwraca zagregowany stan głosu bez modyfikacji plików.
- **Wejście**: `{"voice": "Hammer3"}`.
- **Wyjście (`data`)**: liczniki (`total`, `human_accepted`, `rework`, `flagged`, `unreviewed`, `qa_passed`, `manual_review`, `active_batch_size`, `has_calibrated_baseline`).

---

## 6. Kontrakt reusable skilla (`.agents/skills/dub-qa-pipeline/SKILL.md`)

### 6.1 Relacja do `.agents/skills/dub-voice/SKILL.md`
- Istniejący `.agents/skills/dub-voice/SKILL.md` pozostaje sprawny dla ręcznych operacji CLI (`--stt-only`, `--prepare-merge`, ręczne `apply_sound_profile.py` / `apply_atempo.py`).
- Nowy skill `.agents/skills/dub-qa-pipeline/SKILL.md` obsługuje zautomatyzowany workflow paczek z lokalnym QA przez narzędzia MCP (z fallbackiem na równoważne komendy CLI `scripts/dub_pipeline/`).

### 6.2 Komendy robocze i przebieg pętli w `agy`
1. **Start tury (`kolejna piątka <Voice>` / `popraw <Voice>`)**:
   - Wywołaj `dub_next_batch(voice=<Voice>, limit=5)` (automatycznie uruchamia `dub_reconcile`).
   - Wczytaj `GLOSSARY.md` (raz na sesję / gdy zmieniony).
2. **Dla każdej linii w paczce**:
   - Ustal tekst bazowy PL na podstawie poprawionego `stt_en` + `loc_en` + `GLOSSARY.md` (istniejące `loc_pl` i `current_text_tts` traktuj jako podpowiedź; usuwaj kalki względem EN; jeśli brak wpisu w `overrides`, tłumacz od zera).
   - Dobierz oszczędne Audio Tags dla `eleven_v4` / `v4_turbo` (np. `[whispering]`, `[sternly]`, `[short pause]`, bez SSML `<break>`).
   - Pętla prób (do `attempt_budget`, domyślnie `3`):
     1. `dub_synthesize_candidate(...)` → surowy WAV w `candidates/`.
     2. `dub_evaluate_candidate(...)` → raport Warstw 1–3.
     3. Jeśli `passed == true` → zakończ pętlę dla tej linii (`qa_passed`).
     4. Jeśli wykryto lokalny błąd 1–2 słów → wywołaj `dub_evaluate_candidate(..., confirm_words_with_prompt=[...])` (darmowe 2. przejście lokalne).
     5. Dobierz szczebel eskalacji do typu błędu:
        - błąd globalny / `atempo > 1.30` / zły rejestr → `(a)` zmiana parametrów (`stability`, `seed`), interpunkcji lub skrócenie/dostosowanie frazy pod `must-sync`,
        - potwierdzony błąd lokalny → `(b)` zapis fonetyczny wyłącznie w `text_tts` + `dub_lexicon_propose(...)`,
        - porażka `(b)` na tym samym słowie → sprawdź `GLOSSARY.md` i listę słów rejestru frakcji; jeśli chronione → przerwij i ustaw `manual_review`; w przeciwnym razie `(c)` synonim wyłącznie w `text_tts` (bez `dub_lexicon_propose`).
   - Po zakończeniu pętli wywołaj `dub_deploy_candidate(...)` (najlepszy kandydat z rankingu leksykograficznego trafia przez pełny łańcuch KEX do `local/snd/<Voice>/Polish/` i `batch_queue.json` dostaje `ready_to_listen` + `ai_status` + `ai_note`).
3. **Przekazanie człowiekowi**:
   - Zwróć zwięzłą tabelę podsumowania paczki (`stem`, `ai_status`, próby, użyte reguły/synonimy, powód ewentualnego `manual_review`).
   - Wskaż `python3 ./scripts/review_wavs.py --batch` (przypominając o klawiszu `C` dla linii z kilkoma kandydatami).

### 6.3 Twarde guardrails skilla
- Zakaz edycji `GLOSSARY.md` i `local/localization/loc_polish.txt`.
- Zakaz ręcznej zmiany `status` wpisów w `tts_lexicon.json` na `approved`.
- Zakaz uruchamiania syntezy dla linii o statusie `human_accepted`.
- Zakaz używania `style`, `speed`, `use_speaker_boost` oraz SSML `<break>` dla `eleven_v4` / `eleven_v4_turbo`.

---

## 7. Strategia testowania bez spalania kredytów ElevenLabs

Cały pakiet testów (`pytest tests/`) musi wykonywać się offline w < 15 s i zużywać **0 kredytów ElevenLabs**.

### 7.1 Mockowanie TTS (`FakeTTSClient` i `THIEF_TTS_MOCK=1`)
- `tts_client.py` definiuje protokół `TTSClient.synthesize(request) -> TTSResult`.
- `FakeTTSClient` obsługuje deterministyczne scenariusze przypisane per `(stem, attempt_index)` lub wzorzec w `text_tts`:
  - zwraca wskazany plik Golden WAV z `tests/fixtures/wavs/`,
  - rejestruje dokładny payload wywołania (weryfikacja braku `style`/`speed`/`use_speaker_boost`, poprawnego zaaplikowania `respelling` z `tts_lexicon.json`, przekazania `seed`),
  - potrafi symulować błędy `TTS_RATE_LIMITED` (429) i `TTS_API_ERROR` (500).

### 7.2 Zestaw Golden WAVs (generowany deterministycznie w `tests/conftest.py`)
Zamiast commitować binarne pliki `.wav` (zgodnie z higieną repozytorium w `AGENTS.md`), fixture w `tests/conftest.py` syntetyzuje w `tmp_path` minimalne pliki PCM (`numpy` + `wave`) pokrywające wszystkie przypadki brzegowe:
1. `clean_speech.wav` — czysty sygnał mowy z łagodnym fade-out (`peak ~0.65`, `1.8 s`).
2. `clipped_raw.wav` — sygnał z przesterem `max(|y|) == 1.0` (test Warstwy 1 na surowym TTS).
3. `silence_only.wav` — sam szum tła `-60 dBFS` (test detekcji pustej mowy).
4. `tail_clipped.wav` — wysoka energia aż do ostatniej próbki bez wygaszenia (test uciętej końcówki).
5. `whisper_quiet.wav` — cichy sygnał `-32 dBFS` z wyraźnym stosunkiem sygnału do szumu `> +12 dB` (test obniżonego progu VAD + fallbacku energetycznego).
6. `short_bark.wav` — `0.35 s` wyraźnego sygnału (test ochrony krótkich okrzyków przed ślepym odrzutem `< 150 ms` i odrzutem Whispera).
7. `overlong_must_sync.wav` — `2.6 s` wobec EN `1.8 s` (`ratio = 1.44 > 1.30`, test progu `atempo > 1.30` → `manual_review`).

### 7.3 Matryca testów regresji (`pytest`)
1. **`tests/test_reconcile.py`**:
   - twarda blokada `human_accepted` (zarówno z `fixed`, jak i z `reviewed`),
   - wygrana flagi `flagged` / `rework` nad wcześniejszym `human_accepted`,
   - odporność na wielkość liter rozszerzeń (`.WAV` vs `.wav`),
   - przełączenie kandydata klawiszem `C` (`active_candidate != deployed_candidate`) → finalizacja KEX + aktualizacja `overrides/<Voice>.json` przed usunięciem `candidates/`,
   - promocja `proposed → approved` dla zwycięskiego kandydata oraz `proposed → rejected` dla odrzuconych wariantów w `tts_lexicon.json`,
   - priorytet `rework → flagged → unreviewed` i tryby `flagged_only` / `unreviewed_only`.
2. **`tests/test_lexicon_and_normalization.py`**:
   - 100% zgodności z dotychczasowymi testami / zachowaniem `PHONETIC_EQUIVALENTS` z `audit_whisper.py`,
   - rozdział `respelling` (zmienia `text_tts` + Whisper) vs `stt_equivalent` (tylko Whisper),
   - respektowanie `scope` (`global` vs lista głosów) oraz pomijanie wpisów `proposed`/`rejected` przy automatycznej syntezie.
3. **`tests/test_qa_engine.py`**:
   - wszystkie reguły Warstwy 1 na Golden WAVs,
   - mock Whispera i audEERING: test ochrony krótkich kwestii (`<= 2` słowa / `< 1 s`), test 2. przejścia z `initial_prompt`, test progu `atempo > 1.30`,
   - deterministyczny ranking leksykograficzny na 3–4 kandydatach.
4. **`tests/test_kex_postprocess.py`**:
   - integracja z prawdziwym `ffmpeg` w `tmp_path`: weryfikacja `pcm_s16le 22050 Hz mono`, kolejności `sound_profile` → `atempo` → `--verify`.
5. **`tests/test_mcp_server.py`**:
   - kontrakt JSON wszystkich 8 narzędzi MCP w trybie in-memory z `FakeTTSClient`, w tym wszystkie kody błędów (`HUMAN_ACCEPTED_LOCKED`, `BUDGET_EXHAUSTED`, `GLOSSARY_TERM_PROTECTED`).
6. **`tests/test_review_wavs_batch.py` (rozszerzenie istniejących testów)**:
   - zachowanie 100% obecnych asercji,
   - renderowanie `[AI✓]` / `[AI!]` poza strefą myszy `mx <= 6` i `mx <= 9`,
   - klawisz `C` cyklicznie przełączający `active_candidate` w `pipeline_state.json` bez nadpisywania `local/snd/`.

---

## 8. Kalibracja progów Warstw 2–3 (`scripts/calibrate_qa_thresholds.py`)

### 8.1 Źródło danych
Repozytorium zawiera już ~1550 wpisów w `dub_work/review_state.json` (`reviewed` bez `flagged`), co stanowi gotowy, zweryfikowany przez człowieka zbiór referencyjny par `(EN WAV, PL WAV)`.

### 8.2 Algorytm kalibracji (offline, bez API)
1. Dla każdego głosu z `review_state.json` zbierz pary `(EN, PL)` należące do `reviewed \ flagged`.
2. Dla każdej pary oblicz (na klatkach aktywnych `silero-vad`, po filtrze HP `80 Hz`):
   - `rms_dbfs`, `f0_median`, `voiced_ratio`, `spectral_flatness`, `spectral_centroid`,
   - `arousal_en`, `arousal_pl` z `audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim` (ONNX),
   - `duration_ratio = dur_pl / dur_en`.
3. Dla głosów z `N >= 15` zaakceptowanych par wyznacz per-voice statystyki:
   - `median` i `MAD` (Median Absolute Deviation) cech rejestru → progi `whisper` (niski `voiced_ratio` + wysoka `spectral_flatness` + niski `rms_dbfs` względem mediany głosu) i `shout` (wysoki `rms_dbfs` + podwyższony `f0_median` względem mediany głosu),
   - `mean`/`std` `Arousal` dla EN i PL → `z_en`, `z_pl`, rozkład `|Δz| = |z_pl - z_en|`,
   - próg Soft Warning dla `|Δz|` = **95. percentyl (`P95`)** rozkładu na zaakceptowanych parach (gwarantuje <= 5% fałszywych ostrzeżeń na poziomie akceptacji człowieka), z bezpiecznymi granicami klamrowymi `[1.2, 2.5]`.
4. Dla nowych głosów z `N < 15` (np. dodatek `thief-ttm`) zastosuj agregowany baseline `GLOBAL_DEFAULT` policzony ze wszystkich zaakceptowanych par w repo.
5. Opcjonalny sanity-check: jeśli dla głosu istnieją pary `flagged`, skrypt raportuje rozdzielczość (`recall` ostrzeżeń na `flagged` vs `false warning rate` na `reviewed`).
6. Wynik zapisywany jest do `dub_work/qa_baselines.json`.

---

## 9. Plan wdrożenia, migracji i pilotażu

### 9.1 Migracja istniejących danych (bezstratna)
1. **`PHONETIC_EQUIVALENTS` (`scripts/audit_whisper.py`) + `PHONETIC_RULES` (`scripts/dub_voices.py`) + notki TTS z `GLOSSARY.md`** („Garecie”, „Kati”/„Katim”, „Holera”, „kref” dla `Hammer2`):
   - przeniesione skryptem/inicjalizacją do `dub_work/tts_lexicon.json` ze statusem `approved`,
   - `scripts/audit_whisper.py` przełącza się na wspólny moduł `scripts/dub_pipeline/lexicon.py` (z zachowaniem pełnej kompatybilności CLI),
   - z `GLOSSARY.md` usuwane są wyłącznie szczegóły techniczne TTS przeniesione do `tts_lexicon.json` (po zatwierdzeniu przez człowieka w osobnym PR/commicie).
2. **`dub_work/review_state.json` i `dub_work/batch_queue.json`**: brak migracji destrukcyjnej — pierwsze uruchomienie `dub_reconcile` tworzy `dub_work/pipeline_state.json` na bazie istniejących plików stanu.

### 9.2 Kolejność wdrożenia (tickety implementacyjne)
1. **Fundament konfiguracji, leksykonu TTS i wspólnej normalizacji** (`config.py`, `lexicon.py`, inicjalny `dub_work/tts_lexicon.json`, podpięcie `audit_whisper.py` + testy).
2. **Stan pipeline'u, `reconcile`, kolejka paczek i łańcuch KEX** (`state.py`, `kex_postprocess.py`, zachowanie pól AI w `batch_queue.py` + testy regresji).
3. **3-warstwowy silnik QA + kalibracja baseline'ów** (`qa_engine.py`, `scripts/calibrate_qa_thresholds.py`, Golden WAVs + testy, pierwsza kalibracja `dub_work/qa_baselines.json` na `review_state.json`).
4. **Klient ElevenLabs v4/v4_turbo + `FakeTTSClient`** (`tts_client.py` z egzekwowaniem wspieranych parametrów z #50 + testy).
5. **Integracja TUI `scripts/review_wavs.py`** (badge'e `[AI✓]`/`[AI!]`, panel kandydata, klawisz `C` do odsłuchu surowych kandydatów z `candidates/` + testy).
6. **Serwer MCP (`scripts/dub_mcp_server.py`) + Reusable Skill (`.agents/skills/dub-qa-pipeline/SKILL.md`)** (8 narzędzi MCP, testy kontraktu in-memory, dokumentacja konfiguracji MCP).
7. **Pilotaż E2E na pierwszym głosie (`Hammer3`)**:
   - `Hammer3` ma aktywne `flagged` linie w `review_state.json`, skonfigurowany `sound_profile` (`cave_v2`) oraz istniejące zaakceptowane linie — idealny przypadek testowy.
   - Przeprowadzenie 2–3 paczek po 5 linii (łącznie 10–15 linii) z pełną pętlą `agy → QA → review_wavs.py --batch (w tym test klawisza C) → reconcile`.
   - Weryfikacja: 0 nadpisanych linii `human_accepted`, 0 błędów `apply_atempo.py --verify`, poprawna promocja wpisów `tts_lexicon.json`, akceptowalny poziom fałszywych alarmów QA.
