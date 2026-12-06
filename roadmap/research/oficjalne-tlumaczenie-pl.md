# Weryfikacja terminologii `GLOSSARY.md` względem oficjalnych polskich wydań pudełkowych serii *Thief*

> Raport badawczy dla ticketu [`audit-01-research-oficjalne-tlumaczenie.md`](../tickets/audit-01-research-oficjalne-tlumaczenie.md).  
> **Uwaga:** Niniejszy dokument ma charakter analityczny i rekomendacyjny — nie modyfikuje [`GLOSSARY.md`](../../GLOSSARY.md) przed konsultacją z użytkownikiem.

---

## 1. Kontekst wydawniczy polskich wersji serii *Thief*

Aby rzetelnie ocenić „kanoniczność” terminologii z wydań pudełkowych, należy uwzględnić nietypową historię lokalizacji serii w Polsce:

1. ***Thief: The Dark Project* (1998) / *Thief Gold* (1999)** — w momencie premiery gry **nie otrzymały oficjalnej polskiej wersji językowej** (dystrybucja w Polsce odbywała się po angielsku). Pierwsze oficjalne polskie napisy (UI, księgi, cele misji, napisy do filmów FMV — bez dubbingu i bez napisów do dialogów w tle) pojawiły się dopiero w październiku **2006 roku** w wydaniu zbiorczym ***Thief Antologia*** firmy **Cenega** (zawierającym *Thief Gold*, *Thief II: The Metal Age* oraz *Thief: Deadly Shadows*).
2. ***Thief II: The Metal Age* (2000)** — podobnie jak pierwsza część, oficjalne polskie napisy otrzymał dopiero w pakiecie ***Thief Antologia*** (Cenega, 2006).
3. ***Thief: Deadly Shadows* (2004)** — pierwsza odsłona serii wydana premierowo w Polsce z oficjalnym tłumaczeniem kinowym firmy **Cenega** (2004).
4. **Poradniki GRY-Online.pl (GOL) oraz Polska Thief Wiki (`thief.fandom.com/pl`)** — poradniki GOL powstawały często równolegle lub przed premierą *Thief Antologia* (stąd mieszanka nazw angielskich i opisowych, np. *Hammeryci*, *Katakumby Bonehoard*, *Pałka (Blackjack)*). Z kolei polska Thief Wiki w dużej mierze utrwaliła nazewnictwo z wydania *Thief Antologia* Cenegi (np. *Młotodzierżcy*, *Szachraj*, *Kościelisko*, *Więzienie Rozpadlin*, *Konstantyn*, *Kusy*, *Kwintus*).

W kontekście naszego projektu (*Thief: The Dark Project Remastered PL*) dochodzi dodatkowy czynnik: projekt zawiera nie tylko napisy i UI, ale również **polski dubbing AI (TTS)**. Nazwy własne muszą więc brzmieć naturalnie w mowie, dobrze się odmieniać i nie powodować problemów fonetycznych ani zbytniego wydłużania kwestii (`duration_pl <= duration_en`).

---

## 2. Pełne zestawienie porównawcze i rekomendacje

### 2.1. Frakcje i bóstwa

