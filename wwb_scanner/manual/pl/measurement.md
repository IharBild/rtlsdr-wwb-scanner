# Jak i co mierzymy

Wersja programu: **23.6.0**. Liczby dotyczą ustawień domyślnych (tabela na końcu) i dongla
RTL-SDR Blog V4. Zobacz też [Szybki start](quick-start.md).

## W skrócie

To nie jest kalibrowany analizator widma. Odpowiada na pytanie koordynacji: **co jest zajęte, co
wolne i o ile sygnał wystaje nad szum**. Nie pokazuje dBm.

Dongle ma 8-bitowy przetwornik, odbicia, własne tony i przesterowuje się przy nadajnikach. To,
czego program nie jest pewien, **oznacza**; co ukrywa lub zastępuje, opisano niżej.

## 1. Przebieg skanu

- **Kafle.** Dongle widzi naraz 2,4 MHz (próbkowanie 2400 kHz).
- Używany jest środek ±0,94 MHz, bez ±30 kHz w centrum (składowa stała).
- **Krok kafli** 0,775 MHz, więc każdą częstotliwość widzą średnio 2–3 kafle.
  470–700 MHz to około 300 kafli.
- **Widmo kafla:** 2048 × 20 = 40 960 próbek, około 17 ms eteru; metoda Welcha, okno Hann
  96 punktów, punkty co **25 kHz**.
- **Jeden przebieg to migawka.** Nadajnik włączony później lub milczący w chwili odczytu nie
  trafi do skanu.

## 2. Jednostka poziomu: dBFS/Hz

- Gęstość widmowa względem pełnej skali przetwornika przy wzmocnieniu skanu.
- Zależy od wzmocnienia: większe wzmocnienie, wyższe liczby.
- Wąska nośna pokazuje się około 46 dB poniżej swojej mocy w dBFS: 10·log10(25 000 Hz) ≈ 44 dB
  plus ≈ 1,8 dB pasma szumowego okna Hann.
- **Porównuj tylko z poziomem szumu tego samego skanu.**
- Pliki eksportu zawierają te same liczby; WWB opisuje je jako dBm, ale to nie dBm.
- Importowany skan innego przyrządu zachowuje jego poziomy.

## 3. Przesterowanie

Przełącznik **„Przesterowanie: zmierz ponownie z mniejszym wzmocnieniem”** (wł.).

- Kafel, w którym 0,1 % lub więcej próbek dochodzi do granicy przetwornika, jest czytany ponownie
  z mniejszym wzmocnieniem, aż do 0 dB, i przeliczany o rzeczywistą różnicę wzmocnień.
- Kafle do 4 MHz od silnej nośnej też są czytane ponownie: dongle traci tam czułość bez widocznego
  obcinania.
- Pasmo ze stratą czułości ma znacznik `-NN dB czułości`: słaby sygnał mógł w nim zniknąć.
- `nie do zmierzenia` — przesterowanie nawet przy 0 dB. Dane zostają w pliku.
- Gdy 80 % lub więcej kafli obcina przy najmniejszym wzmocnieniu, wynik jest uznany za nieważny.
- **Airspy Mini** także czyta przesterowany kafel ponownie z mniejszym wzmocnieniem (ten sam przełącznik) i przelicza
  poziom według swojej tabeli stopni; sąsiednich kafli nie czyta ponownie. Kafel, który nadal jest przesterowany,
  trafia na kartę **Do sprawdzenia** i nie liczy się jako wolny.

## 4. Rzeczywiste stopnie wzmocnienia

Nominalne stopnie tunera różnią się od rzeczywistych i zależą od częstotliwości (na jednym V4
przejście 49,6 → 33,8 dB dało około 8 dB przy 200 MHz i około 18 dB przy 900 MHz). Kalibracja
**„Stopnie wzmocnienia”** mierzy je na sygnałach z eteru w 30–1200 MHz. Bez niej używane są
nominalne i części mierzone ponownie mogą różnić się o kilka dB.

## 5. Własne wzmocnienie dla każdego pasma

Przełącznik **„Własne wzmocnienie dla każdego pasma”** (wył.). Krótka próba przed skanem podnosi
wzmocnienie w cichych pasmach, jeśli szum odniesiony do wejścia spada co najmniej o 1 dB. Nigdy
poniżej wzmocnienia skanu. Tylko stopnie z kalibracją poziomu szumu. Użyte wzmocnienia są w pasku stanu.

