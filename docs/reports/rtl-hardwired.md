# V23, этап 1: где в коде зашиты свойства RTL-SDR

Номера строк сняты скриптом с кода ветки `v23-multi-device` (пакет совпадает с тегом
`v22.14`). Код не менялся. Список составлен по названиям и значениям из задания и поиском
по константам; свойство, записанное числом без имени в другом месте, могло не попасть.
Пути — относительно `wwb_scanner/`. Всего строк: 142.


## Окно, NPERSEG, 25 кГц

Этап 3.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/config.py:70 | окно настроек задано для 2,4 МС/с | `WINDOW_REF_RATE_HZ = 2.4e6` |
| scanner/config.py:93 | проверенная настройка: окно 96 | `window_size=96,` |
| scanner/config.py:195 | 25 кГц в проверке настроек | `window = int(round(rate / 25e3))        # 25 kHz bins (main.Scanner.wi…` |
| scanner/main.py:660 | запасные значения в Scanner.window_size | `rs = c.sampling.get('sample_rate') or 2.4e6` |
| scanner/main.py:663 | запасные значения в Scanner.window_size | `return int(round(rs / 25e3))` |
| scanner/sample_processing.py:32 | NPERSEG: запасное окно | `NPERSEG = 128` |
| scanner/sample_processing.py:542 | NPERSEG: запасное окно | `return getattr(self.scanner, 'window_size', NPERSEG)` |
| scanner/gain_cal.py:79 | окно калибровки шагов усиления | `NPERSEG = 256` |
| scanner/gain_plan.py:76 | окно шумовой проверки A+ | `NOISE_NPERSEG = 256` |
| scanner/cleanup.py:41 | сетка очистки 25 кГц | `BIN_MHZ = 0.025` |
| ui/pyside/scanner.py:24 | значения окна программы | `windowSize=config.TESTED['window_size'],` |

## 2048 отсчётов и 40 проходов

Этап 3.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/config.py:95 | проверенные настройки | `samples_per_sweep=2048,` |
| scanner/config.py:96 | проверенные настройки | `sweeps_per_scan=40,` |
| scanner/config.py:44 | пределы размера и времени плитки | `MAX_SAMPLES_PER_TILE = 2 ** 23          # samples per sweep x sweeps` |
| scanner/config.py:45 | пределы размера и времени плитки | `MAX_TILE_READ_S = 20.` |
| scanner/sample_processing.py:640 | чтение кратно 512 (размер пакета USB) | `num_samples = int(-(-num_samples // 512) * 512)   # multiple of 512` |
| scanner/sample_processing.py:772 | чтение кратно 512 (размер пакета USB) | `n = int(-(-(sweeps * per_sweep) // 512) * 512)` |
| scanner/sample_processing.py:809 | чтение кратно 512 (размер пакета USB) | `n = int(-(-(sweeps * per_sweep) // 512) * 512)` |
| ui/pyside/scanner.py:25 | значения программы | `samplesPerSweep=config.TESTED['samples_per_sweep'],` |
| ui/pyside/scanner.py:26 | значения программы | `sweepsPerScan=config.TESTED['sweeps_per_scan'],` |

## Плитка: keep ratio, центр, отброс после перестройки

