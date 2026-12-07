# Audyt językowy cz. 3: Dialogi i napisy (`[subtitles]`, cz. 1)

**Zakres:** `local/localization/loc_polish.txt` (linie 3047–5200: `[subtitles/util]`, `[subtitles/names]`, cz. 1 `[subtitles]`) w porównaniu z `reference/loc_english.txt` oraz `GLOSSARY.md`.  
**Status:** Analiza zakończona (bez edycji `loc_polish.txt`).

---

## Podsumowanie ogólne

Przejrzany fragment obejmuje etykiety nazw postaci oraz dialogi i monologi: Ape Beastów (`$AB1*`, `$AB2*`), Constantine’a (`$CON*`), Cutty’ego (`$CUT*`), Oka (`$EYE*`), Garretta (`$GAR*`), Strażników (`$SG1*`–`$SG3*`), Młotowców (`$HM1*`–`$HM3*`), Hauntów (`$HH1*`), Pustelnika/Raoula (`$HMT*`), Strażników/Keeperów (`$KE1*`, `$KE2*`), Magów (`$MG1*`, `$MG2*`), Brata Murusa (`$MUR*`) oraz Śpiewaków Operowych (`$OP1*`).

Ogólna jakość tłumaczenia jest wysoka — dobrze oddano rejestr Młotowców, gwarę Pogan, suchy humor Garretta oraz większość odniesień kulturowych (np. parodia *Makbeta* w `$OP1A3S_2`, *H.M.S. Pinafore* w `$HMTA0SI2`, *Matrix* w `$MG1BAK_6`). Zidentyfikowano jednak **39 konkretnych problemów** (kalki składniowe i leksykalne, dosłowne idiomy, błędy gramatyczne/literówki, utracona gra słów) oraz kilka drobnych uwag stylistycznych/technicznych.

---

## 1. `[subtitles/names]` (linie 3051–3082) — brak wpływu na dubbing WAV

| Klucz | Linia | EN | Obecne PL | Problem | Proponowana poprawka | Wpływ na WAV |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| `$name_GUARD` / `$name_KEEPER` | 3059, 3063 | `GUARD` / `KEEPER` | `STRAŻNIK` / `STRAŻNIK` | Obie frakcje mają w napisach identyczną etykietę `STRAŻNIK`. W `GLOSSARY.md` *Keepers* to kanonicznie *Strażnicy*, co powoduje kolizję z *Guards*. | Pozostawić (zgodnie z `GLOSSARY.md`) lub rozważyć rozróżnienie w etykietach (np. `WARTOWNIK` dla Guard, choć w grze są też Strażnicy Miejscy). Warto mieć na uwadze w UI. | **Nie** |
| `$name_FISHMAN` / `$name_FISHWOMAN` | 3079, 3080 | `FISHMAN` / `FISHWOMAN` | `RYBOLUD` / `RYBOLUDKA` | Neologizm „Rybolud” brzmi dość koślawo w l.poj. (lepiej np. „Ryboludź”, choć „Rybolud” bywa używane w RPG). | Rozważyć `RYBOLUDŹ` / `RYBOLUDKA` (opcjonalnie). | **Nie** |

---

## 2. Ape Beasty / Poganie (`$AB1*`, `$AB2*`, linie 3084–3371)

