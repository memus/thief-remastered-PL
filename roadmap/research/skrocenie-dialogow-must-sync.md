---
title: "Research: skrócenie i przyspieszenie kwestii must-sync (atempo > 1.35x)"
parent_map: "memus/thief-remastered-PL#5"
related_tickets: ["memus/thief-remastered-PL#4", "memus/thief-remastered-PL#8"]
status: approved
---

# Research: skrócenie i przyspieszenie dialogów `must-sync` (`atempo > 1.35x`)

Analiza początkowej puli **269** kwestii `must-sync` (po audycie i przeniesieniu 60 ostatnich linii oraz 12 linii `miss1.mis` zredukowanej do **197** w [`dub_work/sync_policy.json`](../../dub_work/sync_policy.json)) pod kątem eliminacji nienaturalnie wysokiego przyspieszenia `ffmpeg atempo` przed uruchomieniem regeneracji w **#4**.

## 1. Skala problemu

| Próg `atempo_factor` | Liczba plików `must-sync` | W tym ostatnie linie konwersacji | Pozostałe (nie-ostatnie) |
| :--- | ---: | ---: | ---: |
| `> 1.20x` | 150 | 32 | 118 |
| `> 1.35x` | **69** | **20** | **49** |
| `> 1.50x` | 36 | 11 | 25 |
| `> 1.75x` | 12 | 6 | 6 |
| `> 2.00x` | 3 | 1 | 2 |

Zakres `1.20x–1.35x` jest w większości przypadków akceptowalny odsłuchowo. Główny problem dotyczy **69 plików `> 1.35x`**, które rozpadają się na trzy odrębne grupy:
- **20 ostatnich linii konwersacji** — potencjalnie w ogóle nie wymagają `must-sync` (0 kosztu TTS, bezstratny `--postprocess-only`),
- **31 nie-ostatnich linii** *(początkowo 33 przed przeniesieniem `KE1M0128`/`KE1M0129` do `free-duration`)* — można je naturalnie skrócić lub usunąć sztuczne pauzy (`...`, `—`) w `dub_work/overrides/*.json` (z zachowaniem zasad [`GLOSSARY.md`](../../GLOSSARY.md)),
- **16 nie-ostatnich linii** — tekst jest już maksymalnie zwięzły; rozwiązaniem jest natywny parametr `speed` (`1.15–1.20`) w API ElevenLabs (`scripts/dub_voices.py`) zamiast samego `atempo`.

---

## 2. Grupa A: Ostatnie linie konwersacji `> 1.35x` (20 plików)

W `TrapConverse` ostatnia kwestia wymiany zdań nie ma po sobie kolejnego pliku audio. Po weryfikacji w `.mis` (brak kolejnego `PlaySound` po ostatniej linii) te pliki mogą przejść z `must-sync` do `free-duration` (z łącznie **60** ostatnich linii w całej puli 269 `must-sync`).

