# Szybki start

Wersja programu: **23.7.0** (31.12.2026). Odbiorniki **RTL-SDR Blog V4** i **Airspy Mini** wypróbowano w
Windows 11, po jednym egzemplarzu. Program rozpoznaje Blog V3 i V4L, ale nie były one sprawdzane na
sprzęcie. macOS i Linux z odbiornikiem nie były sprawdzane.

Więcej o tym, co pokazuje skan: [Jak i co mierzymy](measurement.md).
Nazwy menu i przycisków podano dla polskiego interfejsu (**View → Language** / **Widok → Język**,
działa od razu).

## Uwaga: żadnego napięcia stałego na kablu koncentrycznym

**Nie podłączaj dongla do kabla z napięciem stałym.** Odbiorniki i dystrybutory antenowe często
podają 10–15 V na linie antenowe dla anten aktywnych (np. Shure UA874) i wzmacniaczy: dongle może
ulec uszkodzeniu. Wyłącz napięcie lub wstaw **DC block** między stronę z zasilaniem a dongle;
antena aktywna musi wtedy dostać zasilanie od strony anteny. Bias tee dongla (4,5 V, program go
nie włącza) nie zastępuje tych 10–15 V.

## Czego potrzebujesz

- Dongla RTL-SDR Blog V4 i anteny na potrzebny zakres.
- Komputera z Windows 10/11 (64 bit), najlepiej z krótkim przedłużaczem USB dla dongla.
- Przyda się obciążenie 50 Ω SMA do kalibracji poziomu szumu.

## 1. Instalacja (raz)