| Klucz | Linia | EN | Obecne PL | Problem | Proponowana poprawka | Wpływ na WAV |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| `$AB1A1_W1` | 3087 | `Hey! Whatsie that, you?` | `Hej! Co to takiego, ty?` | Kalka angielskiego pytania z zaimkiem `, you?` na końcu zdania. | `Hej! Co to takiego, hę?` lub `Hej, ty! Co to takiego?` | **Tak** (`ape1`) |
| `$AB1A2__1` | 3102 | `Hhhgh... Knowing you're there now.` | `Hhhgh... Wiem, żeś tam teraz jest.` | Kalka szyku z `now` na końcu zdania; „żeś tam teraz jest” brzmi nienaturalnie. | `Hhhgh... Teraz wiem, żeś tam jest.` lub `Hhhgh... Wiem, żeś tam jest.` | **Tak** (`ape1`) |
| `$AB1A3NA6` | 3118 | `Hgghh! Where's your shadows now, manflesh!` | `Hgghh! Kaj twoje cienie teraz, cłecze miącho!` | Kalka składniowa z EN (brak orzeczenia + `teraz` na końcu). | `Hgghh! Kaj są twoje cienie, cłecze miącho!` lub `Na nic ci teraz cienie, cłecze miącho!` | **Tak** (`ape1`) |
| `$AB1ALMA3` | 3126 | `Alarm for you! Sound your death!` | `Alarm na ciebie! Dźwięk twej śmierci!` | Błąd tłumaczenia/kalka: angielskie `Sound` to tutaj czasownik (*ogłoś / zabrzmij*), a nie rzeczownik (*dźwięk*). | `Alarm na ciebie! Niech zabrzmi twa śmierć!` | **Tak** (`ape1`) |
| `$AB1ALMW1` | 3127 | `Sounds you the alarming!` | `Dźwięczcie na alarm!` | Kalka angielskiego `sound the alarm` (*dźwięczeć na alarm* nie funkcjonuje po polsku). | `Bijcie na alarm!` lub `Dzwońcie na alarm!` | **Tak** (`ape1`) |
| `$AB1BKD_1` | 3146 | `Next time you'll bleed!` | `Następnym razem pokrwawisz!` | „Pokrwawisz” w polskim brzmi jak czasownik przechodni (*pokrwawić coś*). | `Następnym razem zakrwawisz!` lub `Następnym razem puszczę ci krew!` | **Tak** (`ape1`) |
| `$AB1SMA_2` | 3216 | `Someone's a naughty boy!` | `Niegrzeczny z kogoś chłopak!` | Kalka konstrukcji `Someone's a...` z niezręcznym „z kogoś”. | `Ktoś tu niegrzeczny był!` lub `Ale z kogoś psotnik!` | **Tak** (`ape1`) |
| `$AB2A3NA4` | 3262 | `Hitsies you, aaaah!` | `Walę cię, aaaach!` | Potoczne „walę cię” ma dziś wulgarno-lekceważące skojarzenie (*mam cię gdzieś*). | `Trafię cię, aaaach!` lub `Biję cię, aaaach!` | **Tak** (`ape2`) |
| `$AB2AMBW2` | 3279 | `Aaagh! A sniper bloods me!` | `Aaagh! Strzelec z ukrycia mnie krwawi!` | Błąd gramatyczny: kalka przechodniego użycia *bloods me* (po polsku nie można *krwawić kogoś*). | `Aaagh! Strzelec z ukrycia krew ze mnie puszcza!` lub `...mnie ranił!` | **Tak** (`ape2`) |
| `$AB2HIT_3` | 3315 | `The green which leaves my own life!` | `Zieleń, co odbiera mi życie!` | Zmyłka znaczeniowa: to kwestia ataku (`HIT` — gdy potwór trafia gracza). „Odbiera *mi* życie” brzmi, jakby to gracz zadał cios. | `Zieleń, co własne życie zostawia!` lub `Dla zieleni twe życie uchodzi!` | **Tak** (`ape2`) |
| `$AB2RMIS3` | 3344 | `Tell the brotherkin: Watch for a thief!` | `Powiedz pobratymcom: pilnujcie przed złodziejem!` | Błąd rekcji: *pilnować czegoś*, a nie *przed czymś* (*strzec się przed*). | `Powiedz pobratymcom: strzeżcie się złodzieja!` lub `...wypatrujcie złodzieja!` | **Tak** (`ape2`) |
| `$AB2SEC_4` | 3357 | `Tell and warn of this.` | `Powiedzcie innym i ostrzeżcie przed tym.` | Zbyt sztywne, urzędowe brzmienie jak na dziką mowę Ape Beastów. | `Powiedzcie innym, niech mają się na baczności!` | **Tak** (`ape2`) |

---

## 3. Constantine, Cutty, Oko (`$CON*`, `$CUT*`, `$EYE*`, linie 3378–3406)

