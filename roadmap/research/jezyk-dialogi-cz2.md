# Audyt językowy cz. 4: Dialogi i napisy (`[subtitles]`, cz. 2)

- **Zakres:** `local/localization/loc_polish.txt` (linie 5201–7342) w porównaniu z `reference/loc_english.txt` oraz `GLOSSARY.md`.
- **Weryfikacja dubbingu WAV:** sprawdzono obecność odpowiadających plików w `local/snd/` oraz `dub_work/manifest.json`.
- **Uwaga:** Plik `loc_polish.txt` nie był modyfikowany.

## Podsumowanie

Przeanalizowano 2142 linie drugiej połowy sekcji `[subtitles]` (od końcówki kwestii z Opery, przez Więźniów, Ramireza, Służbę, Złodziei, linie z `Dialogue V1`, aż po nowe misje M21–M24: dokerów, ludzi Gildii, Księżną Thyellas, Gilberta oraz kultystów Głębin).

Zidentyfikowano **31 pozycji** (35 kluczy), z czego:
- **17** dotyczy kwestii posiadających już wygenerowany dubbing WAV w `local/snd/` (zmiana tekstu wymaga ponownej syntezy / regeneracji WAV i weryfikacji limitu czasu `duration_pl <= duration_en`),
- **14** nie ma obecnie wpływu na istniejący dubbing WAV (13 dotyczy nowych misji M21–M24 bez dubbingu w `local/snd/`, a 1 — `$TH1BLK_3` — nie ma odpowiednika WAV w `local/snd/THIEF1/Polish/`).

Najpoważniejsze problemy to:
1. **Niezgodność z `GLOSSARY.md` i realiami świata:** anachronizmy (`policja Barona` w `$DC2M21C03G`, `na muszce` w `$TH1A3NA3`, `palec na spuście` w `$TH2RBOD2`).
2. **Utrata gry słów / odniesienia fabularnego:** zamiana `Tru... Art...` (od nazwiska szeryfa *Truarta*) na `Praw... Art...` w `$SG3M21C02C`.
3. **Rażące kalki idiomów i składni:** m.in. `Mnie tam nikt nie złapie` (`Won't catch me down that way` — `$SV2C1005`), `Sprawię, że zakrwawisz!` (`$TH1ATN_1`), `Musisz być szybszy niż to` (`$TH2BLK_3`), `Nie mógłbym się z tobą bardziej nie zgodzić` (`$OP212601`), `w jego kilwaterze` (`$GILLOS_2`).

---

## Lista znalezisk

### 1. Kwestie wpływające na istniejący dubbing WAV

#### 1. `$OP212601` (linia 5215)
- **Tekst EN:** `"I couldn't disagree with you more! This opera is more of a travesty than a testament. The only thing overcome were my poor ears by that horrendous music Cribs has written!"`
- **Obecny tekst PL:** `"Nie mógłbym się z tobą bardziej nie zgodzić! Ta opera to raczej parodia niż świadectwo. Pokonane zostały jedynie moje biedne uszy przez tę koszmarną muzykę, którą napisał Cribs!"`
- **Problem:** Podwójna kalka z angielskiego: `"Nie mógłbym się z tobą bardziej nie zgodzić!"` (`couldn't disagree with you more`) brzmi nienaturalnie i ciężko, a strona bierna `"Pokonane zostały jedynie moje biedne uszy przez..."` ma nienaturalny szyk angielski.
- **Proponowana poprawka:** `"Zupełnie się z tobą nie zgadzam! Ta opera to raczej parodia niż świadectwo. Jedyne, co tu pokonano, to moje biedne uszy — przez tę koszmarną muzykę, którą napisał Cribs!"`
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/Opera2/Polish/op212601.wav`).

#### 2. `$OP212603` (linia 5216)
- **Tekst EN:** `"That's not it at all! Since Valerius took over, we've had to endure this Mr. Cribs and his twisted little operettas with vines and likas as villains and other complete nonsense! How can you stand it?"`
- **Obecny tekst PL:** `"Wcale nie o to chodzi! Odkąd Valerius przejęła operę, musimy znosić tego pana Cribsa i jego pokręcone operetki z pnączami i likami jako czarnymi charakterami oraz innymi kompletnymi bzdurami! Jak możesz to znosić?"`
- **Problem:** Niezgrabna składnia narzędnikowa (`"z pnączami i likami jako czarnymi charakterami oraz innymi kompletnymi bzdurami"`).
- **Proponowana poprawka:** `"Wcale nie o to chodzi! Odkąd Valerius przejęła operę, musimy znosić tego pana Cribsa i jego pokręcone operetki z pnączami i likami w roli czarnych charakterów oraz inne kompletne bzdury! Jak możesz to znosić?"`
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/Opera2/Polish/op212603.wav`).

