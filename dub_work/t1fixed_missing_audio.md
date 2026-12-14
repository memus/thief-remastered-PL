# Analiza audio w `mods/t1fixed.kpf` (Thief Fixed)

Źródło: `/home/Gry/steamapps/common/Thief The Dark Project Remastered/mods/t1fixed.kpf`

- **Łączna liczba wpisów w archiwum**: 146 (misje `.mis`/`.dml`, schematy, obiekty, skrypty, teksty i dźwięki)
- **Liczba plików audio (`snd/`)**: **9**

Wszystkie 9 plików z `mods/t1fixed.kpf` **nie występują** ani w `orig/snd/`, ani w `local/snd/`.

---

## 1. Dialogi / mowa (brakujące w `local/snd/` i `orig/snd/`)

| Ścieżka w `t1fixed.kpf` | Rozmiar | Klucz napisów | Tekst angielski (`reference/loc_english.txt`) | Tekst polski (`local/localization/loc_polish.txt`) |
| --- | ---: | --- | --- | --- |
| `snd/Garrett/GARM15X.wav` | 996 812 B | `$GARM15X` | `So, Donal has the vase, but Reuben has the key. I think I know which of these bickering lords needs a visit first.` | `Czyli Donal ma wazę, a Reuben ma klucz. Chyba wiem, którego z tych skłóconych lordów powinienem odwiedzić najpierw.` |

> **Uwaga techniczna:** W `t1fixed.kpf` plik leży bezpośrednio w `snd/Garrett/GARM15X.wav` (bez podkatalogu `English/`), natomiast polskie kwestie Garretta dla KEX trafiają do `local/snd/Garrett/Polish/GARM15X.WAV`.

---

## 2. Efekty dźwiękowe SFX (bez tekstu / niewymagające dubbingu)

Wszystkie poniższe pliki to odgłosy drabiny (brak w `orig/snd/` i `local/snd/`, brak przypisanego tekstu):

- `snd/SFX/ladderw1.wav` (23 086 B)
- `snd/SFX/ladderw2.wav` (36 208 B)
- `snd/SFX/ladderw3.wav` (29 006 B)
- `snd/SFX/ladderw4.wav` (50 836 B)
- `snd/SFX/ladderw5.wav` (31 408 B)
- `snd/SFX/ladderw6.wav` (22 678 B)
- `snd/SFX/ladderw7.wav` (45 806 B)
- `snd/SFX/ladderw8.wav` (15 182 B)