| Klucz | Linia | EN | Obecne PL | Problem | Proponowana poprawka | Wpływ na WAV |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| `$CONDONE` | 3378 | `It is done! The rule of the mansy stone blind fools falls to me!` | `Dokonało się! Rządy cłeczogłupków ślepych jak kamień na mnie spadają!` | Podwójna kalka idiomów: `stone blind` (*zupełnie ślepi / ślepi jak kret*, nie „jak kamień”) oraz `falls to me` (*przechodzi w moje ręce / przypada mi*, nie „na mnie spada”). | `Dokonało się! Władza tych ślepych jak kret cłekogłupków przechodzi w moje ręce!` | **Tak** (`ConTrick`) |
| `$CONSEE3` | 3389 | `Come calls your death now!` | `Chodź, przyzwij swą śmierć!` | Błędne odczytanie składni: *death calls* = śmierć cię woła (ew. wzywa), a nie „ty przyzywasz śmierć”. | `Chodź, woła cię śmierć!` lub `Chodź na spotkanie swej śmierci!` | **Tak** (`ConTrick`) |
| `$CUTC0107` | 3395 | `...If damp hadn't rotted my lungs... (Coughing)` | `...Gdyby wilgoć nie zgniła mi płuc... (Kaszel)` | Błąd gramatyczny: *zgnić* jest w języku polskim czasownikiem nieprzechodnim (wilgoć nie może „zgnić płuc”). | `...Gdyby mi płuca nie zgniły od wilgoci... (Kaszel)` lub `...Gdyby wilgoć nie przeżarła mi płuc...` | **Tak** (`Cutty`) |

---

## 4. Garrett (`$GAR*`, linie 3407–3621)

| Klucz | Linia | EN | Obecne PL | Problem | Proponowana poprawka | Wpływ na WAV |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| `$GAR011` | 3417 | `Now this is worth the price of admission.` | `To już jest warte ceny biletu.` | Kalka idiomu `worth the price of admission` (w Thiefie Garrett nie kupuje biletu na włamanie). | `To już jest warte zachodu.` lub `Dla czegoś takiego warto było tu przyjść.` | **Tak** (`Garrett`) |
| `$GAR038` | 3444 | `I'll never make any headway against this current!` | `Nie przebiję się pod ten prąd!` | Nienaturalne połączenie „przebić się pod ten prąd” (mówi się *płynąć pod prąd* albo *przebić się przez prąd*). | `Nie przepłynę pod ten prąd!` lub `Nie przebiję się przez ten prąd!` | **Tak** (`Garrett`) |
| `$GAR039` | 3445 | `Barrels like these can provide good cover in a pinch.` | `Takie beczki potrafią dać niezłą osłonę w podbramkowej sytuacji.` | Wyrażenie „w podbramkowej sytuacji” pochodzi ze współczesnego slangu piłkarskiego i gryzie się z realiami Miasta. | `Takie beczki potrafią dać niezłą osłonę w krytycznej chwili.` lub `...w razie potrzeby.` | **Tak** (`Garrett`) |
| `$GARC0103` | 3503 | `...or I'd have to kill you for stiffing me... again.` | `...inaczej musiałbym cię zabić za to, że znów mnie wystawiłeś.` | `stiffing me` w slangu złodziejskim oznacza *nie zapłacić / oszwabić na kasie*, a nie „wystawić” (nie przyjść na spotkanie). | `...za to, że znów mnie wykiwałeś.` lub `...że znów mnie oszwabiłeś.` | **Tak** (`Garrett`) |
| `$GARM0204` | 3509 | `Heh. Could you possible be any more helpful?` | `Heh. Czy mogłeś być jeszcze bardziej pomocny?` | Kalka angielskiego pytania retorycznego (`Could you BE any more...?`). Po polsku brzmi sztucznie. | `Heh. Więcej pomocy nie mogłem sobie wymarzyć.` lub `Heh. Jeszcze tylko czerwony dywan rozwiń.` | **Tak** (`Garrett`) |
| `$GARM0208` | 3514 | `Heh. It's a throne room. How pretentious can you get?` | `Heh. Sala tronowa. Jak bardzo pretensjonalnym można być?` | Kalka angielskiej konstrukcji `How [adj] can you get?`. | `Heh. Sala tronowa. Szczyt pretensjonalności.` lub `...Można być jeszcze bardziej pretensjonalnym?` | **Tak** (`Garrett`) |
| `$GARM0305` | 3520 | `...or I'll have more company than I can handle.` | `...bo będę miał więcej towarzystwa, niż zdołam obsłużyć.` | Kalka czasownika `handle` jako „obsłużyć” (brzmi jak kelner lub recepcjonista). | `...bo będę miał na głowie więcej towarzystwa, niż dam radę załatwić.` | **Tak** (`Garrett`) |
| `$GAROT08` | 3621 | `I think Bafford's got too many bats in his belfry.` | `Myślę, że Bafford ma za dużo nietoperzy pod sufitem.` | Kontaminacja kalki angielskiego idiomu (`bats in his belfry`) z polskim „nierówno pod sufitem”. | `Myślę, że Bafford ma nie po kolei w głowie.` lub `Myślę, że Baffordowi brakuje piątej klepki.` | **Tak** (`Garrett`) |