#### 3. `$OP2A0SI5` (linia 5218)
- **Tekst EN:** `"Seven salty sailors sweetly sang some sad sea songs. Seven sadly swiller-- Oh, goodness me!"`
- **Obecny tekst PL:** `"Siedmiu słonych żeglarzy słodko śpiewało smutne pieśni o morzu. Siedmiu smutno... Och, mój Boże!"`
- **Problem:** Rozgrzewka dykcyjna śpiewaczki oparta na aliteracji na `s` (`Seven salty sailors sweetly sang some sad sea songs`). W polskiej wersji druga część (`pieśni o morzu`) gubi aliterację, a urwane `"Siedmiu smutno..."` brzmi mało jak przejęzyczenie w łamańcu językowym.
- **Proponowana poprawka:** `"Siedmiu słonych żeglarzy słodko snuło smutne śpiewy. Siedmiu smutno snuł... Och, mój Boże!"` (lub `"Siedmiu słonych żeglarzy słodko śpiewało smutne szanty. Siedmiu smutno szlo... Och, mój Boże!"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/Opera2/Polish/op2a0si5.wav`).

#### 4. `$RMZA0MU1` (linia 5266)
- **Tekst EN:** `"Maybe I should send some muscle after the Stone Group. Think the taxes will get covered from the fund. Need to get Joff's leg broken; can't defy me like that."`
- **Obecny tekst PL:** `"Może powinienem posłać paru osiłków do Grupy Stone. Chyba podatki pokryje się z funduszu. Trzeba połamać Joffowi nogę; nie będzie mi się tak stawiał."`
- **Problem:** `"do Grupy Stone"` brzmi jak współczesna nazwa korporacji, a `"posłać ... do"` zamiast `"nasłać ... na"` osłabia sens groźby.
- **Proponowana poprawka:** `"Może powinienem nasłać paru osiłków na ludzi Stone’a. Chyba podatki pokryje się z funduszu. Trzeba połamać Joffowi nogę; nie będzie mi się tak stawiał."`
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/Ramirez/Polish/RMZA0MU1.WAV`, wpis w `dub_work/manifest.json`).

#### 5. `$SV1C0705` (linia 5342)
- **Tekst EN:** `"No, I ran! I don't want them turning eyes on me. They took forever to circle round."`
- **Obecny tekst PL:** `"Nie, uciekłem! Nie chcę, żeby zwrócili oczy na mnie. Zanim go otoczyli, trwało to całą wieczność."`
- **Problem:** `"zwrócili oczy na mnie"` to kalka `"turning eyes on me"`; drugie zdanie też ma ciężką składnię (`"Zanim go otoczyli, trwało to..."`).
- **Proponowana poprawka:** `"Nie, uciekłem! Nie chcę, żeby zwrócili na mnie uwagę. Strasznie długo im zeszło, zanim go otoczyli."`
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/sv1/Polish/SV1C0705.WAV`, wpis w `dub_work/manifest.json`).

#### 6. `$SV2C1005` (linia 5443)
- **Tekst EN:** `"Won't catch me down that way."`
- **Obecny tekst PL:** `"Mnie tam nikt nie złapie."`
- **Problem:** Błąd znaczeniowy / kalka idiomu `"Won't catch me [doing/going there]"`. Rozmówczyni nie mówi o uciekaniu przed złapaniem, tylko o tym, że w życiu sama nie zapuści się w okolice Barykad.
- **Proponowana poprawka:** `"Moja noga tam nie postanie."` (lub `"Mnie tam nikt nie zobaczy."`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/sv2/Polish/SV2C1005.WAV`, wpis w `dub_work/manifest.json`).

#### 7. `$SV2ROTH1` (linia 5468)
- **Tekst EN:** `"Someone's searching for something, and we'll get the taff for it!"`
- **Obecny tekst PL:** `"Ktoś czegoś szuka, a my oberwiemy za to taffem!"`
- **Problem:** `"oberwiemy za to taffem"` brzmi, jakby *taff* był narzędziem, którym się bije (w EN `get the taff` = `get the shit/crap` = dostać ochrzan / oberwać po uszach).
- **Proponowana poprawka:** `"Ktoś czegoś szuka, a to nam się za to dostanie po taffie!"` (lub `"a to my oberwiemy za to najbardziej!"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/sv2/Polish/SV2ROTH1.WAV`, wpis w `dub_work/manifest.json`).

#### 8. `$TH106907` (linia 5502)
- **Tekst EN:** `"He's got the Lady's cat too! Cat claws a hole in the sack, everything falls out, except the cat...! And that's halfway up his arm, with claws every which way!"`
- **Obecny tekst PL:** `"Zapakował też kota tej damy! Kot rozdarł pazurem dziurę w worku, wszystko wypadło, oprócz kota...! A ten wlazł mu do połowy ręki, drapiąc na wszystkie strony!"`
- **Problem:** `"wlazł mu do połowy ręki"` to kalka `"halfway up his arm"` (po polsku kot wdrapał mu się po ręce do łokcia / na przedramię).
- **Proponowana poprawka:** `"Zapakował też kota tej damy! Kot rozdarł pazurem dziurę w worku, wszystko wypadło, oprócz kota...! A ten wdrapał mu się po ręce aż do łokcia, drapiąc na wszystkie strony!"`
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/THIEF1/Polish/TH106907.WAV`, wpis w `dub_work/manifest.json`).

