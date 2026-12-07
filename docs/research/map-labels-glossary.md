# Spis napisów na mapach misji (podstawka + Thief Gold) i powiązanie z `GLOSSARY.md` / `loc_polish.txt`

Badanie dla zgłoszenia [#21](https://github.com/memus/thief-remastered-PL/issues/21) (część mapy [#19](https://github.com/memus/thief-remastered-PL/issues/19)).

## Źródła pierwotne

- Tekstury map zremasterowanych (aktywne domyślnie): `/home/Gry/steamapps/common/Thief The Dark Project Remastered/mods/thiefee.kpf` (`intrface/miss<N>/english/PAGE00x.dds`, 2208×1440, DX10 `BC7_UNORM`).
- Słownik kanoniczny: [`GLOSSARY.md`](../../GLOSSARY.md).
- Polskie tłumaczenie gry: [`local/localization/loc_polish.txt`](../../local/localization/loc_polish.txt) (tytuły misji, cele, księgi, notatki i napisy dialogowe).
- Baza angielska: [`reference/loc_english.txt`](../../reference/loc_english.txt).

---

## Podsumowanie

1. **Liczba stron map**: w `mods/thiefee.kpf` znajduje się fizycznie **42 pliki stron map** dla 16 misji fabularnych (`miss1`–`miss7`, `miss9`–`miss17`). *(W zgłoszeniu #20 podano 39, lecz `miss13` ma 7 stron `Page000`–`PAGE006`, a `miss15` 7 stron `PAGE001`–`PAGE007`, co daje łącznie 42 strony.)*
2. **Strony bez napisów do tłumaczenia (4 strony)**: `miss9/PAGE001` (piktogramy), `miss11/PAGE001` (czysty plan), `miss13/PAGE005` (czysty szkic jaskiń), `miss14/PAGE001` (szkic z nieczytelnymi runami).
3. **Duplikaty między misjami** (identyczne plansze bazowe, które po przetłumaczeniu można powielić):
   - `miss6/PAGE001` ↔ `miss12/PAGE001` (*Constantine's Mansion*)
   - `miss10/PAGE001`–`PAGE003` ↔ `miss13/PAGE001`–`PAGE003` (*Upper Floor*, *Lower Floor*, *Basement*)
   - `miss10/PAGE004` ↔ `miss13/Page000` (*Location Unknown*)
   - `miss18` (*Blooper Reel*, wyłącznie `.PCX` w `thief.kpf`) ↔ kopia `miss2` (*Lord Bafford's Manor*).
4. **Spis napisów poniżej** zawiera wszystkie widoczne napisy tekstowe (nazwy pomieszczeń, lokacji, tytuły pięter, legendy, kierunkowskazy, adnotacje odręczne) wraz z powiązaniem do `GLOSSARY.md` i `loc_polish.txt` oraz propozycją tłumaczenia tam, gdzie brak gotowego odpowiednika.

---

## Spis napisów per misja i strona

Legenda statusu:
- **Kanoniczne (`GLOSSARY.md` / `loc_polish.txt`)** — termin występuje wprost w słowniku lub w tłumaczeniu gry (podano źródło i numer linii).
- **Propozycja (nowe)** — termin występuje wyłącznie na mapie lub nie ma ustalonego kanonu w `GLOSSARY.md`.

### `miss1` — *A Keeper's Training* (*Szkolenie Opiekuna*, `loc_polish.txt:3004`)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `KEEPER COMPOUND` | **Siedziba Opiekunów** (lub **Ośrodek Opiekunów**) | Nowe (*Opiekunowie* w `GLOSSARY.md:17`; *Keeper* → *Opiekun* w `loc_polish.txt:3004`) |
| `COURTYARD` | **Dziedziniec** | Propozycja (nowe) |
| `TRAINING HALLS` | **Sale treningowe** (lub **Sale szkoleniowe**) | Propozycja (`loc_polish.txt:2460` używa *szkoleniowe*) |
| `OBSTACLE COURSE` | **Tor przeszkód** | Propozycja (nowe) |
| `LIBRARY` | **Biblioteka** | Kanoniczne (np. `loc_polish.txt:2731` *biblioteki*) |

---

### `miss2` — *Lord Bafford's Manor* (*Dwór lorda Bafforda*, `loc_polish.txt:3005`)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `BAFFORD MANSION 1st Floor` | **Dwór Bafforda — Parter** (lub **1. piętro**) | `loc_polish.txt:3005` (*Dwór lorda Bafforda*), `loc_polish.txt:2614` (*we dworze*) — zob. decyzja dot. numeracji pięter |
| `WATCH FOR INTERIOR PATROLS!` | **Uwaga na patrole wewnątrz!** | Propozycja (nowe) |
| `FRONT ENTRANCE` | **Główne wejście** | Propozycja (`loc_polish.txt:2465` *głównym wejściem*) |
| `HEAVILY GUARDED!!` | **Silnie strzeżone!!** | Propozycja (nowe) |
| `DO NOT TRY FRONTAL ASSAULT!` | **Nie próbuj ataku od frontu!** | Propozycja (nowe) |
| `ARROW CACHE - PICK UP EN ROUTE` | **Składzik strzał — zgarnij po drodze** | Propozycja (nowe) |
| `To 2nd Floor` (×2) | **Na piętro** / **Na 2. piętro** | Propozycja (zależnie od konwencji pięter) |
| `EXIT TO STREET?` | **Wyjście na ulicę?** | Propozycja (nowe) |
| `Interior Courtyard (POOL)` | **Wewnętrzny dziedziniec (BASEN)** | Propozycja (nowe) |
| `ONE GUARD` | **Jeden strażnik** | Propozycja (nowe) |
| `WELL` | **Studnia** | Kanoniczne (`loc_polish.txt:2614` *studnia na tyłach*) |
| `(WELL LEADS TO BASEMENT VIA WATERWAY)` | **(Studnia prowadzi do piwnicy kanałem wodnym)** | Propozycja (nowe) |
| `BASEMENT ENTRANCE` | **Wejście do piwnicy** | Propozycja (nowe) |
| `(BASEMENT)` | **(Piwnica)** | Propozycja (nowe) |

**`PAGE002.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `BAFFORD MANSION 2nd Floor` | **Dwór Bafforda — Piętro** (lub **2. piętro**) | Jak wyżej |
| `WATCH FOR INTERIOR PATROLS!` | **Uwaga na patrole wewnątrz!** | Propozycja (nowe) |
| `TO FIRST FLOOR` | **Na parter** (lub **Na 1. piętro**) | Propozycja (nowe) |
| `THRONE ROOM (ScepTRE?)` | **Sala tronowa (Berło?)** | `loc_polish.txt:2616` (*berło*) |

---

### `miss3` — *Break from Cragscleft Prison* (*Ucieczka z więzienia Cragscleft*, `loc_polish.txt:3006`)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `CRAGSCLEFT PRISON` | **Więzienie Cragscleft** | Kanoniczne (`GLOSSARY.md:73`, `loc_polish.txt:3023`) |
| `BARRACKS + OFFICERS QUARTERS` | **Koszary + kwatery oficerów** | Propozycja (nowe) |
| `PRISON` | **Więzienie** | Kanoniczne (`loc_polish.txt:2631`) |
| `FACTORY` | **Fabryka** | Kanoniczne (`loc_polish.txt:2631` *fabrykę*) |
| `MINES` | **Kopalnie** | Kanoniczne (`loc_polish.txt:2631` *kopalnie*) |

**`PAGE002.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `CAREFUL GUARD STATIONS!` | **Uwaga, posterunki straży!** | Propozycja (nowe) |
| `TO PRISON` | **Do więzienia** | Kanoniczne (`loc_polish.txt:2631`) |
| `CONTROL ROOM` | **Sterownia** | Propozycja (nowe) |
| `MACHINE ROOMS` | **Maszynownie** | Propozycja (nowe) |
| `POWER STATION` | **Elektrownia** (lub **Stacja zasilania**) | Propozycja (`loc_polish.txt:1753,1756` używa *sieć zasilania*) |
| `STOREROOMS` | **Magazyny** | Propozycja (nowe) |
| `TO MINES` | **Do kopalń** | Kanoniczne (`loc_polish.txt:2631`) |
| `FACTORY` | **Fabryka** | Kanoniczne (`loc_polish.txt:2631`) |
| `FREIGHT ELEVATOR` | **Winda towarowa** | Propozycja (nowe) |
| `X = WORKER` | **X = robotnik** | Propozycja (nowe) |

**`PAGE003.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `LEVEL 1` | **Poziom 1** | Propozycja (nowe) |
| `LEVEL 2` | **Poziom 2** | Propozycja (nowe) |
| `TO BARRACKS & OFFICERS' QUARTERS` | **Do koszar i kwater oficerów** | Propozycja (nowe) |
| `YARD` | **Dziedziniec** | Propozycja (nowe) |
| `GUARDS` | **Strażnicy** | Kanoniczne (`GLOSSARY.md:19`) |
| `1`, `2`, `3`, `4` (numery bloków cel na obu poziomach) | `1`, `2`, `3`, `4` (bez zmian) | `loc_polish.txt:1633` (*w czwartym bloku cel*) |

---

### `miss4` — *Down in the Bonehoard* (*W głębi Kościanego Skarbca*, `loc_polish.txt:3007`)

**`page001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `QUINTUS FAMILY ??` | **Ród Kwintusa??** | Kanoniczne (`GLOSSARY.md:43,85`, `loc_polish.txt:1670,1673`) |
| `MARAD FAMILY` | **Ród Marada** | Kanoniczne (`loc_polish.txt:1663–1664` `[books/m4marad]` *MARAD*) |
| `"HALLS OF ECHOING REPOSE"` | **„Sale Odbrzmiewającego Spoczynku”** | Propozycja (nowe; w `loc_polish.txt:1636` brak tej nazwy własnej) |
| `HAMMERITE CRYPTS` | **Krypty Młotowców** | Kanoniczne (`GLOSSARY.md:9`) |
| `UPPER VAULTS (NORTH)` | **Górne krypty (północ)** | Propozycja (nowe) |
| `UPPER VAULTS (SOUTH)` | **Górne krypty (południe)** | Propozycja (nowe) |
| `HOLY WATER ?` | **Woda święcona?** | Kanoniczne (`GLOSSARY.md:149`) |
| `MERCHANTS` | **Kupcy** | Propozycja (nowe) |
| `ALARUS EXTENTION` *(pisownia oryg. Extention)* | **Skrzydło Alarusa** (lub **Przybudówka Alarusa**) | `loc_polish.txt:1650–1651` (`[books/m4alarus]` *ALARUS*) |
| `EDINE WING` | **Skrzydło Edine** | `loc_polish.txt:1653–1654` (`[books/m4edine]` *EDINE*) |
| `(NOBLE HOUSES)` | **(Rody szlacheckie)** | Propozycja (nowe) |
| `PROBABLY INACCESSIBLE` | **Prawdopodobnie niedostępne** | Propozycja (nowe) |
| `ENTRANCE` | **Wejście** | Propozycja (nowe) |

---

### `miss5` — *Assassins* (*Zabójcy*, `loc_polish.txt:3008`)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `OLD QUARTER` | **Stara Dzielnica** | Kanoniczne (`GLOSSARY.md:57`) |
| `HIGHTOWNE` | **Hightowne** *(nazwa własna)* lub propozycja spolszczenia | Nowe — brak w `loc_polish.txt` i `GLOSSARY.md` (wymaga decyzji) |
| `NEW MARKET` | **New Market** | Kanoniczne (`loc_polish.txt:5331`: *„w New Market”*) |
| `DOWN TOWNE` | **Downtowne** *(nazwa własna)* | Nowe — w `reference/loc_english.txt:1919` występuje *Downtowne Temple* (wymaga decyzji) |
| `HOME TURF` | **Moja dzielnica** (lub **Własny teren**) | `loc_polish.txt:2689` (*„Wróć bezpiecznie do swojej dzielnicy”*) |

**`PAGE002.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `FIRST FLOOR` | **Parter** (lub **1. piętro**) | Zob. decyzja dot. numeracji pięter |
| `SECOND FLOOR` | **Piętro** (lub **2. piętro**) | Zob. decyzja dot. numeracji pięter |
| `BASEMENT` | **Piwnica** | Propozycja (nowe) |
| `RAMIREZ MANSION` | **Posiadłość Ramireza** | Kanoniczne (`loc_polish.txt:2677–2683` *posiadłości Ramireza*; `GLOSSARY.md:39`) |
| `GATEHOUSE + MAIN ENTRANCE` | **Kordegarda + główne wejście** (lub **Bramnica + główne wejście**) | Propozycja (nowe) |
| `GUARDS!` | **Strażnicy!** | Kanoniczne (`GLOSSARY.md:19`) |

---

### `miss6` — *The Sword* (*Miecz*, `loc_polish.txt:3009`) oraz `miss12` — *Escape!* (*Ucieczka!*, `loc_polish.txt:3014`)

*(Uwaga: `miss6/PAGE001.dds` i `miss12/PAGE001.dds` to identyczna mapa posiadłości Konstantyna.)*

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `CONSTANTINE'S MANSION` | **Posiadłość Konstantyna** | Kanoniczne (`GLOSSARY.md:43`, `loc_polish.txt:2493` *z posiadłości Konstantyna*) |
| `GARDEN?` | **Ogród?** | Propozycja (nowe) |
| `INSIDE?` | **Wnętrze?** | Propozycja (nowe) |
| `BALCONY` | **Balkon** | Propozycja (nowe) |
| `OUTSIDE WALL` | **Mur zewnętrzny** | Propozycja (nowe) |
| `COURTYARD` | **Dziedziniec** | Propozycja (nowe) |
| `MAIN GATE` | **Główna brama** | Propozycja (nowe) |
| `FRONT DOOR` | **Frontowe drzwi** | Propozycja (nowe) |
| `3RD FLOOR` | **3. piętro** (lub **2. piętro**, zależnie od konwencji) | Zob. decyzja dot. numeracji pięter |
| `2ND FLOOR` | **2. piętro** (lub **1. piętro**) | Zob. decyzja dot. numeracji pięter |
| `1ST FLOOR` | **1. piętro** (lub **Parter**) | Zob. decyzja dot. numeracji pięter |

---

### `miss7` — *The Haunted Cathedral* (*Nawiedzona Katedra*, `loc_polish.txt:3010`)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `WALL` | **Mur** | Propozycja (nowe) |
| `DE PERRIN ST.` | **ul. de Perrin** (lub **de Perrin St.**) | `loc_polish.txt:1769` (*niedaleko ulicy de Perrin*) |
| `MARKET ST.` | **Market Street** (lub **ul. Market**) | `loc_polish.txt:1753` (*przy Market Street*) |
| `AULDALE ST.` | **Auldale St.** (lub **ul. Auldale**) | Nowe — brak w `loc_polish.txt` i `GLOSSARY.md` (wymaga decyzji) |
| `RUBIN ST.` | **Rubin St.** (lub **ul. Rubin**) | `loc_polish.txt:1756` (*południowej Rubin St.*) |
| `CATHEDRAL ST.` | **Cathedral Street** (lub **ul. Katedralna**) | `loc_polish.txt:1768` (*na Cathedral Street*) |

---

### `miss9` — *The Lost City* (*Zaginione Miasto*, `loc_polish.txt:3011`)

**`PAGE001.dds`**: *Brak napisów tekstowych* — mapa piktograficzna (symbole budynków, fal, ognia, ptaka). Nie wymaga tłumaczenia.

---

### `miss10` — *Undercover* (*Pod przykrywką*, `loc_polish.txt:3012`) oraz `miss13` — *Strange Bedfellows* (*Dziwni sojusznicy*, `loc_polish.txt:3015`)

*(Uwaga: `miss10/PAGE001–004` są identyczne z `miss13/PAGE001–003` oraz `miss13/Page000`.)*

**`miss10/PAGE001.dds` (= `miss13/PAGE001.dds`)**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `UPPER FLOOR` | **Górne piętro** (lub **Piętro**) | Propozycja (nowe) |
| `map prepared by RS` | **mapę sporządził RS** | Propozycja (nowe; inicjały `RS` do zachowania) |
| `MAIN CHAPEL` | **Główna kaplica** | Propozycja (nowe) |
| `LIBRARY` | **Biblioteka** | Kanoniczne |
| `RELIQUARY` | **Relikwiarz** | Kanoniczne (`loc_polish.txt:2470–2471` *z relikwiarza*) |
| `BARRACKS` (×2) | **Koszary** | Propozycja (nowe) |
| `FRONT GATE` | **Brama główna** | Propozycja (nowe) |
| `STREETS` (×2) | **Ulice** | Propozycja (nowe) |

**`miss10/PAGE002.dds` (= `miss13/PAGE002.dds`)**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `LOWER FLOOR` | **Dolne piętro** (lub **Parter**) | Propozycja (nowe) |
| `map prepared by RS` | **mapę sporządził RS** | Propozycja (nowe) |
| `NOVICES` (×2) | **Nowicjusze** | Kanoniczne (`loc_polish.txt:1238` *Nowicjuszom*) |
| `SPARRING ROOM` | **Sala ćwiczeń** (lub **Sala sparingowa**) | Propozycja (nowe) |
| `GRAVEYARD` | **Cmentarz** | Kanoniczne (`loc_polish.txt:1352` *cmentarza*) |
| `PRIEST'S QUARTERS` (×2) | **Kwatery kapłanów** | `loc_polish.txt:1239` (*kwater innych Kapłanów*) |
| `GARDEN` | **Ogród** | Propozycja (nowe) |
| `STORAGE` | **Magazyn** (lub **Składzik**) | Propozycja (nowe) |
| `DINING ROOM` | **Jadalnia** (lub **Refektarz**) | Propozycja (nowe) |
| `HIGH PRIEST?` | **Arcykapłan?** | Kanoniczne (`loc_polish.txt:1239,2497` *Arcykapłan*) |

**`miss10/PAGE003.dds` (= `miss13/PAGE003.dds`)**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `BASEMENT` | **Piwnica** (lub **Podziemia**) | Propozycja (nowe) |
| `map prepared by RS` | **mapę sporządził RS** | Propozycja (nowe) |
| `KITCHEN` | **Kuchnia** | Propozycja (nowe) |
| `STORAGE` (×2) | **Magazyn** | Propozycja (nowe) |
| `INQUISITOR` | **Inkwizytor** | Kanoniczne (`loc_polish.txt:1642` *Brat Inkwizytor*) |

**`miss10/PAGE004.dds` (= `miss13/Page000.dds`)**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `LOCATION UNKNOWN` | **Położenie nieznane** (lub **Lokalizacja nieznana**) | Propozycja (nowe) |

**`miss13/PAGE004.dds`** *(tylko `miss13`)*

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `SIEGE WINDOW` | **Okno oblężnicze** (lub **Wyłom oblężniczy**) | `loc_polish.txt:2500` (*oblężenie*) |

**`miss13/PAGE005.dds`** *(tylko `miss13`)*: *Brak napisów tekstowych* — czysty szkic jaskiń.

**`miss13/PAGE006.dds`** *(tylko `miss13`)*

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `DOCK` | **Przystań** | Propozycja (nowe) |
| `TO LOWER` | **Na dół** (lub **Na dolny poziom**) | Propozycja (nowe) |
| `TO RIVER` | **Do rzeki** | Propozycja (nowe) |
| `TO UPPER` | **Na górę** (lub **Na górny poziom**) | Propozycja (nowe) |

---

### `miss11` — *Return to the Cathedral* (*Powrót do Katedry*, `loc_polish.txt:3013`)

**`PAGE001.dds`**: *Brak napisów tekstowych* — czysty plan katedry.

**`PAGE002.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `CEMETERY` | **Cmentarz** | Kanoniczne (`loc_polish.txt:1352`) |
| `ST. TENNOR'S` | **Św. Tennora** | Kanoniczne (`loc_polish.txt:1372`) |
| `ST. VALE'S` | **Św. Vale’a** | Kanoniczne (`loc_polish.txt:1381`) |
| `CLOISTER GATE` | **Brama krużganków** | Kanoniczne (`loc_polish.txt:1322,1325` *brama krużganków*) |
| `ST. JENEL'S` | **Św. Jenela** | Kanoniczne (`loc_polish.txt:1340`) |
| `ST. YORA'S` | **Św. Yory** | Kanoniczne (`loc_polish.txt:1384`) |
| `GARDEN` | **Ogród** | Propozycja (nowe) |

---

### `miss14` — *Into The Maw of Chaos* (*W Paszczę Chaosu*, `loc_polish.txt:3016`)

**`PAGE001.dds`**: *Brak napisów tekstowych* — szkic symboliczny/runiczny z nieczytelnymi gryzmołami stylizowanymi na pismo pogańskie. Nie wymaga tłumaczenia.

---

### `miss15` — *Thieves' Guild* (*Gildia Złodziei*, `loc_polish.txt:3017`, Thief Gold)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `RESTAURANT` | **Restauracja** | Propozycja (nowe) |
| `STAIRS` (×2) | **Schody** | Propozycja (nowe) |
| `BACK DOOR` | **Tylne drzwi** | Kanoniczne (`loc_polish.txt:1433` *tylnych drzwi*) |
| `SECRET DOOR???` | **Tajne drzwi???** | Propozycja (nowe) |
| `BASEMENT` | **Piwnica** | Propozycja (nowe) |
| `GUARDS` (×3) | **Strażnicy** | Kanoniczne (`GLOSSARY.md:19`) |
| `GUARDED DOOR TO GUILD` | **Strzeżone drzwi do Gildii** | Propozycja (nowe) |

**`PAGE002.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `MIDDLE SEWER` | **Środkowy kanał** | Propozycja (nowe) |
| `TO DONAL'S` | **Do Donala** | Kanoniczne (`loc_polish.txt:1415,1507` *Dom/Teren Donala*) |
| `OVERLORD'S FANCY` | **„Kaprys Władcy”** | Kanoniczne (`loc_polish.txt:2524` *szulerni „Kaprys Władcy”*) |
| `SOUTH BASEMENT` | **Południowa piwnica** | Propozycja (nowe) |
| `47` | `47` *(bez zmian)* | Kanoniczne (`loc_polish.txt:1433` *nr 47*) |

**`PAGE003.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `TO DONAL'S` | **Do Donala** | Kanoniczne |
| `LOWER SEWER` | **Dolny kanał** | Propozycja (nowe) |
| `47` | `47` *(bez zmian)* | Kanoniczne |

**`PAGE004.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `CONNECTION TO MIDDLE SEWER` | **Połączenie ze środkowym kanałem** | Propozycja (nowe) |
| `UPPER SEWER` | **Górny kanał** | Propozycja (nowe) |
| `NORTH BASEMENT` | **Północna piwnica** | Propozycja (nowe) |

**`PAGE005.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `UPPER SEWER` | **Górny kanał** | Propozycja (nowe) |
| `TO REUBEN'S` | **Do Reubena** | Kanoniczne (`loc_polish.txt:1442` *Dom Reubena*) |
| `CONNECTION TO MIDDLE SEWER THROUGH BASEMENT` | **Połączenie ze środkowym kanałem przez piwnicę** | Propozycja (nowe) |

**`PAGE006.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `REUBEN'S MANSION` | **Rezydencja Reubena** (lub **Dom Reubena**) | `loc_polish.txt:1436,1442` (*mojej rezydencji*, *Dom Reubena*) |
| `2nd FLOOR` | **2. piętro** (lub **Piętro**) | Zob. decyzja dot. numeracji pięter |
| `1st FLOOR` | **1. piętro** (lub **Parter**) | Zob. decyzja dot. numeracji pięter |
| `BASEMENT` | **Piwnica** | Propozycja (nowe) |

**`PAGE007.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `DONAL'S MANSION` | **Rezydencja Donala** (lub **Dom Donala**) | `loc_polish.txt:1415,1507` (*Dom Donala*, *Teren Donala*) |
| `1st FLOOR` | **1. piętro** (lub **Parter**) | Zob. decyzja dot. numeracji pięter |
| `2nd FLOOR` | **2. piętro** (lub **Piętro**) | Zob. decyzja dot. numeracji pięter |
| `BASEMENT` | **Piwnica** | Propozycja (nowe) |

---

### `miss16` — *The Mage Towers* (*Wieże Magów*, `loc_polish.txt:3018`, Thief Gold)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `FIRE TOWER` | **Wieża Ognia** | Kanoniczne (wzorzec `loc_polish.txt:1473–1474,1495`) |
| `MAIN GATE` | **Brama główna** | Propozycja (nowe) |
| `AIR TOWER` | **Wieża Powietrza** | Kanoniczne (wzorzec jak wyżej) |
| `MAGE KEEP` | **Twierdza Centralna** (lub **Twierdza Magów**) | `loc_polish.txt:1495` (*Twierdzy Centralnej*), `loc_polish.txt:2544` (*Twierdzy Magów*) |
| `CENTRAL TOWER` | **Wieża Centralna** | Kanoniczne (`loc_polish.txt:1474` *w Wieży Centralnej*) |
| `STAIRS` (×2) | **Schody** | Propozycja (nowe) |
| `LIBRARY` | **Biblioteka** | Kanoniczne (`loc_polish.txt:2544`) |
| `EARTH TOWER` | **Wieża Ziemi** | Kanoniczne (`loc_polish.txt:1474` *Wieży Ziemi*) |
| `WATER TOWER` | **Wieża Wody** | Kanoniczne (`loc_polish.txt:1473,1495` *Wieża Wody*) |
| `N` (róża wiatrów) | **N** (lub **Płn.**) | Wymaga decyzji (konwencja kompasu) |

**`PAGE002.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `MAGE KEEP` | **Twierdza Centralna** (lub **Twierdza Magów**) | Jak wyżej |
| `LOWER LIBRARY` | **Dolna biblioteka** | Propozycja (nowe) |
| `1st FLOOR` | **1. piętro** (lub **Parter**) | Zob. decyzja dot. numeracji pięter |
| `DUNGEON` | **Lochy** | Propozycja (nowe) |

**`PAGE003.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `MAGE KEEP` | **Twierdza Centralna** (lub **Twierdza Magów**) | Jak wyżej |
| `2nd FLOOR` | **2. piętro** (lub **Piętro**) | Zob. decyzja dot. numeracji pięter |
| `3rd FLOOR` | **3. piętro** (lub **2. piętro**) | Zob. decyzja dot. numeracji pięter |

---

### `miss17` — *Song of the Caverns* (*Pieśń Jaskiń*, `loc_polish.txt:3019`, Thief Gold)

**`PAGE001.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `BEWARE BRETHREN` | **Strzeżcie się, Bracia** | Styl Opiekunów (`GLOSSARY.md:185`) |
| `1 MAN LOST` | **1 człowiek stracony** (lub **Zaginął 1 człowiek**) | Propozycja (nowe) |
| `ABYSMAL CAVERN SWIM` | **Otchłanna jaskinia — przepłynąć** | Propozycja (nowe) |
| `KEEPER BRETHREN STAND NOT AGAINST US LEST YOU FEEL THE STING OF IGNORANCE'S BARBS` | **Bracia Opiekunowie, nie stawajcie przeciw nam, byście nie poczuli żądeł kolców ignorancji** | Styl Opiekunów (`GLOSSARY.md:17,185`) |
| `3 WEEKS DID WE TOIL TO MAKE THE SHRINE` | **3 tygodnie trudziliśmy się, by wznieść kapliczkę** | `loc_polish.txt:1538` (*kapliczce*) |
| `4 MEN LOST!` | **4 ludzi straconych!** | Propozycja (nowe) |
| `SADLY ONE MORE DID WE LOSE ON OUR RETURN` | **Niestety w drodze powrotnej straciliśmy jeszcze jednego** | Propozycja (nowe) |
| `UNKNOWN` | **Nieznane** | Propozycja (nowe) |

**`PAGE002.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `BASEMENT` | **Piwnica** | Propozycja (nowe) |
| `BATH` | **Łaźnia** | Propozycja (nowe) |
| `WINE` | **Wino** (lub **Piwniczka z winem**) | Propozycja (nowe) |
| `FOOD` | **Żywność** (lub **Spiżarnia**) | Propozycja (nowe) |

**`PAGE003.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `TICKET OFFICE` | **Kasa biletowa** | Kanoniczne (`loc_polish.txt:2586,4105` *kasy biletowej*) |
| `GUARD STATION` | **Posterunek straży** | Propozycja (nowe) |
| `1st FLOOR` | **1. piętro** (lub **Parter**) | Zob. decyzja dot. numeracji pięter |

**`PAGE004.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `CRIBS!` | **Cribs!** *(nazwisko dyrektora muzycznego Opery — Ian Cribs)* | Kanoniczne (`loc_polish.txt:1522,1534,5216`) |
| `2nd FLOOR` | **2. piętro** (lub **Piętro**) | Zob. decyzja dot. numeracji pięter |

**`PAGE005.dds`**

| Napis EN | Tłumaczenie PL | Status / Źródło |
| :--- | :--- | :--- |
| `3rd FLOOR` | **3. piętro** (lub **2. piętro**) | Zob. decyzja dot. numeracji pięter |
| `LIBRARY` | **Biblioteka** | Kanoniczne |
| `V!` | **V!** *(inicjał lady Valerius)* | Kanoniczne (`loc_polish.txt:1538` *lady V.*) |

---

## Nowe terminy i konwencje wymagające decyzji (do `GLOSSARY.md` / #23)

1. **Nazwy dzielnic i ulic Miasta**:
   - `HIGHTOWNE` (`miss5`), `DOWN TOWNE` (`miss5`) — zachować oryginalną pisownię angielską (jak `Cragscleft`, `Dayport`, `New Market`) czy spolszczyć (np. *Górne Miasto* / *Dolne Miasto*)?
   - `AULDALE ST.`, `DE PERRIN ST.`, `MARKET ST.`, `RUBIN ST.`, `CATHEDRAL ST.` (`miss7`) — w `loc_polish.txt:1753–1769` występują mieszane formy (`Market Street`, `Rubin St.`, `Cathedral Street`, `ulicy de Perrin`). Na mapie potrzebna jednolita konwencja (np. `ul. Auldale` vs `Auldale St.`).
2. **Nazwy lokacji i posiadłości**:
   - `KEEPER COMPOUND` (`miss1`) — *Siedziba Opiekunów* vs *Ośrodek Opiekunów*.
   - `MAGE KEEP` (`miss16`) — w `loc_polish.txt` funkcjonują *Twierdza Centralna* (`1495`) i *Twierdza Magów* (`2544`) obok *Wieża Centralna* (`CENTRAL TOWER`, `1474`).
   - `"HALLS OF ECHOING REPOSE"` (`miss4`), `ALARUS EXTENTION` (`miss4`), `EDINE WING` (`miss4`).
   - `DONAL'S MANSION` / `REUBEN'S MANSION` (`miss15`) — *Rezydencja* czy *Dom Donala / Reubena*.
   - `ABYSMAL CAVERN` (`miss17`) — *Otchłanna jaskinia* (nazwa własna vs opisowa).
3. **Konwencja numeracji pięter (ang. *1st/2nd/3rd Floor* → pol. *Parter/1./2. piętro* czy *1./2./3. piętro*)**:
   - Występuje w `miss2`, `miss5`, `miss6`/`miss12`, `miss15`, `miss16`, `miss17`. W `loc_polish.txt:1548` użyto polskiego systemu z parterem/piętrami (*„rotundy na 2. piętrze”*), ale na mapach amerykańskich `1st Floor` oznacza parter — wymaga jednoznacznego ustalenia w #23.
4. **Oznaczenia kompasu i skróty**:
   - Róża wiatrów `N` (`miss16/PAGE001`) — `N` czy `Płn.`.
   - Inicjały `RS` (`miss10`/`miss13`), `V!` (`miss17`), numer `47` (`miss15`) — rekomendacja: zachować bez zmian.
