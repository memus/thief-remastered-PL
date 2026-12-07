---
title: "Plan poprawek tekstowych i wstępna lista kluczy do regeneracji WAV"
ticket: "memus/thief-remastered-PL#1"
blocked_ticket: "memus/thief-remastered-PL#3"
glossary: "../../GLOSSARY.md"
status: approved
---

# Plan poprawek tekstowych

Zatwierdzony plan poprawek językowych i terminologicznych dla plików tekstowych spolszczenia (`local/localization/loc_polish.txt`, `movies/*_pl.srt`, `movies/thief-ttm/*_pl.srt`) po konsultacjach `grill-me` i `domain-modeling` w ramach ticketu **#1**.

---

## 1. Zmiany kanoniczne w `GLOSSARY.md` (wdrażane globalnie we wszystkich plikach tekstowych)

1. **`Oszust` → `Szachraj`** *(The Trickster)* — z odpowiednią odmianą przez przypadki.
2. **`Constantine` → `Konstantyn`** — pełne spolszczenie imienia z odmianą (*Konstantyna*, *Konstantynowi*).
3. **`Viktoria` → `Wiktoria`** — pełne spolszczenie imienia z odmianą (*Wiktorii*).
4. **`Quintus` / `Róg Quintusa` → `Kwintus` / `Róg Kwintusa`**.
5. **`burrik` → `burrick`** (*burrick / burricki / burricków*).
6. **`Strażnicy` *(Keepers)* → `Opiekunowie`** — zmiana globalna w `GLOSSARY.md`, `loc_polish.txt`, `movies/*_pl.srt` oraz w przyszłym dubbingu. Określenie `Strażnik` / `Strażnicy` pozostaje wyłącznie dla *Guards* oraz *Straży Miejskiej*.
7. **`taffer` → pełne spolszczenie wariantowe (`drań`, `łajdak`, `szuja`, `parszywiec`)** — rezygnacja zarówno z angielskiego `taffer`, jak i z `łacher` na rzecz naturalnie brzmiących w dubbingu polskich wyzwisk dopasowanych do kontekstu i postaci.

---

## 2. Rozstrzygnięcia szczegółowe z konsultacji (`grill-me`)

