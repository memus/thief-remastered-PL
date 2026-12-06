---
title: "Audyt językowy cz. 1: UI, cele misji, nazwy i opisy przedmiotów"
ticket: ../tickets/audit-02a-jezyk-ui-i-cele.md
scope:
  - "local/localization/loc_polish.txt (linie 1–1218, 2104–3046, 7343–7412)"
  - "reference/loc_english.txt"
  - "GLOSSARY.md"
---

# Audyt językowy cz. 1: UI, cele misji, nazwy i opisy przedmiotów

Przegląd sekcji interfejsu (`[rmlui/*]`, `[intrface/*]`), celów misji (`[intrface/miss1..24/goals]`) oraz nazw i opisów przedmiotów (`[strings/*]`) pod kątem kalek z języka angielskiego, nieczytelnych w Polsce idiomów, błędów kontekstowych i nienaturalnej składni.

Ogólna jakość tłumaczenia w badanych zakresach jest wysoka i zgodna z [GLOSSARY.md](../../GLOSSARY.md) (zachowane nazwy frakcji, artefaktów, ekwipunku i rejestr Garretta). Znaleziono **20** miejsc wymagających lub wartych korekty: **3 wysokiej wagi**, **8 średniej wagi** i **9 niskiej wagi**.

---

## Znaleziska o wysokiej wadze (błędy kontekstowe, utrata sensu, mylące kalki)

### 1. `[rmlui/ach_main]` `$ttdpr_body_builder_name` (linia 611)
- **EN**: `"Body Builder"` *(opis: `Placed all 5 Golden Bones in the sarcophagus in 'Down in the Bonehoard'`)*
- **Obecne PL**: `"Kulturysta"`
- **Problem**: Utrata gry słów i błąd kontekstowy. Angielskie *Body Builder* to podwójne znaczenie: „kulturysta” oraz dosłownie „budowniczy ciała” (złożenie szkieletu z 5 Złotych Kości w sarkofagu). Samo „Kulturysta” w świecie *Thiefa* brzmi anachronicznie i absurdalnie, bo nie oddaje związku z kośćmi.
- **Proponowana poprawka**: `"Budowniczy ciała"` (lub `"Składacz kości"`).
- **Uzasadnienie**: „Budowniczy ciała” zachowuje dwuznaczność (nawiązanie do kulturystyki/anatomii i do składania szkieletu), a dodatkowo puszcza oko do bóstwa Młotowców (*Budowniczego*).

### 2. `[strings/objnames]` `$Name_HotTip` (linia 2874)
- **EN**: `"Hot Tip"`
- **Obecne PL**: `"Gorąca wskazówka"`
- **Problem**: Dosłowna kalka angielskiego idiomu. *Hot tip* oznacza świeżą, poufną, cenną informację (w żargonie przestępczym: „cynk”). W języku polskim nie mówi się „gorąca wskazówka”.
- **Proponowana poprawka**: `"Świeży cynk"` lub `"Gorący cynk"` (ew. `"Cenna wskazówka"`).
- **Uzasadnienie**: „Świeży cynk” brzmi naturalnie po polsku i idealnie pasuje do złodziejskiego rejestru Garretta.

### 3. `[strings/objnames]` `$Name_Jar` (linia 2838)
- **EN**: `"Canister"`
- **Obecne PL**: `"Kanister"`
- **Problem**: Błąd kontekstowy (*false friend*). W realiach *Thiefa* `Canister` to niewielki pojemnik, puszka lub słój (np. kuchenny/alchemiczny). Polskie słowo „kanister” kojarzy się niemal wyłącznie ze współczesnym zbiornikiem na paliwo.
- **Proponowana poprawka**: `"Pojemnik"` (lub `"Puszka"` / `"Słój"`).
- **Uzasadnienie**: Unika anachronizmu i błędnego skojarzenia z motoryzacją.

---

## Znaleziska o średniej wadze (kalki składniowe, powtórzenia UI, zgrzyty rejestru)