| `atempo` | EN (s) | Plik | Akcja | Obecny `text_tts` |
| ---: | ---: | :--- | :--- | :--- |
| `3.511x` | 0.92 | `Hammer2/HM2C1702` | `tts-regenerate` | Niech i z tobą kroczy. *(poprzednio: I z tobą.)* |
| `1.966x` | 2.21 | `Hammer3/HM3C2502` | `keep-or-sync` | Nie, jeszcze nie! |
| `1.876x` | 1.52 | `sv2/SV2C1302` | `keep-or-sync` | Dziś wieczorem przez jakiś czas nie. |
| `1.814x` | 1.11 | `Hammer2/HM2C2202` | `keep-or-sync` | Dzięki ci, Bracie. |
| `1.805x` | 0.97 | `Hammer2/HM2C1802` | `keep-or-sync` | Dobry wieczór. |
| `1.793x` | 1.29 | `sv1/SV1C1502` | `keep-or-sync` | Wkrótce powinno być po robocie. |
| `1.698x` | 1.25 | `GUARD1/SG1C3202` | `keep-or-sync` | Nie. Dość spokojnie. |
| `1.640x` | 2.26 | `thief2/TH206103` | `tts-regenerate` | [sighs] Nigdy nie powinienem był wstępować do Gildii. |
| `1.549x` | 3.87 | `GUARD1/SG110201` | `keep-or-sync` | Każdy intruz lepiej niech ma nadzieję, że dorwiemy go pierwsi, zanim zrobią to Magowie Dłoni. |
| `1.547x` | 2.81 | `GUARD1/SG1C1805` | `tts-regenerate` | Założę się, że niedługo w ogóle nie będzie można spuścić wody. |
| `1.532x` | 2.17 | `GUARD2/SG2C3002` | `keep-or-sync` | Bywało lepiej... Bywało lepiej. |
| `1.466x` | 15.22 | `ConTrick/CONPOM6` | `keep-or-sync` | [ominously] Nocy, zdław światło... *(ostatnia strofa rytuału — wymaga sprawdzenia timera końcowego w `miss16.mis`)* |
| `1.464x` | 3.55 | `sv2/SV2C0904` | `keep-or-sync` | Myślę, że to przez ten dom. Te wszystkie cienie... działają na człowieka. |
| `1.458x` | 1.38 | `Hammer1/HM1C2302` | `keep-or-sync` | Szczęśliwe spotkanie. |
| `1.422x` | 1.11 | `GUARD1/SG1C3602` | `keep-or-sync` | Tu nic specjalnego. |
| `1.407x` | 4.93 | `GUARD1/SG110103` | `keep-or-sync` | Uznałem, że najlepiej nie zadawać pytań. Złoto, które mi płacą, odpowiada na wszystkie moje pytania. |
| `1.381x` | 4.11 | `THIEF1/TH106704` | `keep-or-sync` | Pewnie Garrett. Tylko on jest dość przebiegły i dość szalony, żeby odwalić taką robotę. |
| `1.365x` | 1.11 | `sv2/SV2C1202` | `keep-or-sync` | Nie mogę narzekać. |
| `1.357x` | 2.08 | `sv2/SV2C1402` | `keep-or-sync` | Taa, jeszcze mnóstwo roboty. |
| `1.353x` | 1.20 | `GUARD2/SG2C2203` | `keep-or-sync` | Ja na pewno nie! |

---

## 3. Grupa B1: Nie-ostatnie linie `> 1.35x` do skrócenia lub usunięcia pauz (31 plików; 2 przeniesione do `free-duration`)

Propozycje zachowują sens, rejestr frakcji i zasady [`GLOSSARY.md`](../../GLOSSARY.md). W przypadku akceptacji warto zaktualizować zarówno `dub_work/overrides/*.json`, jak i `local/localization/loc_polish.txt` (tam, gdzie zmienia się treść słów, nie tylko pauzy).