#### 9. `$TH1A3NA3` (linia 5540)
- **Tekst EN:** `"I've got you covered, taffer!"`
- **Obecny tekst PL:** `"Mam cię na muszce, tafferze!"`
- **Problem:** Anachronizm — w świecie *Thief: The Dark Project* nie ma broni palnej z muszką (złodzieje używają mieczy, łuków i kusz).
- **Proponowana poprawka:** `"Mam cię na celowniku, łacherze!"` (lub `"Nigdzie nie uciekniesz, łacherze!"`, z użyciem `łacher` jak w wydaniu Cenegi).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/THIEF1/Polish/TH1A3NA3.WAV`, wpis w `dub_work/manifest.json`).

#### 10. `$TH1ATN_1` (linia 5564)
- **Tekst EN:** `"I'm gonna make you bleed!"`
- **Obecny tekst PL:** `"Sprawię, że zakrwawisz!"`
- **Problem:** Rażąca kalka `"make you bleed"`. Po polsku w walce mówi się np. `"Upuszczę ci krwi!"`.
- **Proponowana poprawka:** `"Upuszczę ci krwi!"` (lub `"Zaraz się wykrwawisz!"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/THIEF1/Polish/TH1ATN_1.WAV`, wpis w `dub_work/manifest.json`).

#### 11. `$TH1SMA_3` (linia 5621) i `$TH2SMA_2` (linia 5756)
- **Tekst EN:** `"This ain't right."` (`$TH1SMA_3`) / `"Hmm... This is wrong."` (`$TH2SMA_2`)
- **Obecny tekst PL:** `"To nie jest w porządku."` / `"Hmm... To jest nie tak."`
- **Problem:** Kalki `"This ain't right"` / `"This is wrong"` wypowiadane na widok śladów włamania. `"To nie jest w porządku"` brzmi jak ocena moralna, a `"To jest nie tak"` jest niegramatyczne/urwane.
- **Proponowana poprawka:** `"Coś tu nie gra."` (`$TH1SMA_3`) / `"Hmm... Coś tu jest nie tak."` (`$TH2SMA_2`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/THIEF1/Polish/TH1SMA_3.WAV`, `local/snd/thief2/Polish/TH2SMA_2.WAV`).

#### 12. `$TH1TELR5` (linia 5631)
- **Tekst EN:** `"Garrett is inside the compound!"`
- **Obecny tekst PL:** `"Garrett jest na terenie!"`
- **Problem:** Urwana, nienaturalna fraza (`"na terenie"` bez dopełnienia brzmi jak policyjny skrót).
- **Proponowana poprawka:** `"Garrett wdarł się do środka!"` (lub `"Garrett jest na naszym terenie!"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/THIEF1/Polish/TH1TELR5.WAV`, wpis w `dub_work/manifest.json`).

#### 13. `$TH206103` (linia 5633)
- **Tekst EN:** `"(Sigh) I should never have gone union."`
- **Obecny tekst PL:** `"(Wzdycha) Nigdy nie powinienem był wstępować do związku."`
- **Problem:** W oryginale `"gone union"` jest żartobliwym określeniem wstąpienia do Gildii/syndykatu złodziei. Samo `"do związku"` po polsku brzmi dwuznacznie (związek małżeński / związek zawodowy bez kontekstu).
- **Proponowana poprawka:** `"(Wzdycha) Nigdy nie powinienem był wstępować do Gildii."` (lub `"do syndykatu"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/thief2/Polish/TH206103.WAV`, wpis w `dub_work/manifest.json`).