### A. UI, osiągnięcia, nazwy własne i przedmioty (`loc_polish.txt`)
- **`$ttdpr_body_builder_name`** (`Body Builder`): `"Budowniczy ciała"` (zamiast `"Kulturysta"`).
- **`$ttdpr_all_torc_name`** (`He was all Torc`): `"Same słowa"` (zamiast `"Wężowy naszyjnik"`).
- **`$ttdpr_he_aint_heavy_name`** (`He ain't heavy`): **pozostawić** `"Wcale nie jest ciężki"`.
- **`$Name_HotTip`** (`Hot Tip`): `"Cenna wskazówka"` (zamiast `"Gorąca wskazówka"`).
- **`$Name_Jar`** (`Canister`): `"Pojemnik"` (zamiast `"Kanister"`).
- **`$Loot_2`** (`Goods`): `"Kosztowności"` (zamiast `"Towary"`).
- **`$name_GUARD` / `$name_KEEPER` / `$name_KEEPER_INSTRUCTOR`**: `STRAŻNIK` / `OPIEKUN` / `INSTRUKTOR OPIEKUNÓW`.
- **`$name_FISHMAN` / `$name_FISHWOMAN`**: `RYBOLUDŹ` / `RYBOLUDKA` (zamiast `RYBOLUD`).
- **Wszystkie pozostałe bezsporne poprawki UI i celów misji** z [jezyk-ui-i-cele.md](./jezyk-ui-i-cele.md) (#4–11, #12–13, #16–20): m.in. `"Odzyskane zdrowie"`, `"Zebrany łup: " + " z "` / `"Łączny łup: " + " z "`, `"do dołu z wodą"`, `"Okradaj kieszenie..."`, `"rozejrzyj się po posiadłości"`, `"Po tym, jak próbowała cię utopić..."`, `"za fatygę"`, `"drobnej fuchy"` / `"amatorskiej robótki"`, `"Liczba"`, `"Pełny ekran (tryb wyłączny)"`, `"Złup w Świątyni Młotowców co najmniej 1000."`, `"Wróć bezpiecznie do swojej dzielnicy."`, `"z zaginionej wyprawy"`, `"Klucz do cmentarza"`, `"Klucz do dziedzińca"`.

### B. Księgi, notatki i gry słów (`[books/*]`)
- **`[books/m4marcus]`** (`Horn of Quintuplets`): `"Róg Kwinteta"` (zamiast `"Róg Pięcioraczków"`).
- **`[books/m21ladytaker]`** (`One Last Spasm For The LADYTAKERS`): `"Ostatni podryg dla PORYWACZY DAM"` (zamiast `"Ostatni skurcz dla LADYTAKERS"`).
- **`[books/m15accpay]`, `[books/m15ledg2]`** (`Lesser Hrabota`): `"Mała Hrabota"` (zamiast `"Mniejsza Hrabota"`).
- **`[books/m15taffer]`** (`"TAFFER!"`): zastąpić polskim wyzwiskiem, np. `"ŁAJDAK!"` lub `"DRAŃ!"`.
- **`[books/quotes]`** (1822, 1828, 1833): wdrożyć polskie odpowiedniki gier słów (`"Lepiej być w połowie do bani." / "...niż nie być do bani wcale."`, `"Jesteś newtonowskim kataryniarzem!"`, `»forny« / zbyty / ludny`).
- **`[books/m12ritl]`** (linie 1391–1392): ujednolicić surową stylizację pogańską (`znaczone linie mocy`, `Stronę Narodzin`, `Burzliwą Stronę`, `najczystsza prawda`, `ku cłeczemu światu`).
- **`[books/m10vo39]`** (linia 1294): **pozostawić** obecne brzmienie (`...kułbym o poranku. Kułbym o zmierzchu...`).
- **Wszystkie pozostałe poprawki błędów sensu, literówek, polonizacji `[books/m23skin]` i stylu** z [jezyk-ksiegi.md](./jezyk-ksiegi.md) (m.in. `Służbę`, `WODA U STÓP`, `Czyżem rzekł`, `WYSTARCZYŁA ZA DAR`, `więc nie bójcie się`, `Piwniczy Abrucha`, `policja` → `straż`, usunięcie `&` w `m22cavplaque`).

### C. Napisy do przerywników filmowych (`movies/*_pl.srt`, `movies/thief-ttm/*_pl.srt`)
*(Uwaga techniczna: wszystkie zmieniane pliki `.srt` zapisać w **UTF-8 z BOM** oraz końcami linii **CRLF**.)*
- **`movies/b04_pl.srt` #4**: poprawić na `...na nich natarł, a z Młotów rżną marne mięcho,`.
- **`movies/b12_pl.srt` #4**: usunąć powtórzone `w podzięce` z końca zdania.
- **`movies/thief-ttm/b21_pl.srt` #17**: `policja Barona` → `straż Barona`.
- **Wszystkie pozostałe poprawki z [jezyk-napisy-filmowe.md](./jezyk-napisy-filmowe.md)** (m.in. `cs14_pl.srt` #6 `Wiedzieliśmy, że tak uczynisz`, `cs24_pl.srt` #1 `od wielu dni`, `b23_pl.srt` #20 `się przyczaić`, `b23_pl.srt` #22 `fundatorka`, korekty interpunkcji, przyimków i kalek) oraz podmiany terminów z `GLOSSARY.md` (`Oszust` → `Szachraj`, `Constantine` → `Konstantyn`, `Viktoria` → `Wiktoria`, `Quintus` → `Kwintus`, `Strażnicy` (Keepers) → `Opiekunowie`).

### D. Dialogi i napisy (`[subtitles]`)
- **`$OP1A0SI5`** (śpiewak, aliteracja na `ł` + pełne spolszczenie `taffers`): `"Łysy łajdak łapał łapczywie łososie łopatą. Łysy łajdak łapał... Ech! Niemożliwe!"`.
- **`$OP2A0SI5`** (śpiewaczka, aliteracja na `s`): `"Siedmiu słonych żeglarzy słodko snuło smutne śpiewy. Siedmiu smutno snuł... Och, mój Boże!"`.
- **`$SV2ROTH1`**: `"Ktoś czegoś szuka, a to my oberwiemy za to najbardziej!"`.
- **`$TH1A3NA3`**: `"Nigdzie nie uciekniesz, draniu!"` (lub `"łajdaku!"`).
- **`$SS1HITW1`**: `"Mamy go w garści!"` (lub `"Już po nim!"`).
- **Wszystkie pozostałe poprawki z [jezyk-dialogi-cz1.md](./jezyk-dialogi-cz1.md) i [jezyk-dialogi-cz2.md](./jezyk-dialogi-cz2.md)** (w tym `Grassuje` → `Grasuje`, usunięcie `\n` w `$HM3A0MU4`, `Praw... Art...` → `Tru... Art...`, `policja Barona` → `żołdacy Barona` / `straż Barona`, usunięcie kalk składniowych i anachronizmów) oraz podmiany wariantowe `taffer` → `drań / łajdak / szuja / parszywiec`.

---

## 3. Wstępna lista kluczy dialogowych do przyszłej regeneracji audio w `local/snd/`

Poniższa lista obejmuje klucze z sekcji `[subtitles]`, których treść ulega zmianie brzmieniowej i które po wdrożeniu w tickecie **#3** będą wymagały weryfikacji w `dub_work/manifest.json` / `local/snd/` oraz ewentualnej ponownej syntezy TTS (z zachowaniem limitu `duration_pl <= duration_en`).

*(Klucze bez zmiany brzmienia, jak `$HM1RBOD2` i `$HM3A0MU4`, etykiety `[subtitles/names]`, a także kwestie z misji M21–M24 oraz `$TH1BLK_3`, które nie mają jeszcze plików WAV w `local/snd/`, nie wymagają obecnie regeneracji.)*

### 3.1. Klucze ze zmianami z raportów audytu językowego
- **Ape Beasty (`ape1`, `ape2`)**: `$AB1A1_W1`, `$AB1A2__1`, `$AB1A3NA6`, `$AB1ALMA3`, `$AB1ALMW1`, `$AB1BKD_1`, `$AB1SMA_2`, `$AB2A3NA4`, `$AB2AMBW2`, `$AB2HIT_3`, `$AB2RMIS3`, `$AB2SEC_4`
- **Constantine / Szachraj (`ConTrick`) i Cutty (`Cutty`)**: `$CONDONE`, `$CONSEE3`, `$CUTC0107`
- **Garrett (`Garrett`)**: `$GAR011`, `$GAR038`, `$GAR039`, `$GARC0103`, `$GARM0204`, `$GARM0208`, `$GARM0305`, `$GAROT08`
- **Strażnicy (`GUARD1`, `GUARD2`, `GUARD3`)**: `$SG1ATB_1`, `$SG1C0801`, `$SG1C1302`, `$SG1C1805`, `$SG1CHGA2`, `$SG2BAK_2`, `$SG2C2604`, `$SG306202`, `$SG3ATB_1`, `$SG3ATN_1`, `$SG3C0103`, `$SG3HND_3`
- **Młotowcy (`Hammer1`, `Hammer2`, `Hammer3`)**: `$HM1ATN_8`, `$HM2A2SE2`, `$HM2ALMW1`, `$HM2TELC3`, `$HM3ATN_6`, `$HM3ROTH3`
- **Opiekunowie (`KEEPER1`), Magowie (`mage1`, `mage2`), inni (`MISC_VOS`, `murus`)**: `$KE1M0102`, `$MG1CHGW2`, `$MG2CHGW2`, `$MG2TELC2`, `$FAC001`, `$MURROS1`
- **Śpiewacy operowi (`Opera1`, `Opera2`)**: `$OP1A0SI5`, `$OP212601`, `$OP212603`, `$OP2A0SI5`
- **Ramirez (`Ramirez`)**: `$RMZA0MU1`
- **Służba (`sv1`, `sv2`)**: `$SV1C0705`, `$SV2C1005`, `$SV2ROTH1`
- **Złodzieje (`THIEF1`, `thief2`)**: `$TH106907`, `$TH1A3NA3`, `$TH1ATN_1`, `$TH1SMA_3`, `$TH1TELR5`, `$TH206103`, `$TH2A1V_2`, `$TH2BLK_3`, `$TH2RBOD2`, `$TH2SMA_2`
- **Shrimp (`Shrimp`)**: `$SS1HITW1`

### 3.2. Dodatkowe klucze dialogowe zmieniane przez aktualizację `GLOSSARY.md`
*(Klucze w `[subtitles]` zawierające `Oszust`, `Constantine`, `Viktoria`, `Quintus`, `burrik`, `taffer` oraz `Strażnik/Strażnicy` w znaczeniu Keepers — do ostatecznego odfiltrowania pod kątem obecności w `local/snd/` i rozróżnienia `Guard` vs `Keeper` podczas ticketu wdrożeniowego/dubbingowego):*
- **Ape Beasty**: `$AB1A2H_2`, `$AB1AMB_2`, `$AB2A2__2`
- **Cutty & Oko**: `$CUTC0104`, `$EYE01`
- **Garrett**: `$GAR99103`, `$GARM0101`, `$GARM0202`, `$GARM0314`, `$GARM0406`, `$GARM0407`, `$GARM0603`, `$GARM0701`, `$GARM0905`, `$GARM0907`, `$GARM1302`, `$GAROT06`
- **Strażnicy (`GUARD1`–`GUARD3`)**: `$SG112302`, `$SG1A3S_3`, `$SG1A3SE3`, `$SG1ATW_1`, `$SG1C1905`, `$SG1C3802`, `$SG1DET_3`, `$SG1HHI_1`, `$SG1HLO_1`, `$SG1HND_3`, `$SG1RINT7`, `$SG2A2SE1`, `$SG2A3NA1`, `$SG2A3NA4`, `$SG2C0106`, `$SG2C1704`, `$SG2CHGW3`, `$SG2HIT_3`, `$SG2LOS_2`, `$SG2RINT1`, `$SG2TELR2`, `$SG306200`, `$SG3A2SE3`, `$SG3ATB_3`, `$SG3C0604`, `$SG3CHGW3`, `$SG3DET_2`, `$SG3HUM1`, `$SG3HUM2`, `$SG3HUM3`, `$SG3MIS_2`, `$SG3SEC_3`
- **Młotowcy (`Hammer1`–`Hammer3`)**: `$HM1A0CH3`, `$HM1C0314`, `$HM1C0352`, `$HM1M1301`, `$HM1M1306`, `$HM2M1011`, `$HM3A0CH3`, `$HMA12104`
- **Pustelnik**: `$HMT12104`, `$HMTA12104`
- **Śpiewacy, Ramirez, Służba, Złodzieje, Shrimp**: `$OP212406`, `$OP212505`, `$RMZALMA1`, `$SV106302`, `$SV106304`, `$TH106702`, `$TH1A2SE2`, `$TH1A3SE4`, `$TH1CHGA1`, `$TH206807`, `$TH2A3NA3`, `$SS1CHGW3`