---

## 5. Strażnicy (`$SG1*`, `$SG2*`, `$SG3*`, linie 3622–4299)

| Klucz | Linia | EN | Obecne PL | Problem | Proponowana poprawka | Wpływ na WAV |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| `$SG1ATB_1` | 3707 | `You're a pincushion now, taffer!` | `Zaraz będziesz jak poduszka na szpilki, tafferze!` | Lekka kalka `pincushion`; po polsku naturalniej *poduszeczka na szpilki* lub *igielnik*, a `taffer` → `łacher` (Cenega). | `Zaraz będziesz jak poduszeczka na szpilki, łacherze!` lub `Zamienię cię w jeża, łacherze!` | **Tak** (`GUARD1`) |
| `$SG1C0801` | 3746 | `You get any of that pheasant tonight?` | `Dostałeś dziś trochę tego bażanta?` | Kalka `get any of that...` (w polskim o jedzeniu mówi się *załapać się na / zjeść / skosztować*, nie „dostać trochę bażanta”). | `Załapałeś się dziś na tego bażanta?` | **Tak** (`GUARD1`) |
| `$SG1C1302` | 3756 | `That black and silver? Yeah, nice.` | `Ta czarno-srebrna? Taa, niezła.` | Błąd spójności rodzajowej w dialogu: `SG2C1301` pyta o „**sprzęt**, jaki noszą osiłki Shemenova” (rodzaj męski), a `SG1C1302` odpowiada w rodzaju żeńskim („Ta czarno-srebrna?”). | `Ten czarno-srebrny? Taa, niezły.` (lub zmiana „sprzęt” na „zbroję” w `$SG2C1301`). | **Tak** (`GUARD1`) |
| `$SG1C1805` | 3765 | `Bet we don't get to count on flushing anything much longer.` | `Założę się, że niedługo nie będziemy już mogli na nic spuścić wody.` | Kalka przechodniego `flush something` — po polsku „spuścić na coś wodę” znaczy coś zupełnie innego (np. zalać coś). | `Założę się, że niedługo w ogóle nie będzie można spuścić wody.` | **Tak** (`GUARD1`) |
| `$SG1CHGA2` | 3784 | `You're dog meat!` | `Jesteś karmą dla psów!` | Dosłowna kalka idiomu `You're dog meat!` (*już po tobie / przerobię cię na karmę dla psów*). | `Przerobię cię na psią karmę!` lub `Psom cię rzucę!` | **Tak** (`GUARD1`) |
| `$SG2BAK_2` | 3952 | `Too much coffees this morning. I'm twitchy as hell. Seems clear.` | `Za dużo kawy dziś rano. Cały chodzę jak na szpilkach. Wygląda na to, że czysto.` | Idiom `chodzić jak na szpilkach` oznacza niecierpliwe wyczekiwanie, podczas gdy `twitchy` od kawy to *roztrzęsiony / nerwowy*. | `Za dużo kawy dziś rano. Cały aż się trzęsę. Wygląda na to, że czysto.` | **Tak** (`GUARD2`) |
| `$SG2C2604` | 4005 | `Bet I know which sort she is!` | `Założę się, że wiem, z której jest grupy!` | Bardzo sztuczne, urzędowe sformułowanie („z której grupy”) w potocznej rozmowie o „dziwkach i lichwiarzach”. | `Założę się, że wiem, do której grupy należy!` lub naturalniej: `Założę się, że wiem, z których ona jest!` | **Tak** (`GUARD2`) |
| `$SG306202` | 4098 | `...when somebody tries to skim off the top.` | `...kiedy ktoś próbuje uszczknąć coś ze szczytu.` | Dosłowna kalka idiomu `skim off the top` (*podebrać coś z utargu / zgarnąć dolę dla siebie*). „Ze szczytu” nie ma tu sensu. | `...kiedy ktoś próbuje podebrać coś z utargu.` lub `...uszczknąć coś z łupu dla siebie.` | **Tak** (`GUARD3`) |
| `$SG3ATB_1` | 4168 | `A yard of pain for you!` | `Łokieć bólu dla ciebie!` | Kalka angielskiej miary długości `yard` (długość strzały). „Łokieć bólu” brzmi po polsku komicznie (jak cios łokciem). | `Masz tu pełną strzałę bólu!` lub `Długi grot prosto w ciebie!` | **Tak** (`GUARD3`) |
| `$SG3ATN_1` | 4171 | `Fall over!` | `Padnij!` | Podczas walki wręcz strażnik chce powalić gracza, a nie wydawać mu komendę wojskową („Padnij!” = kryj się). | `Padaj!` lub `Na ziemię!` | **Tak** (`GUARD3`) |
| `$SG3C0103` | 4194 | `...Last time I was there, there was a real eye-gouging!` | `...Ostatnim razem, jak tam byłem, było prawdziwe wydłubywanie oczu!` | Nienaturalna kalka składniowa `there was a real eye-gouging`. | `...Ostatnim razem, jak tam byłem, to dopiero była krwawa jatka!` lub `...widziałem, jak sobie oczy wydłubywały!` | **Tak** (`GUARD3`) |
| `$SG3HND_3` | 4250 | `Nice love pat, taffer!` | `Miłe klepnięcie na powitanie, tafferze!` | `love pat` to pieszczotliwe/lekkie klepnięcie (ironia przy słabym ciosie), nie „na powitanie”; `taffer` → `łacher` (Cenega). | `Ależ pieszczotliwe klepnięcie, łacherze!` | **Tak** (`GUARD3`) |