Poziom szumu podniesionego pasma jest **zszywany** z poziomem szumu wzmocnienia skanu: pasmo jest
przesuwane w górę o różnicę obu poziomów (z kalibracji obu wzmocnień). Poziom szumu pozostaje
równy, a słabe sygnały pokazane przez większe wzmocnienie pozostają widoczne. Poziomy w tym paśmie
są odczytywane o tyle wyżej (zwykle o 6 dB), na wykresie i w eksportowanych plikach: nośna wygląda
tam na silniejszą, nigdy na słabszą. Karta **„Do sprawdzenia”** podaje pasma i przesunięcie;
surowe wartości zachowują rzeczywiste poziomy. Bez kalibracji poziomu szumu dla wzmocnienia skanu
pasmo nie jest przesuwane: jego poziom szumu jest niższy (karta **„Stopień poziomu szumu”**).

## 6. Własne tony i prążki dongla

Przełącznik **„Ukrywaj własne zakłócenia dongla”** (wł.). Zastępowane poziomem z otoczenia, na
wykresie i w plikach:

- wąski (do 75 kHz) ton na wielokrotnościach 14,4 MHz i na 480 MHz, nie więcej niż 20 dB nad
  szumem (lub nieco powyżej poziomu tego tonu w kalibracji);
- słabe prążki co 4,16 MHz od laptopa lub USB (do 7 dB);
- poniżej 31 MHz prążki zapisane bez anteny (do ich poziomu tam + 6 dB).

Kafelek z wyciekiem oscylatora dongla na 0 MHz (skan od 0,5 MHz) przesterowuje się sam. Nie jest mierzony ponownie z mniejszym wzmocnieniem, a raport podaje go osobno, bez rady o antenie. Kalibracja poziomu jest robiona z tym samym ustawieniem „Przesterowanie: zmierz ponownie z mniejszym wzmocnieniem” co skany; po zmianie tego ustawienia zrób ją od nowa.

Silniejszy lub szerszy sygnał zostaje i jest oznaczony. **Słaby prawdziwy nadajnik dokładnie na
takiej częstotliwości też zostanie ukryty** — wyłącz przełącznik, jeśli chcesz widzieć wszystko.
Z oknem flat-top tony są szersze i nie są ukrywane.

**Inne rozmiary okna.** To samo obowiązuje przy każdym Window Size z punktami do 35 kHz (Window Size
od około 69 przy 2,4 MS/s; punkt 25 kHz przy 96, 5 kHz przy 480, 1,25 kHz przy 1920). Wąski ton jest
szukany jako 3 punkty szerokości, a odległości wokół niego liczone są w kHz. Powyższe limity dotyczą
punktu 25 kHz; w węższych punktach ten sam ton stoi wyżej nad szumem (szum liczy się na herc, moc
tonu się nie zmienia), więc limity rosną razem z nim: prążki co 4,16 MHz 7 dB przy 25 kHz, 10 dB
przy 10 kHz, 16 dB przy 2,5 kHz; własne tony 20, 24 i 30 dB. Przy punktach szerszych niż 35 kHz nic
nie jest ukrywane i pasek stanu o tym mówi. Falowanie kafli jest usuwane przy każdym rozmiarze okna.

**Airspy Mini.** Własne linie odbiornika pochodzą z kalibracji z obciążeniem 50 Ω i są zastępowane poziomem wokół:
na wielokrotnościach 6 MHz do wyższego poziomu z dwóch ostatnich kalibracji + 9 dB, pozostałe do poziomu z kalibracji
+ 4 dB. Linie poza siatką 6 MHz w pasmach 791–821 i 925–960 MHz nie są uznawane za własne: pracują tam stacje bazowe.

## 7. Falowanie kafli i równy poziom szumu

- **„Usuń falowanie kafli”** (wł.): powtarzalna nierówność około ±0,2 dB jest mierzona z samego
  skanu i usuwana.
- **„Wyrównaj poziom szumu”** (wł.): z kalibracji bez anteny, dla tego samego wzmocnienia, dongla
  i próbkowania. Od 23.1 także poniżej 31 MHz (potrzebna nowa kalibracja). Bez kalibracji poziom
  nie jest wyrównywany. **Kalibracja dotyczy jednego Window Size** (oraz wzmocnienia, dongla i
  próbkowania): po zmianie Window Size poziom nie jest wyrównywany, dopóki nie skalibrujesz
  ponownie przy nowym; kalibracje innych okien są przechowywane obok.