| Termin EN | Obecne `GLOSSARY.md` | Oficjalne wydania PL / GOL / Wiki PL | Status | Rekomendacja |
| :--- | :--- | :--- | :--- | :--- |
| *Hammerites* | **Młotowcy** | **Młotodzierżcy** (Cenega / Wiki PL), rzadziej *Młotowcy* / *Młoty*, w GOL *Hammeryci* | **Rozbieżność** | **Zostać przy `Młotowcy`** (ew. dopuścić *Młotodzierżcy* jako formę uroczystą w księgach). *Młotowcy* jest krótsze (ważne w dubbingu przy limicie czasu WAV), łatwiejsze do wymówienia przez TTS i bardziej naturalne w potocznych dialogach strażników niż pięciosylabowi *Młotodzierżcy*. |
| *Order of the Hammer* | **Zakon Młota** | **Zakon Młotodzierżców** / **Zakon Młota** (Cenega / Wiki PL) | **Częściowa rozbieżność** | **Zostać przy `Zakon Młota`**. Jest wierne angielskiemu *Order of the Hammer*, zwięzłe i spójne z *Młotowcami*. |
| *Keepers* | **Strażnicy** | **Strażnicy** (*Thief: Deadly Shadows*, GOL), miejscami **Opiekunowie** (część tłumaczeń / Wiki PL) | **Zgodne / Wariant** | **Zostać przy `Strażnicy`**. Forma *Strażnicy* jest ugruntowana w *Thief: Deadly Shadows* i brzmi znacznie poważniej oraz bardziej tajemniczo niż *Opiekunowie*. |
| *Pagans* | **Poganie** | **Poganie** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Poganie`**. Pełna zgodność we wszystkich źródłach. |
| *The Builder* / *Master Builder* | **Budowniczy** | **Mistrz Budowniczy** / **Budowniczy** (Cenega / Wiki PL); w GOL do *T:DS* także **Stwórca** | **Zgodne / Wariant** | **Zostać przy `Budowniczy`** (a dla *Master Builder* stosować **Mistrz Budowniczy**). *Stwórca* z poradnika GOL gubi rzemieślniczo-architektoniczny sens oryginału. |
| *The Trickster* | **Oszust** | **Szachraj** (Cenega / Wiki PL), zamiennie *Oszust*, w GOL czasem *Trickster* | **Rozbieżność** | **Rozważyć zmianę na `Szachraj` lub zostać przy `Oszust`**. *Szachraj* to bardzo charakterystyczne, rozpoznawalne tłumaczenie z wydania pudełkowego Cenegi (świetnie pasujące do baśniowo-ludowego klimatu Pogan), ale *Oszust* jest bardziej bezpośrednie i poważniejsze w ustach Strażników i Garretta. Jeśli zależy nam na wierności „pudełkowej” nostalgii — *Szachraj*; jeśli na powadze tonu — *Oszust*. |
| *Woodsie Lord* | **Leśny Pan** | **Leśny Pan** / **Leśny Władca** / **Drzewienny Władca** (Wiki PL / Cenega) | **Zgodne** | **Zostać przy `Leśny Pan`**. Zwięzłe, dobrze stylizowane na gwarę Pogan i obecne w źródłach PL. |

---

### 2.2. Postacie i organizacje miejskie

| Termin EN | Obecne `GLOSSARY.md` | Oficjalne wydania PL / GOL / Wiki PL | Status | Rekomendacja |
| :--- | :--- | :--- | :--- | :--- |
| *Garrett* | **Garrett** | **Garrett** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Garrett`** (z zasadą fonetyczną *„Garecie”* w skryptach TTS). |
| *Constantine* | **Constantine** | **Konstantyn** (Cenega / Wiki PL / GOL) | **Rozbieżność** | **Zostać przy `Constantine`** (z polską odmianą). Współczesny standard lokalizacyjny nie spolszcza imion w realiach anglosasko-steampunkowych (*Constantine* brzmi bardziej tajemniczo i ekscentrycznie niż *Konstantyn*), choć dla graczy znających *Thief Antologia* zmiana będzie zauważalna. |
| *Viktoria* | **Viktoria** | **Wiktoria** (Cenega / Wiki PL) | **Rozbieżność** | **Zostać przy `Viktoria`** (ew. rozważyć **Wiktoria**). W języku polskim *Viktoria* i *Wiktoria* brzmią identycznie w dubbingu, różni się tylko zapis w napisach. Zachowanie *Viktoria* jest spójne z konwencją nieprzekładania imion (*Constantine*, *Quintus*). |
| *lord Bafford* | **lord Bafford** | **lord Bafford** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `lord Bafford`**. Pełna zgodność. |
| *Ramirez* | **Ramirez** | **Ramirez** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Ramirez`**. Pełna zgodność. |
| *Cutty* | **Cutty** | **Kusy** (Cenega / Wiki PL / GOL) | **Rozbieżność** | **Zostać przy `Cutty`** lub rozważyć **Kusy** wyłącznie jako wariant literacki. *Cutty* to w oryginale pseudonim/nazwisko (lub zdrobnienie), które Cenega przetłumaczyła jako *Kusy*. W dubbingu AI *Cutty* bywa trudniejsze fonetycznie dla polskiego lektora (ryzyko wymowy „Kutti” zamiast „Kati”), z kolei *Kusy* kojarzy się w polszczyźnie z diabłem/czartem. Jeśli TTS dobrze wymawia *Cutty*, warto zostać przy oryginale dla spójności z resztą imion. |
| *Quintus* | **Quintus** | **Kwintus** (Cenega / Wiki PL / GOL) | **Rozbieżność** | **Zostać przy `Quintus`**. Spójne z konwencją zachowania oryginalnej pisowni imion (*Constantine*, *Viktoria*). |
| *The City Watch* | **Straż Miejska** | **Straż Miejska** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Straż Miejska`**. Pełna zgodność. |