#### 14. `$TH2A1V_2` (linia 5667)
- **Tekst EN:** `"Did I just see what I think I saw...?"`
- **Obecny tekst PL:** `"Czy ja właśnie zobaczyłem to, co myślę, że zobaczyłem...?"`
- **Problem:** Ciężka kalka składniowa z angielskiego.
- **Proponowana poprawka:** `"Czy ja dobrze widziałem...?"` (lub `"Widziałem to, co mi się wydaje...?"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/thief2/Polish/TH2A1V_2.WAV`, wpis w `dub_work/manifest.json`).

#### 15. `$TH2BLK_3` (linia 5712)
- **Tekst EN:** `"You gotta be quicker than that, Garrett!"`
- **Obecny tekst PL:** `"Musisz być szybszy niż to, Garrett!"`
- **Problem:** Rażąca kalka `"quicker than that"` -> `"szybszy niż to"`.
- **Proponowana poprawka:** `"Musisz być szybszy, Garrett!"` (lub `"Na mnie to za wolno, Garrett!"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/thief2/Polish/TH2BLK_3.WAV`, wpis w `dub_work/manifest.json`).

#### 16. `$TH2RBOD2` (linia 5741)
- **Tekst EN:** `"Someone's getting trigger happy around here. Watch it!"`
- **Obecny tekst PL:** `"Ktoś tu za bardzo świerzbi palec na spuście. Uważajcie!"`
- **Problem:** Błąd gramatyczny (`"Ktoś"` zamiast `"Kogoś świerzbi"`) oraz anachronizm (`"na spuście"` w świecie bez broni palnej).
- **Proponowana poprawka:** `"Kogoś tu za bardzo świerzbi ręka. Uważajcie!"` (lub `"Ktoś tu zbyt łatwo sięga po broń. Uważajcie!"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/thief2/Polish/TH2RBOD2.WAV`, wpis w `dub_work/manifest.json`).

#### 17. `$SS1HITW1` (linia 6347)
- **Tekst EN:** `"We've got him on the ropes!"`
- **Obecny tekst PL:** `"Mamy go na deskach!"`
- **Problem:** Współczesna metafora bokserska (`na deskach` ringu), słabo pasująca do realiów świata *Thief*.
- **Proponowana poprawka:** `"Już po nim!"` (lub `"Mamy go w garści!"`).
- **Wpływ na dubbing WAV:** **TAK** (`local/snd/Shrimp/Polish/ss1hitw1.wav`, wpis w `dub_work/manifest.json`).

---

### 2. Kwestie bez wpływu na istniejący dubbing WAV (brak pliku WAV lub nowe misje M21–M24)

#### 18. `$TH1BLK_3` (linia 5577)
- **Tekst EN:** `"Doesn't live up to his rep, does he?"`
- **Obecny tekst PL:** `"Nie dorasta do swojej reputacji, prawda?"`
- **Problem:** Kalka `"live up to his reputation"`. Po polsku nie „dorasta się” do reputacji.
- **Proponowana poprawka:** `"Nie zasługuje na swoją sławę, prawda?"` (lub `"Przesadzają z tą jego reputacją, co?"`).
- **Wpływ na dubbing WAV:** **NIE** (brak `TH1BLK_3.WAV` w `local/snd/THIEF1/Polish/` i w `manifest.json`).

#### 19. `$GARM2408` (linia 6523)
- **Tekst EN:** `"Warriors made of water... bet they still hit like a brick."`
- **Obecny tekst PL:** `"Wojownicy z wody... założę się, że i tak walą jak cegłą."`
- **Problem:** Kalka idiomu `"hit like a brick"` (`walą jak cegłą` brzmi niezgrabnie).
- **Proponowana poprawka:** `"Wojownicy z wody... założę się, że i tak walą jak młotem."` (lub `"że i tak mają ciężką rękę"`).
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M24, brak dubbingu WAV).