| `atempo` | EN (s) | Plik | Oryginał EN | Obecny `text_tts` | Proponowany krótszy `text_tts` | Co zyskujemy |
| ---: | ---: | :--- | :--- | :--- | :--- | :--- |
| `3.244x` | 0.88 | `Hammer2/HM2C2101` | Hail Brother. | Bądź pozdrowiony, Bracie. | Witaj, Bracie. | -3 sylaby (z 7 na 4) |
| `2.411x` | 1.75 | `THIEF1/TH106100` | When partners fight, it's never good. | Kiedy wspólnicy się kłócą, nigdy nie wychodzi z tego nic dobrego. | Kłótnia wspólników nie wróży nic dobrego. | -4 słowa, znacznie krócej |
| `1.966x` | 1.52 | `Hammer2/HM2C2001` | May thy Hammer swing true. | Niech twój Młot uderza celnie. | Niech Młot twój bije celnie. | -2 sylaby, naturalny styl Młotowców |
| `1.821x` | 2.17 | `thief2/TH206901` | Heard he came in pretty late. He get something good? | Słyszałem, że wrócił dość późno. Zgarnął coś dobrego? | Ponoć wrócił późno. Zgarnął coś? | -3 słowa, szybszy rytm |
| `1.767x` | 1.71 | `thief2/TH206701` | We didn't pull that job, did we? | To nie my odwaliliśmy tę robotę, prawda? | To nie nasza robota, prawda? | -2 słowa, -5 sylab |
| `1.748x` | 5.15 | `Garrett/GARC0103` | Good thing you're dying Cutty, or I'd have to kill you for stiffing me... again. | Dobrze, że umierasz, Cutty... inaczej musiałbym cię zabić za to, że mnie wystawiłeś — znowu. | Dobrze, że umierasz, Cutty, bo bym cię zabił za to, że znów mnie wystawiłeś. | Usunięcie `...` i `—`, -3 słowa |
| `1.731x` | 1.84 | `Hammer3/HM3C0802` | Surely not for many years...? | Z pewnością nie przez wiele jeszcze lat...? | Chyba nie przez długie lata? | Usunięcie `...`, -3 sylaby |
| `1.696x` | 2.44 | `Hammer2/HM2C1302` | How durst he! Had he no shame? | [angry] Jakże on śmiał! Czy nie miał za grosz wstydu? | [angry] Jak śmiał! Bez wstydu! | -5 słów, mocniejszy okrzyk |
| `1.674x` | 1.25 | `THIEF1/TH106806` | His silver scepter! | Na jego srebrne berło! | Jego srebrne berło! | Poprawka błędu sensu + krócej |
| `1.673x` | 1.94 | `sv2/SV2C1801` | You lose a button? I found one in the hall. | Zgubiłeś guzik? Znalazłam jeden w korytarzu. | Zgubiłeś guzik? Leżał w holu. | -4 sylaby |
| `1.653x` | 3.27 | `Hammer2/HM2C1503` | Dolan sayeth the boy shall live, but may leave The Order. | Dolan powiada, że chłopak przeżyje, lecz może opuścić Zakon. | Dolan rzecze, że chłopak przeżyje, lecz może odejść z Zakonu. | Minimalnie krócej + wyższy `speed` |
| `1.636x` | 1.29 | `thief2/TH206703` | Well, who then? | No to kto w takim razie? | Więc kto? | -4 słowa, idealnie pod 1.29s |
| `1.628x` | 2.77 | `THIEF1/TH106600` | I hear some independent is doing some heavy operating in the city. | Słyszałem, że jakiś wolny strzelec kręci grube interesy w Mieście. | Ponoć jakiś samotnik kręci grube roboty w Mieście. | -3 sylaby |
| `1.611x` | 4.22 | `Garrett/GARC0101` | All right, old man. Let's get you out of here and me my money. | Dobra, staruszku... Wyciągnijmy cię stąd, a dla mnie moją kasę. | Dobra, staruszku. Wyciągam cię stąd i biorę swoją kasę. | Usunięcie `...`, bardziej zwarte |
| `1.595x` | 3.32 | `THIEF1/TH106810` | Some Hammerite named Karras offered Bafford something in exchange for him. | Jakiś Młotowiec nazwiskiem Karras zaoferował Baffordowi coś w zamian za niego. | Młotowiec Karras dał Baffordowi coś w zamian za niego. | -3 słowa, -7 sylab |
| `1.574x` | 2.17 | `sv1/SV1C0103` | Where is he then? I haven't seen him tonight. | To gdzie on jest? Nie widziałem go dziś wieczorem. | Gdzie on jest? Nie widziałem go dziś. | -2 słowa, -4 sylaby |
| `1.555x` | 3.18 | `sv2/SV206303` | Of course. At this rate I'll win all your tips for the night! | Oczywiście. W tym tempie wygram wszystkie twoje napiwki z całej nocy! | Jasne. Zaraz wygram wszystkie twoje napiwki tej nocy! | -3 słowa |
| `1.543x` | 3.60 | `THIEF1/TH106702` | You taffer! If we pulled a job on one of Ramirez' people, it would be war! | Ty szujo! Gdybyśmy wywinęli taki numer komuś od Ramireza, mielibyśmy wojnę! | Ty szujo! Numer na ludziach Ramireza to byłaby wojna! | -3 słowa, -6 sylab *(już w `tts-regenerate`)* |
| `1.532x` | 5.07 | `Hammer2/HM2C0903` | Verily. Some have told me it was his own brethren who, in sin, didst turn him in. | Zaprawdę. Niektórzy powiadali mi, że to jego właśni kamraci, w grzechu swym, go wydali. | Zaprawdę. Rzeczono mi, że właśni bracia w grzechu go wydali. | -4 słowa, styl Młotowców |
| `1.527x` | 2.77 | `GUARD1/SG1C1003` | What a crummy lot to draw with the master on vacation. | Ale nam się trafił marny przydział, skoro pan jest na wyjeździe. | Marny nam przypadł los, gdy pan wyjechał. | -4 słowa |
| `1.488x` | 3.46 | `GUARD1/SG106203` | Well this vase situation might give you all the action you need. | Cóż, ta cała sprawa z wazą może ci dostarczyć aż nadto wrażeń. | Ta sprawa z wazą da ci aż nadto wrażeń. | -4 słowa |
| `1.477x` | 3.27 | `sv1/SV106302` | Yeah yeah, taffer, just... deal me another hand. | Taa, taa, łajdaku, po prostu... rozdaj kolejną partię. | Taa, łajdaku, rozdaj kolejną partię. | Usunięcie `...`, -3 słowa *(już w `tts-regenerate`)* |
| `1.446x` | 5.54 | `GUARD1/SG110101` | We're here to keep a watch on the commons and to deal with mundane threats. The mages can protect themselves. | Jesteśmy tu, żeby pilnować zwykłych kwater i radzić sobie z przyziemnymi zagrożeniami. Magowie sami potrafią się obronić. | Pilnujemy kwater i zwykłych zagrożeń. Magowie sami się obronią. | -6 słów, dużo naturalniej |
| `1.444x` | 3.41 | `Hammer2/HM2C1202` | Our strength and resolve, 'tis not what it once was. | Nasza siła i stanowczość — nie są już takie jak dawniej. | Nasza siła i wola nie są już jak dawniej. | Usunięcie `—`, -2 słowa |
| `1.442x` | 1.84 | `THIEF1/TH106804` | Not as crazy as what he was after! | Nie tak szalone, jak to, na co polował! | Nie tak szalone jak jego cel! | -4 słowa |
| `1.423x` | 4.89 | `Hammer2/HM2C0901` | Even the Baron doth finally act against evil... when prodded with enough vigor. | Nawet Baron wreszcie występuje przeciw złu... gdy się go dostatecznie mocno przynagli. | Nawet Baron staje przeciw złu, gdy go mocno przynaglić. | Usunięcie `...`, -3 słowa |
| `1.415x` | 3.46 | `GUARD1/SG1C1401` | I hear Grandmauden is gonna put in some Hammer-built security. | Słyszałem, że Grandmauden ma zamontować jakieś zabezpieczenia roboty Młotowców. | Ponoć Grandmauden montuje zabezpieczenia od Młotowców. | -3 słowa |
| `1.389x` | 3.60 | `sv2/SV2C0401` | Cook says the Sir's been yelling at him over the dinners not being posh enough. | Kucharz mówi, że Pan wrzeszczał na niego, bo kolacje nie są dość wytworne. | Kucharz mówi, że Pan krzyczał o za mało wytworne kolacje. | -3 słowa |
| `1.373x` | 6.78 | `KEEPER1/KE1M0129` | To unlock the door, select the key in your inventory. Center the door on-screen until it lights up, then 'Use' the key on the door. | Aby otworzyć drzwi, wybierz klucz z ekwipunku... Wyceluj w drzwi środkiem ekranu, aż się podświetlą, a następnie użyj klucza na drzwiach. | *(przeniesione do `free-duration` — `miss1.mis` `VOTrap`/`SchemaDone`)* | 0 kosztu TTS |
| `1.373x` | 2.86 | `KEEPER1/KE1M0128` | The door is locked, but the key from the table will open it. | Drzwi są zamknięte na klucz, ale otworzy je klucz ze stołu. | *(przeniesione do `free-duration` — `miss1.mis` `VOTrap`/`SchemaDone`)* | 0 kosztu TTS |
| `1.368x` | 3.04 | `sv2/SV2C0201` | I swear I've never seen the river this low. | Przysięgam, nigdy nie widziałam tak niskiego poziomu rzeki. | Nigdy nie widziałam tak niskiej rzeki. | -3 słowa |
| `1.363x` | 3.00 | `GUARD2/SG2C0706` | Yeah, but the... wrong kind of people... | Taa, ale to byli... nieodpowiedni ludzie... | Taa, ale nie tacy ludzie... | Usunięcie środkowego `...`, -2 słowa |
| `1.355x` | 4.57 | `sv2/SV2C1003` | I heard the buildings were evil spirit stone. They gobbled up who lived there! | Słyszałam, że te budynki są ze złego kamienia duchów. Pożarły tych, którzy tam mieszkali! | Ponoć te domy są ze złego kamienia. Pożarły mieszkańców! | -5 słów |