Этапы 3 и 4.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/sample_processing.py:39 | умолчания 0,39 и 30 кГц | `DEFAULT_TILE_KEEP_RATIO = 0.39` |
| scanner/sample_processing.py:41 | умолчания 0,39 и 30 кГц | `DEFAULT_TILE_CENTER_GAP_HZ = 30000.` |
| scanner/sample_processing.py:44 | единое место чтения этих настроек | `def tile_keep(sampling_config):` |
| scanner/sample_processing.py:35 | отброс 16384 отсчётов | `NUM_SAMPLES_DISCARDED = 16384` |
| scanner/sample_processing.py:644 | использование отброса | `run_with_timeout(rx.read, READ_TIMEOUT, NUM_SAMPLES_DISCARDED)    # ol…` |
| scanner/sample_processing.py:710 | использование отброса | `run_with_timeout(rx.read, READ_TIMEOUT, NUM_SAMPLES_DISCARDED)` |
| scanner/sample_processing.py:773 | использование отброса | `run_with_timeout(rx.read, READ_TIMEOUT, NUM_SAMPLES_DISCARDED)` |
| scanner/sample_processing.py:810 | использование отброса | `run_with_timeout(rx.read, READ_TIMEOUT, NUM_SAMPLES_DISCARDED)` |
| scanner/gain_plan.py:302 | использование отброса в A+ | `run(rx.read, sp.READ_TIMEOUT, sp.NUM_SAMPLES_DISCARDED)` |
| scanner/gain_plan.py:322 | использование отброса в A+ | `run(rx.read, sp.READ_TIMEOUT, sp.NUM_SAMPLES_DISCARDED)` |
| scanner/gain_plan.py:355 | использование отброса в A+ | `run(rx.read, sp.READ_TIMEOUT, sp.NUM_SAMPLES_DISCARDED)` |
| scanner/gain_cal.py:77 | свои отброс, чтение и полоса калибровки | `READ_SAMPLES = 65536` |
| scanner/gain_cal.py:78 | свои отброс, чтение и полоса калибровки | `DISCARD_SAMPLES = 16384` |
| scanner/gain_cal.py:80 | свои отброс, чтение и полоса калибровки | `KEEP_HZ = (50e3, 0.9e6)  # bins used: away from DC, inside the flat pa…` |
| scanner/config.py:222 | проверка настроек | `keep = s.get('tile_keep_ratio')` |
| scanner/config.py:230 | проверка настроек | `gap = s.get('tile_center_gap_hz')` |
| scanner/main.py:622 | шаг плитки | `max_step = ((keep_ratio * rs - center_gap) // resolution) * resolution` |

## Клиппинг и перегрузка (8 бит)

Этап 4.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/sample_processing.py:72 | порог 0,995 и доля 0,1 % | `CLIP_LEVEL = 0.995` |
| scanner/sample_processing.py:73 | порог 0,995 и доля 0,1 % | `OVERLOAD_RATIO = 1e-3` |
| scanner/sample_processing.py:76 | клиппинг и «мёртвый» буфер | `def clip_ratio(iq):` |
| scanner/sample_processing.py:84 | клиппинг и «мёртвый» буфер | `def dead_buffer(iq):` |
| scanner/gain_cal.py:60 | предел клиппинга калибровки | `CLIP_LIMIT = 1e-2        # a reading with more clipped samples is not …` |

## Частота дискретизации и фильтр ПЧ

Этапы 2 и 3.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/config.py:90 | проверенная настройка | `sample_rate=2.4e6,` |
| scanner/config.py:35 | допустимые частоты RTL2832U | `SAMPLE_RATE_RANGES_HZ = ((225001., 300000.), (900001., 3200000.))` |
| scanner/config.py:36 | допустимые частоты RTL2832U | `STABLE_SAMPLE_RATE_HZ = 2.56e6` |
| scanner/sample_processing.py:1245 | запасные 2,4 МС/с | `return 2.4e6` |
| scanner/sample_processing.py:2024 | запасные 2,4 МС/с | `fs = 2.4e6` |
| scanner/cleanup.py:97 | рябь по умолчанию: 2,4 МС/с, шаг 775 кГц | `DEFAULT_RIPPLE_FS = 2.4e6` |
| scanner/cleanup.py:98 | рябь по умолчанию: 2,4 МС/с, шаг 775 кГц | `DEFAULT_RIPPLE_STEP_HZ = 775000` |
| scanner/gain_plan.py:64 | проба A+ (комментарий про 2,4 МС/с) | `PROBE_SAMPLES = 16384   # per probe step (~7 ms at 2.4 MS/s)` |
| scanner/gain_plan.py:65 | проба A+ (комментарий про 2,4 МС/с) | `STEP_RATIO = 0.9        # probe step = STEP_RATIO x sample rate` |
| receivers/rtlsdr.py:21 | фильтр ПЧ R82xx | `IF_BW_MAX_HZ = 2400000` |
| receivers/rtlsdr.py:24 | фильтр ПЧ R82xx | `def if_bandwidth_for(sample_rate):` |
| receivers/rtlsdr.py:33 | фильтр ПЧ R82xx | `def set_if_bandwidth(dev, sample_rate=None):` |
| ui/pyside/qml/DeviceConfigPopup.qml:17 | пределы и умолчание в окне | `property real sampleRate: 2400` |
| ui/pyside/qml/DeviceConfigPopup.qml:56 | пределы и умолчание в окне | `if ((v >= 225 && v <= 300) \|\| (v >= 900 && v <= 3200))` |
| ui/pyside/qml/DeviceConfigPopup.qml:198 | пределы и умолчание в окне | `sampleRateNote.text = '225-300 or 900-3200 kHz';` |