**Najprościej: wersja przenośna**, zip na
[stronie wydań](https://github.com/IharBild/rtlsdr-wwb-scanner/releases). Nie wymaga Pythona, tylko kroku 1
(sterownik): rozpakuj i uruchom `wwb_scanner.exe`.
Jeśli się nie uruchamia, zainstaluj bezpłatny pakiet [Microsoft Visual C++ Redistributable (x64)](https://aka.ms/vc14/vc_redist.x64.exe) — raz na każdym komputerze.
**Mac:** plik `.dmg` na tej samej stronie (macOS 14.4 lub
nowszy) albo jedno polecenie w Terminalu, zob. [INSTALL.md](https://github.com/IharBild/rtlsdr-wwb-scanner/blob/v4-fixes/docs/INSTALL.md).
Kroki 2–5 dotyczą instalacji z Pythonem.

1. **Sterownik:** podłącz dongle i zainstaluj WinUSB programem [Zadig](https://zadig.akeo.ie/)
   na **Interface 0**.
2. **Python 3.15, 64 bit** (działają 3.11–3.15):

   ```bat
   py -3.15 -m venv C:\wwb-scanner
   C:\wwb-scanner\Scripts\activate
   ```

3. **Program:**

   ```bat
   python -m pip install --upgrade pip
   python -m pip install -c https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v23.7/constraints.txt https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/tags/v23.7.zip
   ```

4. **Biblioteka dongla:** rozpakuj [to samo archiwum](https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/tags/v23.7.zip)
   i przy aktywnym środowisku uruchom w jego folderze:

   ```bat
   python drivers\rtlsdr-scanner-v10\install_dll.py
   ```

5. **Sprawdzenie i start:** `wwb_scanner-ui --selftest`, potem `C:\wwb-scanner\Scripts\wwb_scanner-ui`.

Aktualizacja, Linux: [INSTALL.md](https://github.com/IharBild/rtlsdr-wwb-scanner/blob/v4-fixes/docs/INSTALL.md).
Biblioteka dla Airspy Mini: [drivers/README.md](https://github.com/IharBild/rtlsdr-wwb-scanner/blob/v4-fixes/drivers/README.md).

## 2. Dwie kalibracje (dla każdego dongla)

**Plik → Ustawienia skanu**, blok **Kalibracje dongla**. Kropka przy kalibracji: zielona — dobra, żółta —
lepiej powtórzyć (powód w podpowiedzi), szara — brak.

**A. Kalibracja poziomu szumu → Kalibruj...** (około 3 minut)

1. Odkręć antenę; najlepiej załóż obciążenie 50 Ω.
2. Jeśli możesz, wyłącz własne nadajniki.
3. OK. Skan 0,5–1766 MHz przy bieżącym wzmocnieniu.

Kalibracja działa tylko dla swojego wzmocnienia i częstotliwości próbkowania. „Własne
wzmocnienie dla każdego pasma” używa tylko skalibrowanych stopni, więc skalibruj też wyższe,
z których ma korzystać. Powtórz po zmianie dongla lub DLL.

**B. Stopnie wzmocnienia → Kalibruj...** (około 2 minut)

1. Antena **podłączona**: stopnie są mierzone na sygnałach z eteru (FM, DAB, TV, GSM).
2. Własne nadajniki trzymaj z dala od anteny.
3. OK.

Kalibracje należą do numeru seryjnego i modelu. Wiele dongli ma numer `00000001`: dwóm
jednakowym nadaj różne (`rtl_eeprom -s`).

## 3. Skan

1. **Antena:** tam, gdzie staną anteny odbiorników.
2. **Zakres:** pola **Początek** / **Koniec** lub lista presetów (przycisk **⋮** obok
   zapisuje zakres jako własny preset albo go usuwa).
   Tylko pasma Twoich systemów: **Zakresy...** → kraj i systemy → **Skanuj te zakresy**: skan rusza
   od razu.
   Powrót: **Zakresy → Skanuj ponownie jeden zakres**.
3. **Wzmocnienie:** domyślnie 33,8 dB (**Ustawienia urządzenia**). **Dobierz wzmocnienie**
   w ustawieniach skanu wybiera stopień dla zakresu.
4. **Start.** **Stop** kończy skan, zmierzona część zostaje. Po ostatnim kaflu program jeszcze
   mierzy ponownie, sprawdza i czyści — poczekaj na koniec.

Pozostałych przełączników **„Czyszczenie skanu”** lepiej nie zmieniać. **Przywróć sprawdzone
wartości** przywraca parametry przebiegów i okna.

## 4. Wykres

- **Poziom to dBFS/Hz, nie dBm.** Porównuj sygnał z poziomem szumu tego samego skanu.
- **Poprawka poziomu dla WWB, dB** (okno eksportu, na początku 0): dodawana do poziomów w `.sdb`, `.sdb2`, `.sdb3` i Shure CSV. Pliki WSM i NumPy oraz ekran się nie zmieniają, „nie skanowano” zostaje. To nadal nie są prawdziwe dBm; próg w WWB ustaw od nowa.
- Znaczniki (część można wyłączyć w menu **Widok**):
  - `odbicie?` — być może kopia silnego sygnału;
  - `produkt dongla` — fałszywy szczyt z samego dongla;
  - `-NN dB czułości` — czułość obniżona przez silny sygnał: słabe mogły zniknąć;
  - `nie do zmierzenia` — przesterowanie nawet przy najmniejszym wzmocnieniu;
  - `na siatce zakłóceń: zostawiony` — silny sygnał na częstotliwości zakłócenia dongla, nieukryty.
- **Nad wykresem** jest werdykt skanu, a po prawej karty **Do sprawdzenia**: przesterowanie, niezmierzone
  fragmenty, kopie silnych sygnałów. Obejrzyj je przed eksportem.
- **Pasek stanu** na dole: wynik i ostrzeżenia (kliknięcie lub **Pełny raport skanu** otwiera cały raport).
- **Widok → Pasek przepisów** — przepisy kraju. To wskazówka, nie dokument prawny (w Polsce
  sprawdź w UKE).
- Ciemne okno: **Widok → Motyw**.
- **Max hold** (na lewo od przycisku Start): zakres jest skanowany 2–10 razy, w każdym punkcie zostaje
  najwyższy poziom — dla nadajników, które nie pracują cały czas. Trwa tyle razy dłużej.
- **Zakresy → Moje częstotliwości...**: Twoje nadajniki, po jednym w wierszu (`518.200 Vocal 1`),
  widoczne na wykresie.
- **Zakresy → Wolne zakresy...**: linia progu (proponowana 10 dB nad podłogą szumu, popraw na oko),
  zakresy poniżej niej i sprawdzenie Twoich częstotliwości. To, czego nie zeskanowano lub gdzie
  czułość spadła o 10 dB lub więcej, nie jest podawane jako wolne. Nadajnika wyłączonego podczas
  skanu nie widać. **Zapisz dla WWB...** zapisuje wolne zakresy: `.ils` — lista włączeń z zakresami; `.fxl` — reszta zeskanowanego zakresu jako wykluczenia, razem z niezmierzonym (poza skanem nic nie jest wykluczane); `.txt` — częstotliwości co 25 kHz. Wolne zakresy są zwężone o 100 kHz z obu stron. Po wybraniu kraju suma i zielone pasy obejmują tylko to, co dopuszczają jego przepisy; zakresy bez przepisu są na liście po nich, na wykresie szare i nie wchodzą do sumy (do zapisywanych plików trafiają jak dotąd). Kliknięcie zakresu na liście ustawia tam kursor.
  Multipleks telewizyjny (cały kanał TV powyżej cichego poziomu) nie jest liczony jako wolny przy żadnym progu i jest wymieniony w raporcie. Jeśli skan nie ma cichej części, a zastosowano kalibrację podłogi szumu, próg pochodzi z kalibracji.
- **Moje częstotliwości → Z pliku WWB lub WSM...**: pobiera częstotliwości z show, obszaru roboczego
  lub raportu koordynacji WWB, projektu WSM albo listy tekstowej. **Sprawdź** szuka intermodulacji
  między Twoimi częstotliwościami (2T3O, 2T5O, 2T7O, 2T9O, 3T3O, odstępy w kHz). Wszystkie są
  traktowane jako włączone naraz, filtry odbiorników nie są uwzględniane. Początkowe odstępy ustawia
  program, to nie jest norma producenta. Nowych częstotliwości program nie dobiera: to robi WWB lub WSM.

- **Klawisze:** F5 — start i stop, Ctrl + i Ctrl − — powiększenie, Ctrl+0 — cały zakres, F1 — ta instrukcja.
  Na Macu Cmd zamiast Ctrl, a F5 z klawiszem fn.

## 5. Skany, sesje, eksport

Skany z listy po prawej można przemianować i usunąć (⋮ lub dwuklik).
**Plik → Zapisz sesję...** zapisuje wszystkie skany widoczne na wykresie, z miejscem i notatkami,
w jednym pliku `.wwbsession` do przeniesienia na inny komputer; **Otwórz sesję...** dodaje je do
historii.

**Plik → Eksport:**

| Typ w oknie | Do czego | Przerwy |
|---|---|---|
| Shure WWB 7 (`.sdb3`) | WWB 7 | „brak danych”, rozdzielczość 0,1 dB |
| Shure WWB CSV (`.csv`) | WWB | −140, WWB 7.9 kreskuje jako nieskanowane |
| Shure WWB native (`.sdb2`) | WWB | „brak danych” |
| Shure WWB XML (`.sdb`) | WWB 7 | „brak danych” |
| Sennheiser WSM CSV (`.csv`) | WSM | zapisane jako „zajęte”, **patrz niżej** |
| Numpy Files (`.npz`) | pełny skan dla tego programu | zachowane |

- **WSM nie ma oznaczenia „nieskanowane”** i może umieścić mikrofon w części, której nie
  skanowano (program o tym ostrzega). Dla WSM skanuj cały potrzebny zakres.
- WWB przyjmuje 30–2000 MHz; reszta nie trafia do pliku.
- Krok Calculate w WWB z nowym CSV (−140) nie był sprawdzony.
- **Plik → Import:** `.csv` (WWB i WSM), `.sdb`, `.sdb2`, `.sdb3`, `.npz`.

## 6. Dane

`%USERPROFILE%\wwb_scanner_data` (wersja przenośna: folder `data` obok exe; Mac:
`wwb_scanner_data` w folderze domowym): historia,
kalibracje (`calibration\`), dziennik `logs\wwb_scanner.log`, ustawienia okna. Aktualizacja ich
nie rusza.

## 7. Gdy coś nie działa

- **Nie znaleziono dongla lub jest zajęty:** podłącz ponownie, zamknij SDR#, SDR++ itp., naciśnij Start.
- **Błąd USB przy silnym nadajniku:** odczekaj kilka sekund i spróbuj ponownie.
- **Komunikat, że WYNIK JEST NIEWAŻNY:** wejście przesterowane wszędzie — podłącz dongle ponownie
  bez huba i sprawdź, co jest podłączone do wejścia antenowego.
- **Pomoc:** [Issues na GitHubie](https://github.com/IharBild/rtlsdr-wwb-scanner/issues), dołącz
  `logs\wwb_scanner.log` i zrzut ekranu.