### 4. `[rmlui/stats]` `$healingTaken` (linia 161), `[intrface/debrief]` `$text_11` (linia 908), `[intrface/rcs/debrief]` `$text_10` (linia 2270)
- **EN**: `"Healing Taken"` / `" Healing Taken: "` / `" Healing Taken "`
- **Obecne PL**: `"Użyte leczenie"` / `" Użyte leczenie: "` / `" Użyte leczenie "`
- **Problem**: Kalka z angielskiego (*healing taken*). Po polsku nie mówi się „użyć leczenia” (można użyć mikstury leczniczej albo odzyskać zdrowie; licznik zlicza wyleczone punkty życia).
- **Proponowana poprawka**: `"Odzyskane zdrowie"` / `" Odzyskane zdrowie: "` / `" Odzyskane zdrowie "` (lub zwięźlej: `"Leczenie"`).
- **Uzasadnienie**: Naturalna polszczyzna i precyzyjny opis licznika statystyk.

### 5. `[intrface/debrief]` `$text_1` + `$text_2` (linie 878, 881) oraz `[intrface/rcs/debrief]` `$text_0` + `$text_1` (linie 2240, 2243)
- **EN**: `"Found "` + `" Loot out of "` (debrief) oraz `"Total Loot"` + `" Loot out of "` (rcs/debrief)
- **Obecne PL**: `"Znaleziono "` + `" łupu z "` (daje: *„Znaleziono 1500 łupu z 2000”*) oraz `"Łączny łup"` + `" łupu z "` (daje: *„Łączny łup 1500 łupu z 2000”*)
- **Problem**: W `[intrface/rcs/debrief]` dochodzi do rażącego powtórzenia („Łączny łup … łupu z …”), a w obu miejscach szyk „X łupu z Y” brzmi niezręcznie.
- **Proponowana poprawka**:
  - `intrface/debrief`: `$text_1 = "Zebrany łup: "`, `$text_2 = " z "` (lub `$text_1 = "Łup: "`, `$text_2 = " z "`).
  - `intrface/rcs/debrief`: `$text_0 = "Łączny łup: "`, `$text_1 = " z "`.
- **Uzasadnienie**: Eliminuje powtórzenie słowa „łup” i poprawia czytelność podsumowania misji.

### 6. `[rmlui/ach_main]` `$ttdpr_ttm_switcharoo_desc` (linia 670)
- **EN**: `"Placed a body into the drowning pit in 'Faraway Tides' (The Tarnished Mirror)"`
- **Obecne PL**: `"Wrzuć ciało do jamy do topienia w misji „Odległe pływy” (The Tarnished Mirror)"`
- **Problem**: Czasownik „topić” w polszczyźnie oznacza zarówno zatapianie w wodzie, jak i przetapianie metalu (co dodatkowo pojawia się w sąsiednim osiągnięciu *Czas/Zeitgeist* o przetapianiu młotów). „Jama do topienia” może brzmieć jak „piec/jama do przetapiania”.
- **Proponowana poprawka**: `"Wrzuć ciało do dołu do topienia..."` lub `"do studni topielców"` / `"do dołu z wodą"`.
- **Uzasadnienie**: Jednoznacznie wskazuje na utopienie w wodzie, a nie przetopienie.

### 7. `[intrface/miss17/goals]` `$fiction_12` i `$text_12` (linie 2592–2593)
- **EN**: `"So pickpocket, rob, steal, hide, and even run if you have to, but don't kill anyone."`
- **Obecne PL**: `"Stosuj kieszonkostwo, okradaj, chowaj się, a w razie potrzeby nawet uciekaj, ale nikogo nie zabijaj."`
- **Problem**: „Stosuj kieszonkostwo” brzmi jak termin z kodeksu karnego lub podręcznika, nienaturalny w narracji celu misji.
- **Proponowana poprawka**: `"Okradaj kieszenie, rabuj, kradnij, chowaj się..."` (lub `"Czyść kieszenie, okradaj..."`).
- **Uzasadnienie**: Dynamiczny, potoczny czasownik pasujący do ciągu czasowników w trybie rozkazującym.

