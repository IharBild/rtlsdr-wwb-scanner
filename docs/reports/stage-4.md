# V23.0, этап 4 — нормировка IQ, клиппинг, усиление (29–30.11.2026)

Ветка `v23-multi-device`. Решения владельца 30.11: калибровки RTL остаются в старой папке (А),
коммиты пересобрать, этап отправить.

## Что сделано, по пунктам задания
1. `Receiver.read(n)`: контракт записан (ровно n отсчётов, I и Q в пределах ±1,0); для RTL
   проверен тестом на симуляторе, код чтения не менялся.
2. `clip_ratio(iq, level=None)`: порог из профиля; без аргумента 0,995. RTL вызывает функцию
   по-прежнему с одним аргументом.
3. `Receiver.gain_steps()` (по возрастанию), `Receiver.gain_unit` («dB» / «index»).
4. Приёмник без `supports_gain_remeasure`: нет повторного чтения, соседних плиток, проверки
   пиков, удаления образов, усиления по полосам; калибровка шагов усиления отклоняется с
   текстом (`ScanConfig.unavailable`). Перегруженная плитка остаётся как измерена,
   `SampleSet.overload`, в строке состояния число плиток и полосы.
5. Калибровки другого приёмника: `calibration/<profile.key>/sn-<serial>/` (без серийного
   номера `no-serial`). **RTL — прежние папки** `calibration/sn-<serial>/` (решение владельца).
   Калибровка пола другого приёмника: диапазон из профиля, без ряби, спуров и КВ-линий.
6. Скрытие спуров, гребёнки, КВ-линий и удаление ряби — только при `has_rtl_artifacts`.
7. `clip_level` Airspy помечен TODO-HW; надёжность определения перегрузки не заявляется.
8. В `.npz` истории и экспорта: `device_key`, `sample_rate`, `bits`, `gain`
   (`scan_objects/receiver_info.py`). Файл без них читается как скан RTL (частота и усиление
   неизвестны); повреждённые значения не используются.

## Коммиты
- `5b3be43` — пункт 8.
- `d12c06d` — пункты 5, 6.
- `685be6e` — пункты 1–4, 7.

Пересобраны 30.11 с разрешения владельца: в первой раскладке два промежуточных коммита не
импортировались. Код `685be6e` тот же, что был проверен до пересборки.

## Изменённые файлы
`wwb_scanner/`: `dongles.py`, `service.py`, `receivers/__init__.py`,
`scanner/cleanup.py`, `scanner/config.py`, `scanner/main.py`,
`scanner/sample_processing.py`, `scanner/sdrwrapper.py`, `scan_objects/spectrum.py`,
`scan_objects/receiver_info.py` (новый), `file_handlers/exporters.py`,
`file_handlers/importers.py`, `utils/dbstore.py`; `docs/ARCHITECTURE.md`.
Новые тесты: `test_sample_processing_profile_gain.py`, `test_cleanup_profile_calibration.py`,
`test_dbstore_receiver_info.py`, помощник `tests/profile_scan.py`. Старые тесты не
редактировались.

## Проверки (Linux-песочница)
| Что | Итог |
|---|---|
| новые тесты до кода | 20 из 21 падали |
| `check.py --full`, `5b3be43`, py3.13 | 1565 passed, 7 skipped, 1 xfailed, 623,66 с |
| `check.py --full`, `d12c06d`, py3.13 | 1572 passed, 7 skipped, 1 xfailed, 612,79 с |
| `check.py --full`, `685be6e`, py3.13 | 1579 passed, 7 skipped, 1 xfailed, 604,75 с |
| `check.py --full`, `685be6e`, py3.11 | 1579 passed, 7 skipped, 1 xfailed, 620,77 с |
| `qa_ui.py`, py3.13, на том же коде до пересборки | 54 OK, 0 FAIL |
| `vermin -t=3.11-` | без замечаний |
| `pyflakes`, изменённые файлы | 4 прежних замечания, новых нет |

`qa_perf.py` не запускался.

## CI этапа 3 (`b9d118a`, run 46319591011): success
Linux 3.13: 1556 passed, 9 skipped; Linux 3.11 и 3.14, macOS arm64 и Intel: 1547 passed,
18 skipped; Windows 3.13: 1542 passed, 23 skipped; везде 1 xfailed; сборки библиотеки донгла
(3 системы): по 9 passed.

## Открытые вопросы
1. Для этапа 7 (окно): тексты с «dB» при индексном усилении, Suggest gain и статус
   калибровок для Airspy; усиление по полосам, автоусиление и проверка пиков для Airspy
   выключаются без сообщения; перегруженные плитки не заштрихованы на графике.
2. `.csv`, `.sdb2`, `.sdb3` сведений о приёмнике не хранят.
3. Защита от скана с профилем Airspy без бэкенда — этап 7.

## TODO-HW
- `clip_level` Airspy 0,999: float IQ после фильтра, не отсчёты АЦП.
- `cleanup.CAL_FLOOR_MAX_DB` (−80 дБ) измерен только на RTL, применяется и к другому
  приёмнику.

## Не проверено
Донгл (этапы 2–4 на железе не запускались); Airspy — устройства нет, всё на симуляторе RTL;
Windows и macOS для этапа 4 (CI после push); открытие экспортов в WWB/WSM.