## Диапазон частот донгла

Этап 2.

| Файл:строка | Что | Строка кода |
|---|---|---|
| limits.py:7 | единое место 0,5–1766 МГц | `MIN_FREQ_MHZ = 0.5` |
| limits.py:8 | единое место 0,5–1766 МГц | `MAX_FREQ_MHZ = 1766.` |
| scanner/config.py:147 | проверка диапазона | `if lo < MIN_FREQ_MHZ or hi > MAX_FREQ_MHZ:` |
| scanner/main.py:13 | верх настройки тюнера | `MAX_TUNER_FREQ_HZ = int(MAX_FREQ_MHZ * 1000000)` |
| scanner/cleanup.py:674 | диапазон калибровки пола | `CALIBRATION_RANGE_MHZ = (MIN_FREQ_MHZ, MAX_FREQ_MHZ)   # V22.14: from …` |
| scanner/gain_cal.py:44 | диапазон и группы калибровки шагов | `GAIN_CAL_RANGE_MHZ = (30., 1200.)` |
| scanner/gain_cal.py:52 | диапазон и группы калибровки шагов | `GROUPS_MHZ = ((30., 100.), (100., 170.), (170., 250.), (250., 400.), (…` |
| scanner/gain_profile.py:37 | полосы Suggest gain | `BANDS_MHZ = ((30, 88), (88, 108), (108, 174), (174, 240), (240, 400), …` |
| ui/pyside/qml/ScanControls.qml:71 | пресет диапазона | `[30, 1766, 'All 30-1766'], [174, 240, 'VHF III 174-240'], [823, 865, '…` |
| ui/pyside/qml/ScanControlsDialog.qml:486 | текст окна | `'3. OK starts a scan 0.5-1766 MHz (about 3 minutes) with the ' +` |

## Усиление, PPM, тип тюнера

Этапы 2 и 4.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/config.py:33 | пределы и умолчание | `MIN_GAIN_DB = 0.` |
| scanner/config.py:34 | пределы и умолчание | `MAX_GAIN_DB = 49.6` |
| scanner/config.py:37 | пределы и умолчание | `MAX_PPM = 300` |
| scanner/config.py:91 | пределы и умолчание | `gain=33.8,` |
| ui/pyside/qml/DeviceConfigPopup.qml:18 | умолчание в окне | `property real gain: 33.8` |
| scanner/gain_cal.py:51 | усиление обзора калибровки | `SURVEY_GAIN_DB = 49.6` |
| scanner/gain_profile.py:43 | встроенный профиль усиления V4 (default_gain_profile.json) | `DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__))…` |
| scanner/sample_processing.py:180 | шаги понижения в дБ | `AUTO_GAIN_DROPS_DB = (6., 12., 20., 30.)` |
| scanner/sample_processing.py:292 | шаги понижения в дБ | `VERIFY_DROP_DB = 10.          # nominal gain drop of the check reading…` |
| scanner/sample_processing.py:293 | шаги понижения в дБ | `VERIFY_MIN_DROP_DB = 6.       # less available below the scan gain: no…` |
| ui/pyside/device_config.py:30 | типы тюнеров RTL | `R828D       = 6` |

## Свои сигналы донгла: 28,8 МГц, 14,4 МГц, 480 МГц, образы