### 8. `[intrface/miss2/goals]` `$fiction_0` (linia 2614)
- **EN**: `"Sneak into Lord Bafford's manor and case the place."`
- **Obecne PL**: `"Zakradnij się do dworu lorda Bafforda i rozejrzyj po okolicy."`
- **Problem**: Przesunięcie sensu: *case the place* oznacza tu zbadanie wnętrza samego dworu (*the place* = *the manor*), tymczasem „po okolicy” sugeruje teren na zewnątrz posiadłości.
- **Proponowana poprawka**: `"Zakradnij się do dworu lorda Bafforda i rozejrzyj się po posiadłości."` (lub `"zrób rozpoznanie"`).
- **Uzasadnienie**: Wierniejsze oddanie intencji celu (rozpoznanie dworu od środka).

### 9. `[intrface/miss23/goals]` `$fiction_1` (linia 7380)
- **EN**: `"After trying to drown you, The Duchess returned here with her handmirror."`
- **Obecne PL**: `"Po próbie utopienia cię Księżna wróciła tutaj ze swoim lusterkiem ręcznym."`
- **Problem**: Ciężka, nienaturalna kalka składniowa angielskiej konstrukcji *After + -ing*. Rzeczownik odczasownikowy z zaimkiem „cię” („Po próbie utopienia cię”) brzmi sztucznie.
- **Proponowana poprawka**: `"Po tym, jak próbowała cię utopić, Księżna wróciła tutaj ze swoim lusterkiem ręcznym."`
- **Uzasadnienie**: Naturalne zdanie podrzędne czasowe w języku polskim.

### 10. `[intrface/miss24/goals]` `$fiction_1`, `$fiction_2`, `$fiction_3` (linie 7400, 7402, 7404)
- **EN**: `"Plunder 700 worth for your troubles, if you can."`
- **Obecne PL**: `"Zrabuj kosztowności warte 700 w ramach zadośćuczynienia, jeśli zdołasz."`
- **Problem**: „W ramach zadośćuczynienia” ma zbyt oficjalny, prawniczo-urzędowy wydźwięk jak na wewnętrzny monolog Garretta.
- **Proponowana poprawka**: `"Zrabuj kosztowności warte 700 za fatygę, jeśli zdołasz."` (lub `"za swoje trudy"`).
- **Uzasadnienie**: Oddaje potoczny, lekko ironiczny ton angielskiego *for your troubles*.

### 11. `[intrface/miss21/goals]` `$fiction_0` (linia 7344)
- **EN**: `"After the Constantine job fell apart, you've been scraping by with whatever amateur jobs crop up."`
- **Obecne PL**: `"Odkąd robota u Constantine’a legła w gruzach, łapiesz się każdej amatorskiej fuszerki, jaka się nawinie."`
- **Problem**: „Fuszerka” oznacza źle wykonaną, partacką pracę, a nie drobne, podrzędne zlecenie. Garrett nie robi fuszerek — łapie się byle jakich małych robótek.
- **Proponowana poprawka**: `"...łapiesz się każdej drobnej fuchy, jaka się nawinie."` (lub `"każdej amatorskiej robótki"`).
- **Uzasadnienie**: „Fucha” / „robótka” oddaje dorywczy, mało prestiżowy charakter zleceń bez sugerowania partactwa.

---

## Znaleziska o niskiej wadze (drobna stylistyka, niuanse UI i aluzje)

### 12. `[rmlui/shop]` `$count` (linia 137)
- **EN**: `"Count"`
- **Obecne PL**: `"Ilość"`
- **Problem**: W odniesieniu do policzalnych sztuk ekwipunku w sklepie poprawniejsza jest „Liczba” („Ilość” dotyczy rzeczowników niepoliczalnych).
- **Proponowana poprawka**: `"Liczba"`

### 13. `[rmlui/video_mode]` `$fullscreenExclusive` (linia 397)
- **EN**: `"Fullscreen (Exclusive)"`
- **Obecne PL**: `"Pełny ekran (wyłączny)"`
- **Problem**: Lekka kalka techniczna; sam przymiotnik „wyłączny” brzmi nieco niejasno bez rzeczownika „tryb”.
- **Proponowana poprawka**: `"Pełny ekran (tryb wyłączny)"`