---

### 2.3. Lokacje i artefakty

| Termin EN | Obecne `GLOSSARY.md` | Oficjalne wydania PL / GOL / Wiki PL | Status | Rekomendacja |
| :--- | :--- | :--- | :--- | :--- |
| *The City* | **Miasto** | **Miasto** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Miasto`**. Pełna zgodność. |
| *Old Quarter* | **Stara Dzielnica** | **Stara Dzielnica** (Cenega / Wiki PL) | **Zgodne** | **Zostać przy `Stara Dzielnica`**. Pełna zgodność. |
| *Lost City* | **Zaginione Miasto** | **Zaginione Miasto** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Zaginione Miasto`**. Pełna zgodność. |
| *Bonehoard* | **Kościany Skarbiec** | **Kościelisko** (Cenega / Wiki PL / GOL), w GOL także *Katakumby Bonehoard* | **Rozbieżność** | **Zostać przy `Kościany Skarbiec`** (ew. rozważyć *Kościelisko* dla fanów wydania Cenegi). *Kościelisko* ma silne skojarzenie geograficzne z polską wsią pod Tatrami, co wybija z klimatu mrocznego fantasy; *Kościany Skarbiec* jest wierniejsze semantycznie (*bone* + *hoard*) i buduje lepszy nastrój. |
| *Maw of Chaos* | **Paszcza Chaosu** | **Paszcza Chaosu** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Paszcza Chaosu`**. Pełna zgodność. |
| *Cragscleft* | **Cragscleft** | **Więzienie Rozpadlin** / **Rozpadlina** (Cenega / Wiki PL), w GOL także *Cragscleft* | **Rozbieżność** | **Zostać przy `Cragscleft`** (np. *Więzienie Cragscleft*). Nazwy własne miejsc na mapie lepiej zachować w oryginale (jak *Dayport*), podobnie jak robiła to część opisów w GOL, zamiast sztucznego *Więzienia Rozpadlin*. |
| *Dayport* | **Dayport** | **Dzienny Port** (Cenega / Wiki PL), także *Dayport* | **Rozbieżność** | **Zostać przy `Dayport`**. Złożenie *Dzienny Port* brzmi w języku polskim nienaturalnie i kalkowo; oryginalne *Dayport* brzmi jak autentyczna nazwa dzielnicy. |
| *The Eye* | **Oko** | **Oko** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Oko`**. Pełna zgodność. |
| *The Horn of Quintus* | **Róg Quintusa** | **Róg Kwintusa** (Cenega / GOL / Wiki PL) | **Rozbieżność** | **Zostać przy `Róg Quintusa`** — konsekwentnie wobec decyzji o pisowni imienia *Quintus*. |
| *Talisman* (Earth, Water, Fire, Air) | **Talizman** (Ziemi, Wody, Ognia, Powietrza) | **Talizman** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Talizman`**. Pełna zgodność. |

---

### 2.4. Potwory i istoty

| Termin EN | Obecne `GLOSSARY.md` | Oficjalne wydania PL / GOL / Wiki PL | Status | Rekomendacja |
| :--- | :--- | :--- | :--- | :--- |
| *burricks, craymen, haunty, ape beasts, bugbeasts, ratmen* | Oryginalne rdzenie EN ze spolszczoną odmianą (*burriki, craymeni, haunty, ape beasty, bugbeasty, ratmeni*) | Mieszane: *burricki* (powszechne), *rakoludzie* / *ludzie-kraby* (*craymen*), *haunty* / *młotkowe haunty* / *zjawy*, *małpoludy* (*ape beasts*), *bugbeasty* / *owadzie bestie*, *szczuroludzie* (*ratmen*) | **Częściowa rozbieżność** | **Zostać przy `GLOSSARY.md`** (z ewentualnym wyjątkiem dla `burriki` vs `burricki` — w pisowni PL utrwaliło się podwójne `ck`: *burricki*). W dialogach mówionych zanglicyzowane nazwy własne potworów (*craymeni*, *haunty*, *bugbeasty*) brzmią w tym uniwersum znacznie mniej groteskowo niż dosłowne kalki typu *rakoludzie* czy *owadzie bestie* (choć w mowie Pogan dopuszczalne są określenia opisowe w stylu ludowym). |

---

### 2.5. Broń, strzały i ekwipunek

| Termin EN | Obecne `GLOSSARY.md` | Oficjalne wydania PL / GOL / Wiki PL | Status | Rekomendacja |
| :--- | :--- | :--- | :--- | :--- |
| *Blackjack* | **Blackjack** | **Pałka** (Cenega / GOL / Wiki PL; w GOL z dopiskiem *Blackjack*) | **Rozbieżność** | **Rozważyć zmianę na `Pałka` (lub zostawić `Blackjack` świadomie).** To jedna z najbardziej widocznych różnic: w oficjalnych polskich wydaniach (*Thief Antologia*, *Deadly Shadows*, *Thief 2014*) oraz poradnikach niemal zawsze używa się słowa **Pałka**. Z drugiej strony *Blackjack* w `GLOSSARY.md` precyzyjniej oddaje konkretny typ broni (skórzana pałka obciążona śrutem/piaskiem) i jest ikoną serii, choć w polskim dubbingu AI *„Pałka”* brzmi bardziej naturalnie w ustach prostych strażników i w interfejsie. Warto skonsultować z użytkownikiem. |
| *Broadhead Arrow* | **Strzała bojowa** | **Strzała z szerokim grotem** / **Strzała** (zwykła) / **Strzała ostra** (GOL / Wiki PL) | **Rozbieżność** | **Zostać przy `Strzała bojowa`**. W krótkim UI gry *„Strzała z szerokim grotem”* jest zbyt długie i niewygodne, a sama *„Strzała”* myli się z innymi typami. *Strzała bojowa* jest krótka, czytelna i jednoznaczna. |
| *Water Arrow* | **Strzała wodna** | **Strzała wodna** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Strzała wodna`**. Pełna zgodność. |
| *Fire Arrow* | **Strzała ognista** | **Strzała ognista** (T1/T2, Wiki PL), w *T:DS* (GOL) także **Strzała ogniowa** | **Zgodne** | **Zostać przy `Strzała ognista`**. Naturalniejsza i powszechniejsza forma w polszczyźnie. |
| *Moss Arrow* | **Strzała mchowa** | **Strzała mchowa** / **Strzała z mchem** (GOL / Wiki PL) | **Zgodne** | **Zostać przy `Strzała mchowa`**. Krótsza i spójna z całym zestawem (*wodna, ognista, gazowa, mchowa*). |
| *Rope Arrow* | **Strzała z liną** | **Strzała z liną** / **Strzała linowa** (GOL / Wiki PL) | **Zgodne** | **Zostać przy `Strzała z liną`**. W języku polskim brzmi znacznie lepiej niż *strzała linowa* (która sugeruje strzałę zrobioną z liny). |
| *Noisemaker Arrow* | **Strzała hałasująca** | **Strzała hałasująca** / **Strzała dźwiękowa** | **Zgodne / Wariant** | **Zostać przy `Strzała hałasująca`**. Precyzyjniej oddaje funkcję (robienie hałasu w celu odwrócenia uwagi) niż zbyt ogólna *strzała dźwiękowa*. |
| *Gas Arrow* | **Strzała gazowa** | **Strzała gazowa** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Strzała gazowa`**. Pełna zgodność. |
| *Potion* | **Mikstura** | **Mikstura** / **Eliksir** (w *T:DS* często *Eliksir*) | **Zgodne / Wariant** | **Zostać przy `Mikstura`**. Klasyczne, spójne i dobrze brzmiące słowo w interfejsie ekwipunku. |
| *Flash Bomb* | **Bomba błyskowa** | **Bomba błyskowa** (Wiki PL / Cenega), w *Thief 2014* / GOL także *Granat błyskowy* | **Zgodne** | **Zostać przy `Bomba błyskowa`**. *Granat* ma zbyt współczesne, militarne skojarzenia w realiach *The Dark Project*. |
| *Square-toothed / Triangle-toothed Lockpick* | **Wytrych kwadratowy / wytrych trójkątny** | **Wytrychy** (mały/duży lub kwadratowy/trójkątny) | **Zgodne** | **Zostać przy `Wytrych kwadratowy / wytrych trójkątny`**. |
| *Mine / Gas Mine* | **Mina / mina gazowa** | **Mina / mina gazowa** (GOL / Wiki PL) | **Zgodne** | **Zostać przy `Mina / mina gazowa`**. Pełna zgodność. |
| *Holy Water* | **Woda święcona** | **Woda święcona** (Cenega / GOL / Wiki PL) | **Zgodne** | **Zostać przy `Woda święcona`**. Pełna zgodność. |

---

### 2.6. Terminy interfejsu (UI)

| Termin EN | Obecne `GLOSSARY.md` | Oficjalne wydania PL / GOL / Wiki PL | Status | Rekomendacja |
| :--- | :--- | :--- | :--- | :--- |
| *Normal / Hard / Expert* | **Normalny, Trudny, Ekspert** | **Normalny, Trudny, Ekspert** (klasyczne wydania PL; *Mistrz* dotyczy *Thief 2014*) | **Zgodne** | **Zostać przy `Normalny, Trudny, Ekspert`**. |
| *Loot* | **Łup** | **Łup** / **Zdobycz** (zależnie od części) | **Zgodne** | **Zostać przy `Łup`**. Zwięzłe, idealne na licznik UI i naturalne dla złodzieja. |
| *Objectives* | **Cele** | **Cele** / **Zadania** | **Zgodne** | **Zostać przy `Cele`**. Krótsze i precyzyjniejsze dla złodziejskich zleceń niż *Zadania*. |
| *Secrets* | **Sekrety** | **Sekrety** / **Tajemnice** | **Zgodne** | **Zostać przy `Sekrety`**. Standardowy termin UI w grach wideo. |
| *Pickpockets* | **Kieszonkostwo** | **Kradzieże kieszonkowe** / **Kieszonkostwo** | **Zgodne / Wariant** | **Zostać przy `Kieszonkostwo`**. Znacznie krótsze na ekranie podsumowania misji niż *Kradzieże kieszonkowe*. |

---

## 3. Podsumowanie najważniejszych rozbieżności do decyzji

Większość słownika [`GLOSSARY.md`](../../GLOSSARY.md) jest spójna lub lepsza stylistycznie od starszych tłumaczeń z wydania pudełkowego *Thief Antologia* (Cenega, 2006) i poradników GOL. Najważniejsze różnice warte świadomego zatwierdzenia z użytkownikiem to:

1. ***Hammerites*: `Młotowcy` (GLOSSARY) vs `Młotodzierżcy` (Cenega / Wiki PL)** — rekomendacja: **zostać przy `Młotowcy`** (zwięzłość w dubbingu i naturalność w mowie).
2. ***The Trickster*: `Oszust` (GLOSSARY) vs `Szachraj` (Cenega / Wiki PL)** — jedyna nazwa, przy której warto rozważyć przyjęcie pudełkowego **Szachraja** ze względu na ogromną rozpoznawalność i ludowo-pogański klimat (albo świadomie pozostać przy poważniejszym **Oszuście**).
3. ***Blackjack*: `Blackjack` (GLOSSARY) vs `Pałka` (Cenega / GOL / Wiki PL)** — w wydaniach pudełkowych i poradnikach dominuje **Pałka**; warto zdecydować, czy zostawić anglicyzm *Blackjack*, czy przejść na *Pałkę*.
4. **Imiona i nazwy własne: `Constantine`, `Viktoria`, `Cutty`, `Quintus`, `Cragscleft`, `Dayport`, `Kościany Skarbiec` (GLOSSARY) vs `Konstantyn`, `Wiktoria`, `Kusy`, `Kwintus`, `Więzienie Rozpadlin`, `Dzienny Port`, `Kościelisko` (Cenega / Wiki PL)** — rekomendacja: **zostać przy obecnych formach w `GLOSSARY.md`**, ponieważ unikają sztucznych kalek (*Dzienny Port*, *Więzienie Rozpadlin*, *Kościelisko*) i zachowują spójną konwencję współczesnych lokalizacji.
5. **Potwory (*burricks, craymen, haunty, ape beasts, bugbeasts, ratmen*)** — rekomendacja: **zostać przy rdzeniach angielskich z `GLOSSARY.md`** (ewentualnie rozważyć zapis `burrick / burricki` zamiast `burrik / burriki`, zgodnie z powszechnym uzusem PL).