#### 20. `$SG3M21C02C` (linia 6534)
- **Tekst EN:** `"Weeeelll, I couldn't sleep and... hey! Is that a job offer or something? Hmmm... Tru... Art... Oh! You want to be an 'artiste'? Last job I had, I snatched some unique documents with lots of aesthe... aesthete... aesthetethings and-"`
- **Obecny tekst PL:** `"Nooo, nie mogłem spać i... hej! To jakaś oferta pracy czy co? Hmmm... Praw... Art... O! Chcesz zostać „artystą”? Na ostatniej robocie zwinąłem kilka wyjątkowych dokumentów z mnóstwem estety... estetycz... estetycznych rzeczy i..."`
- **Problem:** Strażnik duka nazwisko szeryfa **Truarta** (`Tru... Art...`) i błędnie bierze końcówkę za słowo „sztuka / artysta”. Przetłumaczenie `Tru...` na `Praw...` (od *true* = prawda) niszczy odniesienie do Truarta i czyni sylabę `Praw...` niezrozumiałą.
- **Proponowana poprawka:** `"Nooo, nie mogłem spać i... hej! To jakaś oferta pracy czy co? Hmmm... Tru... Art... O! Chcesz zostać „artystą”?..."`
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M21, brak dubbingu WAV).

#### 21. `$DUCDET_2` (linia 6585) i `$GLDA0__6` (linia 6623)
- **Tekst EN:** `"The men will march two dozen deep!"` (`$DUCDET_2`) / `"even with the men stacked a dozen deep."` (`$GLDA0__6`)
- **Obecny tekst PL:** `"Ludzie ruszą dwudziestu czterech w głąb!"` / `"nawet z ludźmi ustawionymi tuzin w głąb."`
- **Problem:** Kalka angielskiej konstrukcji `"X deep"` oznaczającej liczbę szeregów.
- **Proponowana poprawka:** `"Ludzie ruszą w dwudziestu czterech szeregach!"` / `"nawet gdy ludzie stoją w tuzinie szeregów."`
- **Wpływ na dubbing WAV:** **NIE** (nowe misje M22–M23, brak dubbingu WAV).

#### 22. `$DUCOUT_1` (linia 6591)
- **Tekst EN:** `"Ha! The way you scuttle, frantic, like an insect. I savour it."`
- **Obecny tekst PL:** `"Ha! Ten sposób, w jaki pierzchasz w popłochu jak robak. Rozkoszuję się tym."`
- **Problem:** Kalka składniowa `"The way you..."` jako oderwany równoważnik zdania.
- **Proponowana poprawka:** `"Ha! Uwielbiam patrzeć, jak pierzchasz w popłochu niczym robak."`
- **Wpływ na dubbing WAV:** **NIE** (nowe misje M22–M23, brak dubbingu WAV).

#### 23. `$GLDA3NA1` (linia 6645)
- **Tekst EN:** `"Stand up straight, or the boys will cut you in half from there!"`
- **Obecny tekst PL:** `"Stój prosto, albo chłopaki przetną cię na pół z tamtego miejsca!"`
- **Problem:** Kalka `"from there"` -> `"z tamtego miejsca"`.
- **Proponowana poprawka:** `"Stój prosto, albo chłopaki przetną cię stamtąd na pół!"`
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M22, brak dubbingu WAV).

#### 24. `$GLDATM_3` (linia 6656)
- **Tekst EN:** `"We can still make a deal about this, be open, be reasonable..."`
- **Obecny tekst PL:** `"Wciąż możemy ubić w tej sprawie interes, bądź otwarty, bądź rozsądny..."`
- **Problem:** Kalka `"be open"` (`bądź otwarty` po polsku bez dopełnienia znaczy raczej „bądź szczery”, a nie „bądź otwarty na ugodę”).
- **Proponowana poprawka:** `"Wciąż możemy się w tej sprawie dogadać, nie upieraj się, bądź rozsądny..."`
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M22, brak dubbingu WAV).

#### 25. `$SG1M21C02F` (linia 6692)
- **Tekst EN:** `"I told you this is not about art, you pea-brained son of a burrick! I'm off to bed."`
- **Obecny tekst PL:** `"Mówiłem ci, że tu nie chodzi o sztukę, ty grochomózgi synu burrika! Idę spać."`
- **Problem:** Dosłowna kalka `"pea-brained"` (`grochomózgi`).
- **Proponowana poprawka:** `"Mówiłem ci, że tu nie chodzi o sztukę, ty pustogłowy synu burrika! Idę spać."` (lub `"ptasiomózgi"`).
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M21, brak dubbingu WAV).

#### 26. `$GILHND_2` (linia 6747)
- **Tekst EN:** `"A firmer showing than that, I've seen from the WIND!"`
- **Obecny tekst PL:** `"Mocniejsze uderzenia widywałem od WIATRU!"`
- **Problem:** Kalka `"from the WIND"` dająca nienaturalne `"uderzenia od wiatru"`.
- **Proponowana poprawka:** `"Silniejsze ciosy zadaje nawet WIATR!"`
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M23, brak dubbingu WAV).