Этап 4.6: только has_rtl_artifacts.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/cleanup.py:48 | сетка k×14,4 МГц и 480 МГц | `SPUR_STEP_MHZ = 14.4` |
| scanner/cleanup.py:58 | сетка k×14,4 МГц и 480 МГц | `EXTRA_SPURS_MHZ = [480.0]  # USB 2.0 clock of the dongle` |
| scanner/cleanup.py:43 | пороги скрытия спуров (по V4) | `SPUR_DB = 0.5              # a calibration point this much over the fl…` |
| scanner/cleanup.py:55 | пороги скрытия спуров (по V4) | `SPUR_HIDE_MAX_DB = 20.0` |
| scanner/cleanup.py:56 | пороги скрытия спуров (по V4) | `SPUR_CAL_MARGIN_DB = 6.0` |
| scanner/cleanup.py:324 | функции спуров | `def on_spur_grid(f_mhz):` |
| scanner/cleanup.py:408 | функции спуров | `def spur_freqs(f_lo, f_hi):` |
| scanner/cleanup.py:442 | функции спуров | `def hide_spurs(f_mhz, y_db, limit_db=None, known=None):` |
| scanner/sample_processing.py:241 | образы ±fs и ±28,8 МГц | `XTAL_HZ = 28.8e6` |
| scanner/sample_processing.py:1735 | образы ±fs и ±28,8 МГц | `for off in (fs, -fs, XTAL_HZ, -XTAL_HZ):` |
| scanner/sample_processing.py:242 | уровни образов, замеренные на V4 | `IMAGE_HALF_HZ = 150e3` |
| scanner/sample_processing.py:243 | уровни образов, замеренные на V4 | `IMAGE_OVER_DB = 6.` |
| scanner/sample_processing.py:263 | уровни образов, замеренные на V4 | `ALIAS_DBC = (-52., -36.)       # user's V4: -44 dBc at every gain` |
| scanner/sample_processing.py:264 | уровни образов, замеренные на V4 | `XTAL_DBC = (-80., -60.)        # user's V4: -70 dBc` |
| ui/pyside/qml/Graph.qml:23 | отметки спуров на графике | `// own spurs of the RTL-SDR Blog V4 (multiples of its 28.8 MHz crystal…` |

## Гребёнка 4,16 МГц, рябь плиток, выступы пола

Этап 4.6.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/cleanup.py:496 | гребёнка комплекта владельца | `COMB_F0_MHZ = 4.15996` |
| scanner/cleanup.py:497 | гребёнка комплекта владельца | `COMB_F0_SPAN_MHZ = 0.005      # the comb frequency is fitted within +-…` |
| scanner/cleanup.py:502 | гребёнка комплекта владельца | `COMB_MIN_LINES = 5            # the comb is there when this many lines…` |
| scanner/cleanup.py:504 | гребёнка комплекта владельца | `COMB_MIN_LINES_KNOWN = 2      # short scans: lines exactly at n x COMB…` |
| scanner/cleanup.py:537 | поиск и скрытие гребёнки | `def find_comb(f_mhz, y_db, f0=None):` |
| scanner/cleanup.py:586 | поиск и скрытие гребёнки | `def hide_comb(f_mhz, y_db, limit_db=None):` |
| scanner/cleanup.py:73 | рябь, замеренная на V4 | `RIPPLE_MIN_PERIODS = 40    # shorter scans use the ripple of the calib…` |
| scanner/cleanup.py:74 | рябь, замеренная на V4 | `RIPPLE_CLIP_DB = 3.0       # points further than this from the floor a…` |
| scanner/cleanup.py:93 | рябь, замеренная на V4 | `DEFAULT_RIPPLE_DB = [` |
| scanner/cleanup.py:138 | функции ряби | `def measure_ripple(f_mhz, y_db, start_mhz, period_bins, smooth_bins=61…` |
| scanner/cleanup.py:161 | функции ряби | `def remove_ripple(f_mhz, y_db, start_mhz, ripple_db):` |
| scanner/cleanup.py:82 | выступы пола без антенны (замеры V4) | `LEAK_GRID_BINS = 20        # the floor shape is looked at every 0.5 MH…` |
| scanner/cleanup.py:83 | выступы пола без антенны (замеры V4) | `LEAK_EDGE_STEPS = 5        # an edge: LEAK_DB within 2.5 MHz` |
| scanner/cleanup.py:84 | выступы пола без антенны (замеры V4) | `LEAK_DB = 1.0` |
| scanner/cleanup.py:85 | выступы пола без антенны (замеры V4) | `LEAK_RETURN_DB = 0.5       # "down again": this close to the level bef…` |
| scanner/cleanup.py:86 | выступы пола без антенны (замеры V4) | `LEAK_FALL_DB = 0.5         # ... with a falling edge of at least this …` |
| scanner/cleanup.py:87 | выступы пола без антенны (замеры V4) | `LEAK_MAX_MHZ = 24.0` |
| scanner/cleanup.py:88 | выступы пола без антенны (замеры V4) | `LEAK_MARGIN_MHZ = 1.0` |
| scanner/cleanup.py:615 | общая очистка: здесь же переключатели | `def clean(f_mhz, y_db, start_mhz, period_bins, profile=None, ripple=Tr…` |