---

## 4. Grupa B2: Nie-ostatnie linie `> 1.35x` już zwięzłe tekstowo (16 plików)

Dalsze skracanie tekstu zepsułoby sens lub brzmienie. Rozwiązaniem jest wygenerowanie ich z natywnym parametrem `speed` w API ElevenLabs (`1.15–1.20`) w `scripts/dub_voices.py` (zamiast samego `atempo`):

- `Hammer2/HM2C1901` (`1.902x`, `1.20s`): *Chwała Budowniczemu.*
- `sv1/SV1C0101` (`1.741x`, `1.06s`): *Spokojnie, prawda?*
- `GUARD1/SG1C3101` (`1.697x`, `0.92s`): *Spokojnej warty.*
- `Hammer2/HM2C0704` (`1.527x`, `1.80s`): *Przyjdą deszcze, to minie.*
- `sv2/SV2C1501` (`1.519x`, `0.78s`): *Długa noc?*
- `GUARD1/SG1C2301` (`1.494x`, `1.57s`): *Szef jest dziś niebezpieczny.*
- `thief2/TH206801` (`1.449x`, `1.25s`): *Nie, a co się stało?*
- `Hammer2/HM2C0702` (`1.434x`, `1.89s`): *Tak już jest od czasu renowacji.*
- `GUARD2/SG2C2201` (`1.415x`, `1.52s`): *Myślisz, że coś się wydarzy?*
- `sv2/SV2C0302` (`1.404x`, `1.34s`): *Co za bezczelność!*
- `GUARD1/SG1C0803` (`1.383x`, `1.61s`): *Szkoda. Był niezły.*
- `sv2/SV2C0704` (`1.373x`, `1.80s`): *Więc zostałeś i patrzyłeś?*
- `sv1/SV1C0804` (`1.365x`, `1.48s`): *To ciężkie, wiem.*
- `sv2/SV2C0605` (`1.361x`, `3.23s`): *Moja siostra! Pracuje dla damy, która szyje suknie Felicii.*
- `GUARD1/SG1C0801` (`1.357x`, `1.66s`): *Załapałeś się dziś na tego bażanta?* *(już w `tts-regenerate`)*
- `GUARD2/SG2C1601` (`1.350x`, `1.84s`): *Słyszałem, że przyjmujesz zakłady!*

---

## 5. Rekomendowany plan przed `#4`

1. **Zweryfikować w `.mis` 20 ostatnich linii `> 1.35x` (Grupa A)** — potwierdzone przenieść do `free-duration` (zysk: 0 kosztu TTS, znika najgorszy przypadek `3.51x`).
2. **Zatwierdzić i wdrożyć skrócenia z Grupy B1 (31 plików)** w `dub_work/overrides/*.json` oraz `local/localization/loc_polish.txt` (przy okazji naprawia błędne tłumaczenie `TH106806`: *„Na jego srebrne berło!”* → *„Jego srebrne berło!”*; `KE1M0128`/`KE1M0129` przeniesione do `free-duration`).
3. **Dodać obsługę `speed` (np. per-override lub CLI `--speed 1.15–1.20`) w `scripts/dub_voices.py`** dla kwestii z Grupy B1/B2, aby TTS generował je naturalnie szybciej i ograniczał `atempo` do bezpiecznego progu `<= 1.25x`.