---

## 6. Młotowcy (`$HM1*`, `$HM2*`, `$HM3*`, linie 4300–4828)

| Klucz | Linia | EN | Obecne PL | Problem | Proponowana poprawka | Wpływ na WAV |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| `$HM1ATN_8` | 4363 | `Receive thy pounding!` | `Przyjmij należne ci młotowanie!` | Neologizm „młotowanie” (kalka `pounding`) brzmi dość niezręcznie. | `Przyjmij należne ci ciosy!` lub `Spadnie na ciebie mój młot!` | **Tak** (`Hammer1`) |
| `$HM1RBOD2` | 4486 | `There is a killer on the loose! There has been one death, already!` | `Grassuje tu morderca! Już doszło do jednej śmierci!` | Literówka: **Grassuje** zamiast **Grasuje**. | `Grasuje tu morderca! Już doszło do jednej śmierci!` | **Nie** (literówka, brzmienie identyczne) |
| `$HM2A2SE2` | 4533 | `Thy trickery shall not last.` | `Twe fortelowe sztuczki nie potrwają długo.` | Przymiotnik „fortelowe” nie istnieje w polszczyźnie (jest rzeczownik *fortel*). | `Twe podstępne sztuczki nie potrwają długo.` lub `Twe fortele na nic się nie zdadzą.` | **Tak** (`Hammer2`) |
| `$HM2ALMW1` | 4552 | `Take thyself to the alarm. I hold the line!` | `Biegnij do alarmu. Ja utrzymam linię!` | Kalka wojskowego idiomu `hold the line` (*utrzymać pozycję / zatrzymać wroga*). | `Biegnij do alarmu. Ja utrzymam pozycję!` lub `...Ja go zatrzymam!` | **Tak** (`Hammer2`) |
| `$HM2TELC3` | 4663 | `Help me pay this sinner his wages!` | `Pomóżcie mi wypłacić temu grzesznikowi jego zapłatę!` | Tautologia / pleonazm („wypłacić zapłatę”) wynikający ze zbyt dosłownego tłumaczenia biblijnego `wages of sin`. | `Pomóżcie mi wymierzyć temu grzesznikowi należną zapłatę!` | **Tak** (`Hammer2`) |
| `$HM3A0MU4` | 4674 | `(Muttering) I don't feel that this is the way anything should be run around here. I have to have order...\n` | `(Mamrocze) Nie wydaje mi się, by cokolwiek tutaj miało tak działać. Muszę mieć porządek...\n` | Błąd techniczny: dosłowna sekwencja `\n` na końcu tekstu napisu (przeniesiona z oryginału EN). | Usunąć `\n` przed zamykającym cudzysłowem. | **Nie** |
| `$HM3ATN_6` | 4724 | `Thou art the nail!` | `Jesteś gwoździem!` | Bez szerszego kontekstu (młota i kowadła) brzmi nieco komicznie. | `Jesteś jeno gwoździem!` lub `Wbiję cię jak gwóźdź!` | **Tak** (`Hammer3`) |
| `$HM3ROTH3` | 4814 | `Keep silent as possible, there are noises in the night that The Builder did not intend!` | `Zachowajcie możliwą ciszę, w nocy słychać dźwięki, których Budowniczy nie zamierzył!` | Kalka `keep silent as possible` („możliwa cisza”) oraz `did not intend` („nie zamierzył” zamiast *nie przewidział / nie stworzył*). | `Zachowajcie jak największą ciszę, w nocy słychać dźwięki, których Budowniczy nie zamierzył!` (lub *nie przewidział*). | **Tak** (`Hammer3`) |