#### 27. `$GILLOS_2` (linia 6753)
- **Tekst EN:** `"The dogs shall sniff out the trail of fear left in his wake..."`
- **Obecny tekst PL:** `"Psy wywęszą ślad strachu pozostawiony w jego kilwaterze..."`
- **Problem:** Kalka idiomu `"in his wake"` (`w jego kilwaterze` w odniesieniu do biegnącego złodzieja na lądzie brzmi komicznie).
- **Proponowana poprawka:** `"Psy wywęszą ślad strachu, który za sobą zostawił..."`
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M23, brak dubbingu WAV).

#### 28. `$DC1A3B_2` (linia 6990)
- **Tekst EN:** `"Who's that you've got there? Smacked their lights out? Smack YOURS out!"`
- **Obecny tekst PL:** `"Kogo ty tam masz? Zgasiłeś mu światło? TOBIE zgaszę!"`
- **Problem:** Dosłowna kalka idiomu `"smack someone's lights out"` (znokautować), w grze o gaszeniu świateł brzmiąca myląco/dziwnie.
- **Proponowana poprawka:** `"Kogo ty tam masz? Posłałeś go spać? ZARAZ ciebie poślę!"`
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M21, brak dubbingu WAV).

#### 29. `$DC2M21C03G` (linia 7085)
- **Tekst EN:** `"Wha- City Watch?? Did your dear ma cradle ya too close to the wall, ya dim taffer? Ain't they the ones been beating us up all month, them and Baron's Police?"`
- **Obecny tekst PL:** `"Co... Straż Miejska?? Czy twoja droga mamusia kołysała cię za blisko ściany, ty tępy tafferze? Czy to nie oni okładali nas przez cały miesiąc, oni i policja Barona?"`
- **Problem:** **Niezgodność z `GLOSSARY.md`** (termin „policja” jest unikany i zakazany w realiach gry; w `GLOSSARY.md` pod *Straż Miejska* wskazano `_Avoid_: Policja Miejska`) oraz `taffer` → `łacher` (Cenega).
- **Proponowana poprawka:** `"...ty tępy łacherze? Czy to nie oni okładali nas przez cały miesiąc, oni i żołdacy Barona?"` (lub `"ludzie Barona"` / `"straż Barona"`).
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M21, brak dubbingu WAV).

#### 30. `$GL1A2SE3` (linia 7115) i `$GL1RUN_1` (linia 7153)
- **Tekst EN:** `"No, no way, it's NOT going to be me tonight!"` (`$GL1A2SE3`) / `"No, no no no, this isn't happening!!!"` (`$GL1RUN_1`)
- **Obecny tekst PL:** `"Nie, nie ma mowy, dziś w nocy to NIE będę ja!"` / `"Nie, nie, nie, nie, to się nie dzieje!!!"`
- **Problem:** Typowe kalki angielskich klisz filmowych (`it's not going to be me` / `this isn't happening`).
- **Proponowana poprawka:** `"Nie, nie ma mowy, dziś w nocy NIE padnie na mnie!"` (`$GL1A2SE3`) / `"Nie, nie, nie, nie, to niemożliwe!!!"` (`$GL1RUN_1`).
- **Wpływ na dubbing WAV:** **NIE** (nowa misja M22, brak dubbingu WAV).

#### 31. `$MF1A1__1` (linia 7250) i `$FF1A1H_3` (linia 7305)
- **Tekst EN:** `"Yarp! Something's up."` (`$MF1A1__1`) / `"A silence unsilenced?"` (`$FF1A1H_3`)
- **Obecny tekst PL:** `"Jarp! Coś się dzieje."` / `"Cisza odciszo-na?"`
- **Problem:** W `$MF1A1__1` zostawiono angielski/fonetyczny okrzyk `"Jarp!"`, który po polsku nic nie znaczy; w `$FF1A1H_3` w słowie `"odciszo-na"` pozostał błędny dywiz w środku wyrazu.
- **Proponowana poprawka:** `"Hę! Coś się dzieje."` (lub `"Ech! Coś się dzieje."`) / `"Cisza odciszona?"` (lub `"Cisza spłoszona?"`).
- **Wpływ na dubbing WAV:** **NIE** (nowe misje M22–M23, brak dubbingu WAV).