## Калибровка пола и КВ-линии (hf_lines)

Этапы 4.4 и 4.5.

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/cleanup.py:69 | граница 31 МГц, калибровка с 0,5 МГц | `HF_BELOW_MHZ = 31.0` |
| scanner/cleanup.py:70 | граница 31 МГц, калибровка с 0,5 МГц | `HF_COVER_MHZ = 1.0         # a calibration starting above this does no…` |
| scanner/cleanup.py:71 | граница 31 МГц, калибровка с 0,5 МГц | `HF_LINE_MIN_DB = 2.0       # a line in the calibration: this much over…` |
| scanner/cleanup.py:301 | поиск и скрытие КВ-линий | `def find_hf_lines(f_mhz, y_db):` |
| scanner/cleanup.py:329 | поиск и скрытие КВ-линий | `def hide_hf_lines(f_mhz, y_db, lines):` |
| ui/pyside/scanner.py:514 | запуск калибровки пола | `"""Scan 0.5-1766 MHz WITHOUT antenna and save the dongle profile."""` |
| scanner/cleanup.py:677 | папка калибровок | `def calibration_dir():` |
| dongles.py:53 | калибровки по серийному номеру | `PREFIX = 'sn-'` |
| dongles.py:54 | калибровки по серийному номеру | `NO_SERIAL = 'no-serial'` |
| dongles.py:56 | калибровки по серийному номеру | `CAL_FILE_RE = re.compile(r'^(dongle_gain.*\.npz\|gain_steps_fs.*\.json\|…` |

## Библиотека донгла и открытие устройства

Этап 2 (приёмники) и этап 9 (macOS).

| Файл:строка | Что | Строка кода |
|---|---|---|
| scanner/sdrwrapper.py:46 | импорт pyrtlsdr | `from rtlsdr import RtlSdr as _RtlSdr` |
| ui/selftest.py:97 | самопроверка | `from rtlsdr import RtlSdr` |
| service.py:33 | текст про RTL-SDR | `NO_DONGLE_TEXT = ('No RTL-SDR dongle found. Plug the dongle in (close …` |
| scan_dll/__init__.py:74 | функции нашей сборки rtlsdr.dll | `STOCK_WARNING = ('The dongle library is not the scanner build: tuning …` |
| receivers/__init__.py:58 | выбор приёмника | `def as_receiver(dev):` |

## Пути и библиотеки по платформам

Этап 9.

| Файл:строка | Что | Строка кода |
|---|---|---|
| dllpath.py:17 | поиск rtlsdr.dll (только Windows) | `DLL_NAMES = ('rtlsdr.dll', 'librtlsdr.dll')` |
| dllpath.py:24 | поиск rtlsdr.dll (только Windows) | `return [os.path.join(prefix, 'Scripts'), prefix]` |
| dllpath.py:39 | поиск rtlsdr.dll (только Windows) | `if sys.platform != 'win32' or not hasattr(os, 'add_dll_directory'):` |
| scan_dll/__init__.py:84 | предупреждение о стоковой DLL | `if (platform or sys.platform) != 'win32' or _cache.get('stock_warned')…` |
| scanner/main.py:531 | запрет сна (только Windows) | `SetThreadExecutionState works per thread: call it in the scan thread.` |
| scanner/main.py:533 | запрет сна (только Windows) | `if sys.platform != 'win32':` |
| scanner/main.py:539 | запрет сна (только Windows) | `func = ctypes.windll.kernel32.SetThreadExecutionState` |
| ui/pyside/main.py:47 | значок в панели задач | `if sys.platform == 'win32':` |
| ui/pyside/main.py:50 | значок в панели задач | `set_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID` |
| utils/dbstore.py:59 | блокировка файлов базы | `if os.name == 'nt':` |
| utils/dbstore.py:71 | блокировка файлов базы | `if os.name == 'nt':` |
| paths.py:34 | папка данных | `DEFAULT_NAME = 'wwb_scanner_data'` |
| paths.py:49 | папка данных | `return os.path.join(os.path.expanduser('~'), DEFAULT_NAME)` |
| portable.py:9 | состав портативной сборки | `_internal\\              Python, Qt, numpy, the program, rtlsdr.dll` |
| portable.py:12 | состав портативной сборки | `rtl-tools\\              rtl_test.exe, rtl_eeprom.exe (+ rtlsdr.dll)` |
