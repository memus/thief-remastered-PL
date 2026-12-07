# Inwentaryzacja tekstur map misji w KPF, formatów plików i mechanizmu ładowania w KEX

Badanie dla zgłoszenia [#20](https://github.com/memus/thief-remastered-PL/issues/20) (część mapy [#19](https://github.com/memus/thief-remastered-PL/issues/19)).

## Źródła pierwotne

- Katalog gry: `/home/Gry/steamapps/common/Thief The Dark Project Remastered/` (ścieżka domyślna `DEFAULT_GAME_DIR` w [`scripts/sync_loc.py`](../../scripts/sync_loc.py) i [`scripts/dub_voices.py`](../../scripts/dub_voices.py)).
- Archiwa KPF w katalogu gry:
  - `base.kpf` (596 824 567 B) — silnik KEX, definicje UI RML/RCSS, ramki menu, pliki lokalizacyjne, konfiguracje `defaults/*.cfg` / `defaults/*.ini`.
  - `thief.kpf` (666 366 061 B) — oryginalne zasoby *Thief Gold* (tekstury map `.PCX`, regiony automapy `.BIN`, misje `miss*.mis`).
  - `mods/thiefee.kpf` (1 364 347 841 B) — oficjalny pakiet ulepszonej grafiki (*Enhanced Edition* / „Remastered Graphics”), zawierający zremasterowane tekstury map `.dds`.
  - `thiefee.kpf` w katalogu głównym (21 423 566 B) — definicje czcionek i pliki `.STR` (brak tekstur map).
  - `mods/t1fixed.kpf` (451 610 462 B) — brak plików `intrface/` i tekstur map.
- Plik wykonywalny silnika: `Thief1Remastered.exe`.
- Baza nazw misji: [`reference/loc_english.txt`](../../reference/loc_english.txt) (`[intrface/newgame]`, linie 3003–3019).

---

## 1. Zestawienie plików tekstur map (podstawka + Thief Gold)

W archiwach gry występują **dwa równoległe zestawy tekstur map misji**:

1. **Zestaw oryginalny (`thief.kpf`)** — klasyczne 8-bitowe pliki `.PCX` (paletowe, 1 płaszczyzna, 8 bpp, kompresja RLE, bez kanału alfa i bez mipmap):
   - Strony bazowe mapy (`PAGE00x.PCX` / `page00x.pcx`): **552×360 px**.
   - Nakładki odwiedzonych obszarów automapy (`P00xR00y.PCX`): 8-bitowe wycinki `.PCX` o wymiarach odpowiadających prostokątom z pliku `P00xRA.BIN` (rekordy po 4×`int16` little-endian: `x1, y1, x2, y2`).
2. **Zestaw zremasterowany (`mods/thiefee.kpf`)** — aktywny domyślnie w grze (opcja *Remastered Graphics* / `thiefee = 1` w `menu/options_game.rml` oraz `mod_path` w `defaults/cam_mod.ini`):
   - Format: **DDS z nagłówkiem DX10**, kompresja **`DXGI_FORMAT_BC7_UNORM` (98)**, **kanał alfa (`alpha=True`)**.
   - Strony bazowe mapy (`PAGE00x.dds` / `page00x.dds`): **2208×1440 px** (dokładnie **4×** rozdzielczości oryginału 552×360 px), **12 poziomów mipmap**, stały rozmiar pliku **4 240 500 B**.
   - Nakładki automapy (`P00xR00y.dds`): przeskalowane 4×, o wymiarach wyrównanych do wielokrotności 4 px (wymóg kompresji blokowej BC7; `Thief1Remastered.exe` loguje błąd `kexImagePolicyDDS::Read: Compressed image width/height not in multiples of 4` przy naruszeniu tego warunku), **8–10 poziomów mipmap**.

### Różnice strukturalne między `thief.kpf` a `mods/thiefee.kpf`

- **Podkatalog `english/`**: w `thief.kpf` misje `miss9` i `miss14` leżą bezpośrednio w `intrface/miss9/` i `intrface/miss14/` (bez `english/`), natomiast pozostałe misje w `intrface/miss<N>/english/` (z niejednolitą wielkością liter: `Miss10`, `MISS13`–`MISS17`). W `mods/thiefee.kpf` **wszystkie** misje (`miss1`–`miss7`, `miss9`–`miss17`) znajdują się jednolicie w `intrface/miss<N>/english/`.
- **Braki / pliki nadmiarowe**:
  - `miss8` nie istnieje w żadnym archiwum (wycięta misja z okresu produkcji *Thief*).
  - `miss15/english/page000.pcx` w `thief.kpf` jest identycznym binarnie duplikatem `PAGE002.PCX` (MD5 `5694b6ba1a1143852b3bdb7f0942347c`) i nie jest używany (`miss15.mis` ma `MAP_MIN_PAGE = 1`, `MAP_MAX_PAGE = 7`). Brak go w `mods/thiefee.kpf`.
  - `miss16/english/page004.pcx` w `thief.kpf` nie ma odpowiadającego `P004RA.BIN` i nie występuje w `mods/thiefee.kpf`.
  - `miss13` w `thief.kpf` ma `p000ra.BIN` (8 B), którego brak w `mods/thiefee.kpf` (strona `Page000.dds` jest obecna).
  - `miss18` (*Blooper Reel*, bonusowa misja w *Thief Gold* z duplikatem map z `miss2`) występuje wyłącznie w `thief.kpf` (brak w `mods/thiefee.kpf`).

### Pełna tabela misji (podstawka + Thief Gold)

| Misja | Tytuł EN (`loc_english.txt`) | Ścieżka w `mods/thiefee.kpf` | Strony w `mods/thiefee.kpf` (`.dds`, 2208×1440) | Nakładki / `.BIN` w `thiefee.kpf` | Uwagi względem `thief.kpf` (`.PCX`, 552×360) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `miss1` | *A Keeper's Training* | `intrface/miss1/english/` | 1 (`PAGE001.dds`) | 4 / 1 (`P001RA.BIN`) | Identyczna struktura (`PAGE001.PCX`) |
| `miss2` | *Lord Bafford's Manor* | `intrface/miss2/english/` | 2 (`PAGE001`–`PAGE002.dds`) | 30 / 2 | Identyczna struktura |
| `miss3` | *Break from Cragscleft Prison* | `intrface/miss3/english/` | 3 (`PAGE001`–`PAGE003.dds`) | 24 / 3 | Identyczna struktura (`MAP_MIN=1`, `MAP_MAX=3`) |
| `miss4` | *Down in the Bonehoard* | `intrface/miss4/english/` | 1 (`page001.dds`) | 7 / 1 | Identyczna struktura (`MAP_MIN=1`, `MAP_MAX=1`) |
| `miss5` | *Assassins* | `intrface/miss5/english/` | 2 (`PAGE001`–`PAGE002.dds`) | 25 / 2 | Identyczna struktura |
| `miss6` | *The Sword* | `intrface/miss6/english/` | 1 (`PAGE001.dds`) | 6 / 1 | Identyczna struktura |
| `miss7` | *The Haunted Cathedral* | `intrface/miss7/english/` | 1 (`PAGE001.dds`) | 4 / 1 | `thief.kpf` ma dodatkowo `KEEPMAP.PCX`, `P001RA.PCX`, `P001RB.PCX` |
| `miss9` | *The Lost City* | `intrface/miss9/english/` | 1 (`PAGE001.dds`) | 14 / 1 | W `thief.kpf` bez `english/` + ma `P001RA.PCX`, `P001RB.PCX` |
| `miss10` | *Undercover* | `intrface/miss10/english/` | 4 (`PAGE001`–`PAGE004.dds`) | 28 / 3 | `MAP_MIN=1`, `MAP_MAX=4`; strona 4 bez nakładek |
| `miss11` | *Return to the Cathedral* | `intrface/miss11/english/` | 2 (`PAGE001`–`PAGE002.dds`) | 22 / 2 | Identyczna struktura |
| `miss12` | *Escape!* | `intrface/miss12/english/` | 1 (`PAGE001.dds`) | 7 / 1 | Identyczna struktura |
| `miss13` | *Strange Bedfellows* | `intrface/miss13/english/` | 7 (`Page000`–`PAGE006.dds`) | 42 / 6 | W `thief.kpf`: 43 nakładki i 7 `.BIN` (jest `p000ra.BIN`) |
| `miss14` | *Into The Maw of Chaos* | `intrface/miss14/english/` | 1 (`PAGE001.dds`) | 4 / 1 | W `thief.kpf` bez `english/` |
| `miss15` | *Thieves' Guild* (TG) | `intrface/miss15/english/` | 7 (`PAGE001`–`PAGE007.dds`) | 13 / 7 | `MAP_MIN=1`, `MAP_MAX=7`; `thief.kpf` ma nadmiarowy `page000.pcx` |
| `miss16` | *The Mage Towers* (TG) | `intrface/miss16/english/` | 3 (`PAGE001`–`PAGE003.dds`) | 17 / 3 | `thief.kpf` ma dodatkowo `page004.pcx` (bez `.BIN`) |
| `miss17` | *Song of the Caverns* (TG) | `intrface/miss17/english/` | 5 (`PAGE001`–`PAGE005.dds`) | 10 / 5 | Identyczna struktura |
| `miss18` | *Blooper Reel* (TG bonus) | *brak w `thiefee.kpf`* | 0 | 0 / 0 | W `thief.kpf`: 2 strony (`PAGE001`–`PAGE002.PCX`, kopia `miss2`), 30 nakładek, 2 `.BIN` |

Łącznie dla misji fabularnych podstawki i *Thief Gold* (`miss1`–`miss7`, `miss9`–`miss17`): **39 stron mapy** w `mods/thiefee.kpf` (oraz powiązane nakładki `P00xR00y.dds`, które przy zmianie układu lub wyglądu mapy również muszą pozostać spójne z warstwą bazową `PAGE00x.dds`).

### Pozostałe tekstury map w świecie gry i plikach pomocniczych

- `books/keepmap/english/Book.dds` (`mods/thiefee.kpf`, 1280×960, BC7_UNORM, 11 mips) / `books/keepmap/english/Book.pcx` (`thief.kpf`) — obiekt mapy Strażników otwieranej jako księga w grze (oraz `BOOKR000`–`BOOKR003.dds`, 64×64).
- `fam/_ND/Ruined/KEEPMAPT.dds` (`mods/thiefee.kpf`, 512×512, BC7_UNORM, 10 mips) / `fam/Ruined/KEEPMAPT.PCX` (`thief.kpf`) — tekstura mapy jako obiektu w świecie 3D.
- `intrface/MAP.PCX`, `intrface/amappal.pcx` (640×480, 8bpp) oraz `intrface/MAPR.BIN` (40 B) w `thief.kpf` — pozostałości po starym interfejsie Dark Engine.

---

## 2. Mechanizm ładowania i nadpisywania w silniku KEX (`-local`)

Analiza `defaults/cam_mod.ini`, `defaults/darkinst.cfg` (wewnątrz `base.kpf`) oraz `Thief1Remastered.exe` wykazuje:

1. **Kolejność przeszukiwania zasobów (`defaults/cam_mod.ini`)**:
   ```ini
   uber_mod_path ./res+kpf:/ubermod
   mod_path kpf:/mods/t1rsfx+kpf:/mods/thiefee+kpf:/mods/t1fixed
   ```
   Pełna kolejność: `uber_mod_path -> FM dir -> mod_path -> resname_base (.+kpf:)`. Flaga `-local` montuje fizyczny katalog `local/` przez `kexPakFileLocal::AddPhysicalDirectory` na szczycie wirtualnego systemu plików KEX, nadpisując zasoby z `base.kpf`, `thief.kpf` i `mods/*.kpf`.
2. **Rozwiązywanie ścieżek map w `Thief1Remastered.exe`**:
   - Silnik konstruuje ścieżki bez rozszerzenia wewnątrz `intrface/miss{}`: `{}/page{:03d}`, `{}/p{:03d}r{:03d}`, `{}/p{:03d}ra`.
   - Rozszerzenie (`.dds` vs `.pcx`) dobiera mechanizm zasobów (`legacy_image_type_prio` + loader KEX); przy aktywnym `thiefee` ładowane są pliki `.dds` z `mods/thiefee.kpf`.
3. **Obsługa podkatalogów językowych (`$kexlang`)**:
   - `defaults/darkinst.cfg` definiuje `language $kexlang`, a `Thief1Remastered.exe` zawiera ciągi `$kexlang`, `$kexlang/` oraz `;english;`.
   - Mechanizm ten jest już używany przez repozytorium dla czcionek ksiąg (`local/books/<styl>/pl/TEXTFONT.FON`, gdzie `g_language = "pl"` z [`local/localization/loc_polish.txt`](../../local/localization/loc_polish.txt)) oraz przez oficjalną paczkę `thiefee.kpf` (`intrface/ja/SMALFONT.FON`, `intrface/zh-Hans/...`, `intrface/zh-Hant/...`).
   - **Wniosek dla prototypu (#22)**: Docelową ścieżką nieinwazyjną jest `local/intrface/miss<N>/pl/PAGE00x.dds` (oraz odpowiednie `P00xR00y.dds`), co ogranicza nadpisanie wyłącznie do języka polskiego (`g_language = "pl"`). Należy to potwierdzić empirycznie w teście w grze (#22), ponieważ w przypadku braku przeszukiwania `pl/` dla `intrface/miss<N>/` alternatywą byłoby nadpisanie bezpośredniej ścieżki `local/intrface/miss<N>/english/PAGE00x.dds`.

---

## 3. Powiązane pliki konfiguracyjne i UI map w KEX (`base.kpf`)

- **Definicje ekranów RML**:
  - `menu/pre_map.rml` — ekran mapy przed misją (`<thief_map/>`, `thief.map_refresh()`, `gscript.cycle_map()`, `gscript.on_map_keydown()`).
  - `menu/sim_map.rml` — zakładka mapy w menu pauzy podczas misji.
  - `menu/tpl_sim.rml` — szablon menu pauzy z przyciskami i podpowiedziami (`$sim:map`, `$map:mapCursor`, `$map:addNote`, `$map:clearNote`).
  - `menu/lua/gscript.lua` — obsługa przełączania stron (`thief.map_get_page()`, `thief.map_get_page_range()`, `thief.map_set_page()`, `thief.map_refresh()`, `thief.sfx_play("pageturn")`).
- **Arkusze stylów RCSS**:
  - `menu/rcss/map.rcss` i `menu/rcss/sim_map.rcss` — narzucają proporcje elementu `<thief_map>` zgodne z bazowymi teksturami: `/* Must be multiple of 552x360 */` (`1204dp × 785dp` w odprawie, `1208dp × 788dp` / `985dp × 642dp` w pauzie).
- **Tekstury ramek i kursora UI (`base.kpf`, wszystkie `DX10:BC7_UNORM`, `alpha=True`)**:
  - `menu/assets/cursor_map.dds` (128×128, 8 mipmap).
  - `menu/assets/menu_fg_briefing_map.dds` (1368×1016) i `@2x.dds` (2740×2036) + warianty `_empty`.
  - `menu/assets/menu_fg_pause_map_16-10.dds` (1736×1024) i `@2x.dds` (3456×2040) + `_empty`.
  - `menu/assets/menu_fg_pause_map_4-3.dds` (1440×1024) i `@2x.dds` (2880×2040) + `_empty`.
- **Czcionka notatek gracza na mapie**: `Thief1Remastered.exe` wskazuje na `fonts/Caveat-Regular.ttf` (dla zapisów alfabetem łacińskim).
- **Pliki tekstowe i konfiguracja Dark Engine**: `intrface/english/MAP.STR`, `intrface/english/AUTOMAP.STR` (etykiety UI już obsługiwane przez `loc_polish.txt`) oraz `defaults/dark.cfg` (`rect_map 3,4,2,1,0`, `map_font_normal fontaa20`).