---

## 7. Strażnicy / Keepers, Magowie, Murus, Śpiewacy (`$KE1*`, `$MG*`, `$FAC*`, `$MUR*`, `$OP1*`, linie 4845–5200)

| Klucz | Linia | EN | Obecne PL | Problem | Proponowana poprawka | Wpływ na WAV |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| `$KE1M0102` | 4869 | `You aren't playing by the rules, young one.` | `Nie postępujesz według zasad, młody.` | Samotne „młody” na końcu zdania brzmi zbyt potocznie/współcześnie jak na podniosły, lakoniczny rejestr Strażników z `GLOSSARY.md`. | `Nie postępujesz według zasad, młodzieńcze.` lub `...młody człowieku.` | **Tak** (`KEEPER1`) |
| `$MG1CHGW2` / `$MG2CHGW2` / `$MG2TELC2` | 4974, 5074, 5107 | `...false one!` | `...fałszywy!` / `Fałszywy...` | Kalka angielskiego `false one!` użytego jako rzeczownik/wołacz. Po polsku przymiotnik „fałszywy” sam w sobie brzmi obco jako wyzwisko. | Zastąpić rzeczownikiem: `oszukańcze!` / `zdrajco!` / `uzurpatorze!` (np. `...oszukańcze!`, `Oszust nie może poznać naszych dróg!`). | **Tak** (`mage1`, `mage2`) |
| `$FAC001` | 5113 | `Stay away from my face, thief, or you'll be sorry.` | `Trzymaj się z dala od mojej twarzy, złodzieju, bo pożałujesz.` | Dosłowna kalka `Stay away from my face` (po polsku nikt nie grozi „trzymaj się z dala od mojej twarzy”). | `Zejdź mi z oczu, złodzieju, bo pożałujesz.` lub `Nie podchodź mi pod nos, złodzieju...` | **Tak** (`MISC_VOS`) |
| `$MURROS1` | 5150 | `...So, be a good lad and bring me my rosary.` | `...Bądź więc dobrym chłopcem i przynieś mi mój różaniec.` | Kalka idiomu `be a good lad` („bądź dobrym chłopcem” mówi się w Polsce raczej do małego dziecka lub psa). | `...Bądź tak dobry i przynieś mi mój różaniec.` | **Tak** (`murus`) |
| `$OP1A0SI5` | 5171 | `Twelve tricky taffers took their tea at two today. Twelve ticky tacky-- Ugh! Impossible!` | `Dwunastu podstępnych tafferów piło herbatę o drugiej dzisiaj. Dwunastu podstępnych... Ech! Niemożliwe!` | Utrata żartu/gry słów: w oryginale jest to **łamaniec językowy** (aliteracja na `t`) do rozgrzewki dykcyjnej śpiewaka. W PL zdanie jest łatwe do wymówienia, przez co „Ech! Niemożliwe!” traci sens; `taffer` → `łacher` (Cenega). | Zastąpić polskim łamańcem z udziałem łacherów (aliteracja na `ł`), np.: `Łysy łacher łapał łapczywie łososie łopatą. Łysy łacher łapał... Ech! Niemożliwe!` | **Tak** (`Opera1` — jeśli plik istnieje w paczce głosowej) |
