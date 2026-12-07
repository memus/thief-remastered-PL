---
title: "Lista plików WAV do regeneracji po wdrożeniu poprawek tekstowych (#3 → #4)"
source_ticket: "memus/thief-remastered-PL#3"
target_ticket: "memus/thief-remastered-PL#4"
status: ready
---

# Lista plików WAV do regeneracji (`audit-06` / #4)

Poniższa lista zawiera **62 plików WAV** (stan `status == "done"` w `dub_work/manifest.json`), których treść `text_tts` w `dub_work/overrides/*.json` uległa zmianie brzmieniowej w ramach ticketu **#3** oraz audytu pre-release `v1.1`.

> **Uwaga:** Dwa klucze ze statusem `done` (`$HM1RBOD2` — `Grassuje` → `Grasuje`, oraz `$HM3A0MU4` — usunięcie `\n` z tekstu napisów) nie zmieniły brzmienia `text_tts` i **nie wymagają** regeneracji audio.

## Lista kluczy i ścieżek (`62` plików)

| Głos | Klucz | Ścieżka docelowa | Klucz manifestu |
| :--- | :--- | :--- | :--- |
| `ConTrick` | `$CONDONE` | `local/snd/ConTrick/Polish/CONDONE.WAV` | `thief.kpf:ConTrick/CONDONE.WAV` |
| `ConTrick` | `$CONSEE3` | `local/snd/ConTrick/Polish/CONSEE3.WAV` | `thief.kpf:ConTrick/CONSEE3.WAV` |
| `Cutty` | `$CUTC0104` | `local/snd/Cutty/Polish/CUTC0104.WAV` | `thief.kpf:Cutty/CUTC0104.WAV` |
| `EYE` | `$EYE01` | `local/snd/EYE/Polish/EYE01.WAV` | `thief.kpf:EYE/EYE01.WAV` |
| `GUARD1` | `$SG1RMIS7` | `local/snd/GUARD1/Polish/SG1RMIS7.WAV` | `thief.kpf:GUARD1/SG1RMIS7.WAV` |
| `GUARD2` | `$SG2A2SE1` | `local/snd/GUARD2/Polish/SG2A2SE1.WAV` | `thief.kpf:GUARD2/SG2A2SE1.WAV` |
| `GUARD2` | `$SG2A3NA1` | `local/snd/GUARD2/Polish/SG2A3NA1.WAV` | `thief.kpf:GUARD2/SG2A3NA1.WAV` |
| `GUARD2` | `$SG2A3NA4` | `local/snd/GUARD2/Polish/SG2A3NA4.WAV` | `thief.kpf:GUARD2/SG2A3NA4.WAV` |
| `GUARD2` | `$SG2BAK_2` | `local/snd/GUARD2/Polish/SG2BAK_2.WAV` | `thief.kpf:GUARD2/SG2BAK_2.WAV` |
| `GUARD2` | `$SG2C0106` | `local/snd/GUARD2/Polish/SG2C0106.WAV` | `thief.kpf:GUARD2/SG2C0106.WAV` |
| `GUARD2` | `$SG2CHGW3` | `local/snd/GUARD2/Polish/SG2CHGW3.WAV` | `thief.kpf:GUARD2/SG2CHGW3.WAV` |
| `GUARD2` | `$SG2HIT_3` | `local/snd/GUARD2/Polish/SG2HIT_3.WAV` | `thief.kpf:GUARD2/SG2HIT_3.WAV` |
| `GUARD2` | `$SG2LOS_2` | `local/snd/GUARD2/Polish/SG2LOS_2.WAV` | `thief.kpf:GUARD2/SG2LOS_2.WAV` |
| `GUARD2` | `$SG2RINT1` | `local/snd/GUARD2/Polish/SG2RINT1.WAV` | `thief.kpf:GUARD2/SG2RINT1.WAV` |
| `GUARD2` | `$SG2TELR2` | `local/snd/GUARD2/Polish/SG2TELR2.WAV` | `thief.kpf:GUARD2/SG2TELR2.WAV` |
| `GUARD3` | `$SG306200` | `local/snd/GUARD3/Polish/SG306200.WAV` | `thief.kpf:GUARD3/SG306200.WAV` |
| `GUARD3` | `$SG306403` | `local/snd/GUARD3/Polish/SG306403.WAV` | `thief.kpf:GUARD3/SG306403.WAV` |
| `GUARD3` | `$SG3ATN_1` | `local/snd/GUARD3/Polish/SG3ATN_1.WAV` | `thief.kpf:GUARD3/SG3ATN_1.WAV` |
| `GUARD3` | `$SG3CHGW3` | `local/snd/GUARD3/Polish/SG3CHGW3.WAV` | `thief.kpf:GUARD3/SG3CHGW3.WAV` |
| `GUARD3` | `$SG3DET_2` | `local/snd/GUARD3/Polish/SG3DET_2.WAV` | `thief.kpf:GUARD3/SG3DET_2.WAV` |
| `GUARD3` | `$SG3HND_3` | `local/snd/GUARD3/Polish/SG3HND_3.WAV` | `thief.kpf:GUARD3/SG3HND_3.WAV` |
| `GUARD3` | `$SG3LAR_1` | `local/snd/GUARD3/Polish/SG3LAR_1.WAV` | `thief.kpf:GUARD3/SG3LAR_1.WAV` |
| `GUARD3` | `$SG3MIS_2` | `local/snd/GUARD3/Polish/SG3MIS_2.WAV` | `thief.kpf:GUARD3/SG3MIS_2.WAV` |
| `GUARD3` | `$SG3SEC_3` | `local/snd/GUARD3/Polish/SG3SEC_3.WAV` | `thief.kpf:GUARD3/SG3SEC_3.WAV` |
| `Garrett` | `$GARM0101` | `local/snd/Garrett/Polish/GARM0101.WAV` | `thief.kpf:Garrett/GARM0101.WAV` |
| `Garrett` | `$GARM0406` | `local/snd/Garrett/Polish/GARM0406.WAV` | `thief.kpf:Garrett/GARM0406.WAV` |
| `Garrett` | `$GARM0407` | `local/snd/Garrett/Polish/GARM0407.WAV` | `thief.kpf:Garrett/GARM0407.WAV` |
| `Garrett` | `$GARM0701` | `local/snd/Garrett/Polish/GARM0701.WAV` | `thief.kpf:Garrett/GARM0701.WAV` |
| `Garrett` | `$GARM1302` | `local/snd/Garrett/Polish/GARM1302.WAV` | `thief.kpf:Garrett/GARM1302.WAV` |
| `Hammer1` | `$HM1A0CH3` | `local/snd/Hammer1/Polish/HM1A0CH3.WAV` | `thief.kpf:Hammer1/HM1A0CH3.WAV` |
| `Hammer1` | `$HM1ATN_8` | `local/snd/Hammer1/Polish/HM1ATN_8.WAV` | `thief.kpf:Hammer1/HM1ATN_8.WAV` |
| `Hammer1` | `$HM1C0314` | `local/snd/Hammer1/Polish/HM1C0314.WAV` | `thief.kpf:Hammer1/HM1C0314.WAV` |
| `Hammer1` | `$HM1C0352` | `local/snd/Hammer1/Polish/HM1C0352.WAV` | `thief.kpf:Hammer1/HM1C0352.WAV` |
| `Hammer1` | `$HM1M1306` | `local/snd/Hammer1/Polish/HM1M1306.WAV` | `thief.kpf:Hammer1/HM1M1306.WAV` |
| `Hammer3` | `$HM3A0CH3` | `local/snd/Hammer3/Polish/HM3A0CH3.WAV` | `thief.kpf:Hammer3/HM3A0CH3.WAV` |
| `Hammer3` | `$HM3ATN_6` | `local/snd/Hammer3/Polish/HM3ATN_6.WAV` | `thief.kpf:Hammer3/HM3ATN_6.WAV` |
| `Hammer3` | `$HM3ROTH3` | `local/snd/Hammer3/Polish/HM3ROTH3.WAV` | `thief.kpf:Hammer3/HM3ROTH3.WAV` |
| `Hermit` | `$HMT12104` | `local/snd/Hermit/Polish/HMT12104.WAV` | `thief.kpf:Hermit/HMT12104.WAV` |
| `KEEPER1` | `$KE1M0102` | `local/snd/KEEPER1/Polish/KE1M0102.WAV` | `thief.kpf:KEEPER1/KE1M0102.WAV` |
| `Ramirez` | `$RMZA0MU1` | `local/snd/Ramirez/Polish/RMZA0MU1.WAV` | `thief.kpf:Ramirez/RMZA0MU1.WAV` |
| `THIEF1` | `$TH106702` | `local/snd/THIEF1/Polish/TH106702.WAV` | `thief.kpf:THIEF1/TH106702.WAV` |
| `THIEF1` | `$TH106907` | `local/snd/THIEF1/Polish/TH106907.WAV` | `thief.kpf:THIEF1/TH106907.WAV` |
| `THIEF1` | `$TH107103` | `local/snd/THIEF1/Polish/TH107103.WAV` | `thief.kpf:THIEF1/TH107103.WAV` |
| `THIEF1` | `$TH1A3NA3` | `local/snd/THIEF1/Polish/TH1A3NA3.WAV` | `thief.kpf:THIEF1/TH1A3NA3.WAV` |
| `THIEF1` | `$TH1A3SE4` | `local/snd/THIEF1/Polish/TH1A3SE4.WAV` | `thief.kpf:THIEF1/TH1A3SE4.WAV` |
| `THIEF1` | `$TH1ATN_1` | `local/snd/THIEF1/Polish/TH1ATN_1.WAV` | `thief.kpf:THIEF1/TH1ATN_1.WAV` |
| `THIEF1` | `$TH1CHGA1` | `local/snd/THIEF1/Polish/TH1CHGA1.WAV` | `thief.kpf:THIEF1/TH1CHGA1.WAV` |
| `THIEF1` | `$TH1SMA_3` | `local/snd/THIEF1/Polish/TH1SMA_3.WAV` | `thief.kpf:THIEF1/TH1SMA_3.WAV` |
| `THIEF1` | `$TH1TELR5` | `local/snd/THIEF1/Polish/TH1TELR5.WAV` | `thief.kpf:THIEF1/TH1TELR5.WAV` |
| `sv1` | `$SV1C0705` | `local/snd/sv1/Polish/SV1C0705.WAV` | `thief.kpf:sv1/SV1C0705.WAV` |
| `sv1` | `$SV1MIS_2` | `local/snd/sv1/Polish/SV1MIS_2.WAV` | `thief.kpf:sv1/SV1MIS_2.WAV` |
| `sv1` | `$SV1SMA_2` | `local/snd/sv1/Polish/SV1SMA_2.WAV` | `thief.kpf:sv1/SV1SMA_2.WAV` |
| `sv2` | `$SV2A2__2` | `local/snd/sv2/Polish/SV2A2__2.WAV` | `thief.kpf:sv2/SV2A2__2.WAV` |
| `sv2` | `$SV2C1005` | `local/snd/sv2/Polish/SV2C1005.WAV` | `thief.kpf:sv2/SV2C1005.WAV` |
| `sv2` | `$SV2ROTH1` | `local/snd/sv2/Polish/SV2ROTH1.WAV` | `thief.kpf:sv2/SV2ROTH1.WAV` |
| `thief2` | `$TH206103` | `local/snd/thief2/Polish/TH206103.WAV` | `thief.kpf:thief2/TH206103.WAV` |
| `thief2` | `$TH206807` | `local/snd/thief2/Polish/TH206807.WAV` | `thief.kpf:thief2/TH206807.WAV` |
| `thief2` | `$TH207105` | `local/snd/thief2/Polish/TH207105.WAV` | `thief.kpf:thief2/TH207105.WAV` |
| `thief2` | `$TH2A1V_2` | `local/snd/thief2/Polish/TH2A1V_2.WAV` | `thief.kpf:thief2/TH2A1V_2.WAV` |
| `thief2` | `$TH2BLK_3` | `local/snd/thief2/Polish/TH2BLK_3.WAV` | `thief.kpf:thief2/TH2BLK_3.WAV` |
| `thief2` | `$TH2RBOD2` | `local/snd/thief2/Polish/TH2RBOD2.WAV` | `thief.kpf:thief2/TH2RBOD2.WAV` |
| `thief2` | `$TH2SMA_2` | `local/snd/thief2/Polish/TH2SMA_2.WAV` | `thief.kpf:thief2/TH2SMA_2.WAV` |