### 14. `[rmlui/ach_main]` `$ttdpr_all_torc_name` (linia 619)
- **EN**: `"He was all Torc"` *(opis: `Found the Serpentyle Torc in 'The Haunted Cathedral' on Hard or Expert`)*
- **Obecne PL**: `"Wężowy naszyjnik"`
- **Problem**: Utrata angielskiej gry słów (*all talk* = dużo gadania, mało czynów); tytuł osiągnięcia powtarza jedynie nazwę przedmiotu z opisu poniżej.
- **Proponowana poprawka**: `"Same słowa"` lub `"Słowa na wiatr"` (ew. pozostawić, jeśli priorytetem jest dosłowna identyfikacja przedmiotu).

### 15. `[rmlui/ach_main]` `$ttdpr_he_aint_heavy_name` (linia 625)
- **EN**: `"He ain't heavy"` *(opis: `Buried Brother Martello and Brother Renault in 'Return to the Cathedral'`)*
- **Obecne PL**: `"Wcale nie jest ciężki"`
- **Problem**: Nawiązanie do angielskiego idiomu/piosenki *„He ain't heavy, he's my brother”* (w misji nosi się zwłoki Brata Martella i Brata Renaulta). W polskim przekładzie bez drugiego członu aluzja do „brata” zanika, choć zdanie pozostaje poprawne dosłownie.
- **Proponowana poprawka**: `"Braterski ciężar"` lub `"To przecież mój brat"` (opcjonalnie).

### 16. `[intrface/misc]` `$Loot_2` (linia 2125)
- **EN**: `"Goods"`
- **Obecne PL**: `"Towary"`
- **Problem**: W podziale łupów (*Złoto / Klejnoty / Towary*) kategoria *Goods* obejmuje kosztowności użytkowe (dzbany, talerze, obrazy, statuetki), a nie towary handlowe.
- **Proponowana poprawka**: `"Kosztowności"` lub `"Dobra"` (opcjonalnie — „Towary” są krótkie i zrozumiałe w tabeli).

### 17. `[intrface/miss5/goals]` `$text_1` (linia 2673)
- **EN**: `"Loot the Hammer temple for at least 1,000."`
- **Obecne PL**: `"Złup Świątynię Młotowców na co najmniej 1000."`
- **Problem**: Czasownik „złupić” nie łączy się naturalnie z przyimkiem „na” („złupić coś na kwotę”).
- **Proponowana poprawka**: `"Okradnij Świątynię Młotowców na co najmniej 1000."` lub `"Złup w Świątyni Młotowców co najmniej 1000."`

### 18. `[intrface/miss5/goals]` `$text_9` (linia 2689)
- **EN**: `"Head for the safety of your neighborhood."`
- **Obecne PL**: `"Dotrzyj do bezpiecznej okolicy swojego domu."`
- **Problem**: Lekka kalka angielskiego *the safety of your neighborhood*.
- **Proponowana poprawka**: `"Wróć bezpiecznie do swojej dzielnicy."`

### 19. `[intrface/miss9/goals]` `$text_3` (linia 2741)
- **EN**: `"Recover the Keeper medallions from the lost expedition"`
- **Obecne PL**: `"Odzyskaj medaliony Strażników po zaginionej wyprawie."`
- **Problem**: Niezgrabny przyimek „po” w tym zestawieniu („medaliony po wyprawie”).
- **Proponowana poprawka**: `"Odzyskaj medaliony Strażników z zaginionej wyprawy."`

### 20. `[strings/objnames]` `$Name_CemKey` i `$Name_ckey` (linie 2893, 2902)
- **EN**: `"Cemetery Key"`, `"Courtyard Key"`
- **Obecne PL**: `"Klucz na cmentarz"`, `"Klucz na dziedziniec"`
- **Problem**: Potoczna konstrukcja „klucz na + biernik” zamiast standardowego „klucz do + dopełniacz”.
- **Proponowana poprawka**: `"Klucz do cmentarza"`, `"Klucz do dziedzińca"` (analogicznie do sąsiedniego `"Klucz do zbrojowni"` czy `"Klucz do piwnicy"`).