- Powtórz kalibrację (żółta kropka), gdy ma ponad 30 dni, zawiera obce nadajniki lub jest
  uszkodzona. Kalibracja przy przesterowanym wejściu nie jest zapisywana.

## 8. Odbicia silnych sygnałów

Kopie ±2,4 MHz i ±28,8 MHz od silnej nośnej mają znacznik `odbicie?` i zostają w skanie.
**„Ukrywaj odbicia silnych sygnałów”** (wył.) zastępuje je poziomem szumu — razem z ewentualnym
prawdziwym słabym sygnałem.

**„Oznaczaj piki widziane tylko przez jeden kafelek”** (wył.) wymienia w logu i w wierszu stanu piki,
które pokazuje jeden kafelek, a pozostałe kafelki na tej samej częstotliwości nie: przydźwięk lub
odbicie samego dongla. Skan się nie zmienia. Nadajnik pakietowy włączony tylko podczas jednego
kafelka też zostanie wymieniony.

**„Sprawdź skalę częstotliwości”** (przycisk w ustawieniach skanu) skanuje pasmo FM 87,5–108 MHz (około minuty, antena podłączona, nic nie jest zapisywane) i sprawdza, czy środki silnych stacji leżą na europejskiej siatce kanałów 100 kHz. Wykrywa duży błąd całej skali (na przykład błędne ustawienie kwarcu dongla), nie dryf w ppm, i podaje „nie sprawdzono”, gdy stacji jest mniej niż 6. Nie zmienia ustawień ani skanów. Próg (15 kHz) wybrano na symulatorze, nie zmierzono go na donglu.

## 9. Produkty dwóch silnych nośnych

**„Sprawdzaj szczyty z mniejszym wzmocnieniem”** (wł.). Dwa silne sygnały przy antenie tworzą w
tunerze fałszywe szczyty (2f1 − f2, 2f2 − f1), nawet bez obcinania. Po skanie podejrzane wąskie
szczyty są czytane z wzmocnieniem o 10 dB mniejszym: prawdziwy sygnał trzyma poziom, produkt
spada bardziej. Dostają znacznik `produkt dongla` i **nie są usuwane**. Czas sprawdzania jest
ograniczony (do 15 % czasu skanu, w granicach 10–60 s); niesprawdzony nie znaczy prawdziwy.

## 10. Wybór wzmocnienia

Większe wzmocnienie to większa czułość i wcześniejsze przesterowanie. Domyślnie 33,8 dB.
**„Dobierz wzmocnienie”** korzysta z profilu: z włączonym przesterowaniem bierze najczulszy
stopień, z wyłączonym — najczulszy, przy którym obcina najwyżej 5 % kafli. Wbudowany profil
zmierzono w jednym miejscu (Warszawa).

## 11. Przerwy

Kilka zakresów, zatrzymany skan lub utracone kafle dają przerwy. Nie są wypełniane zmyślonymi
wartościami: w `.sdb`, `.sdb2`, `.sdb3` to „brak danych”, w Shure CSV −140. W WSM CSV zapisywane
są jako „zajęte”, ale WSM nie ma oznaczenia „nieskanowane”, więc nie da się pewnie wykluczyć
częstotliwości w przerwie. W plikach dla WWB i WSM komórka 25 kHz pokazuje najwyższy punkt.

## 12. Czego program nie robi

- Nie pokazuje dBm.
- Nie ma monitoringu w czasie koncertu (wodospad, alarmy).
- Na sprzęcie wypróbowano RTL-SDR Blog V4 i Airspy Mini, po jednym egzemplarzu.
- Przepisy krajów to pomoc w planowaniu, nie dokument prawny.

## Ustawienia domyślne

| Parametr | Wartość |
|---|---|
| Częstotliwość próbkowania | 2400 kHz |
| Wzmocnienie | 33,8 dB |
| Próbek na przebieg × przebiegów na skan | 2048 × 20 |
| Nakładanie przebiegów | 0,65 |
| Okno, rozmiar | hann, 96 |
| Zakłócenia, falowanie, wyrównanie szumu | wł. |
| Przesterowanie, kontrola szczytów | wł. |
| Wzmocnienie pasm | wył. |
| Ukrywanie odbić | wył. |
