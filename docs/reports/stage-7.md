# V23.0, этап 7 — бэкенд Airspy Mini (30.11.2026)

Ветка `v23-multi-device`, версия 22.14.0. Отправлено до `38dc4e7`; подписи усиления (`eb3b5a8` и это
дополнение) не отправлены: для push нужно «да».

**На настоящем Airspy ничего не проверялось.** Всё ниже проверено на подмене библиотеки
libairspy (`tests/fake_airspy.py`) и на симуляторе. Задание начинает этот этап, «когда Airspy
Mini у владельца»; код написан раньше.

## Что сделано
1. `receivers/airspy.py`, `AirspyReceiver` (ctypes). Без libairspy программа работает с RTL
   как раньше. Файл библиотеки можно указать переменной `WWB_AIRSPY_LIB`.
2. Поток: callback только копирует буфер; после перестройки отбрасываются `settle_samples`;
   потерянные отсчёты (`dropped_samples`) — `SamplesDropped`, плитка повторяется, число
   пишется в лог; ожидание ограничено таймаутом; остановка потока и закрытие идут без
   блокировки, которую ждёт callback.
3. Скан с профилем `airspy_mini` открывает этот бэкенд; калибровки лежат в папке
   `calibration/airspy_mini/sn-…`; в список донглов RTL приёмник не попадает.
4. Окно: Airspy в списке Device Settings после донглов RTL (по умолчанию RTL). Для Airspy —
   список 3000/6000 кГц и «Gain (index, not dB)» 0–21; значения RTL хранятся отдельно и не
   меняются. «Suggest gain» и калибровка ступеней усиления отклоняются с сообщением.
5. `drivers/README.md`: откуда взять libairspy. Бинарников в репозитории нет.
6. `tools/airspy_probe.py`: первый замер на настоящем приёмнике.

## Принятые решения
- «`dongles.py` получает поле driver» сделано как `dongles.DRIVERS` / `driver_of()` и поле
  `driver` в списке окна. Airspy в реестр донглов RTL не добавлен.
- Приёмник ограничивает отсчёты диапазоном ±1; наибольшее значение до ограничения хранится в
  `peak` (его показывает замер).
- При открытии bias tee выключается (`airspy_set_rf_bias(0)`).
- Частоты дискретизации — пересечение профиля и ответа устройства; другие отклоняются.

## Как провести замер (когда приёмник будет)
Из папки проекта, в окружении V23, программа сканера закрыта. `606.5` — частота своей несущей,
`500` — пустое место (разница уровней от 6 дБ):

    python tools/airspy_probe.py --a 606.5 --b 500

Прислать `docs/reports/airspy-probe.md`. Проверка самого скрипта без приёмника: добавить
`--simulate` (числа симулятора ничего не говорят о приёмнике).

## Коммиты
`3da0e88` бэкенд; `d670ef2` выбор бэкенда по профилю; `8890883` окно; `1b40bc3` лишний импорт;
`c4fc762` README; `e2394cd` замер; `7442eb5` запуск замера из папки проекта.

## Изменённые файлы
- Новые: `wwb_scanner/receivers/airspy.py`, `tools/airspy_probe.py`, `tests/fake_airspy.py`,
  `tests/test_airspy_receiver.py` (30), `tests/test_sdrwrapper_airspy_scan.py` (6),
  `tests/test_device_config_airspy.py` (3), `tests/test_airspy_probe.py` (5), этот отчёт.
- Программа: `receivers/__init__.py`, `scanner/sdrwrapper.py`, `scanner/sample_processing.py`,
  `dongles.py`, `ui/pyside/device_config.py`, `ui/pyside/scanner.py`, `qml/DeviceConfigPopup.qml`,
  `qml/main.qml`.
- Прочее: `docs/ARCHITECTURE.md`, `drivers/README.md`, `tools/qa_ui.py` (U56),
  `tools/rtl_settle_probe.py` (необязательный размер блока; по умолчанию прежний).

## Правки старых тестов (только имя подменяемого объекта в monkeypatch)
Раньше профиль Airspy открывался под именем `RtlSdr`, теперь — `Airspy`. Ожидаемые значения не
менялись.
- `tests/profile_scan.py`: `'Airspy' if conf['device'].get('profile') else 'RtlSdr'`
- `tests/test_config_rate_parameters.py`: `'RtlSdr' if profile == 'rtlsdr' else 'Airspy'`
- `tests/test_receiver_contract.py`: `'RtlSdr' if profile is RTL_SDR else 'Airspy'`

## Проверки (Linux-песочница, USB — модель, Airspy — подмена)
| Что | Итог |
|---|---|
| `check.py --full`, `7442eb5`, py3.13, numpy 2.5.5 | 1643 passed, 7 skipped, 1 xfailed, 605,42 с |
| `check.py --full`, `7442eb5`, py3.11 | 1643 passed, 7 skipped, 1 xfailed, 626,46 с |
| `tests/test_bitwise_baseline.py` (RTL побитно), оба venv | 12 passed |
| `tools/qa_ui.py`, py3.13 | 55 OK, 0 FAIL (U56: скан из окна через подмену, 470–482 МГц, 481 точка) |
| Снимок окна Device Settings с Airspy | просмотрен |
| `vermin -t=3.11-` по изменённым файлам | нарушений нет |
| `pyflakes` по изменённым файлам | 3 замечания в строках, которые этот этап не менял |

CI этапа 6 (`894b275`, запуск 46366218538) — успех. Linux 3.11/3.13/3.14 и macOS arm64/Intel:
1588 passed, 18 skipped, 1 xfailed; Windows: 1583 passed, 23 skipped, 1 xfailed. В прошлом
запуске Linux 3.13/3.14 пропускали 9 тестов: разница в 9 равна числу побитных сценариев RTL,
которые пропускаются без эталона для процессора машины. Это вывод по коду и числам, ключ
машины в логе CI не напечатан. Локально эти сценарии прошли.

CI этапа 7 до `38dc4e7` (запуск 46373705899) — успех: Linux 3.11/3.13 1641 passed, 9 skipped;
Linux 3.14 и macOS arm64/Intel 1632 passed, 18 skipped; Windows 1627 passed, 23 skipped;
везде 1 xfailed.

## Дополнение: подписи усиления (`eb3b5a8`)
По решению владельца (30.11) исправлены подписи, где индекс усиления Airspy писался как «dB»:
«Gain now» и подсказка «Suggest gain» в Scan settings, подсказка у уровня в главном окне,
тексты и строка состояния калибровки, имя калибровки в списке сканов. Теперь «index 10»;
тексты RTL прежние. Сообщение «Suggest gain» теперь сбрасывается при смене приёмника (раньше
оставалось), а после Cancel вместо пустой строки показывается «Gain now».
Файлы: `receivers/profile.py` (`gain_text`), `scanner/cleanup.py`, `service.py`,
`ui/pyside/scanner.py`, `qml/ScanControlsDialog.qml`, `qml/main.qml`, `tools/qa_ui.py` (U56),
`tests/test_profile_gain_text.py` (новый, 4), `tests/test_device_config_airspy.py` (дополнен).
Проверки на `eb3b5a8`: `check.py --full` py3.13 1647 passed, 7 skipped, 1 xfailed (626,49 с);
py3.11 1647 passed, 7 skipped, 1 xfailed (625,27 с); `qa_ui` 55 OK, 0 FAIL.

## Открытые вопросы
1. Подсказки переключателей в Scan settings (перегрузка, проверка пиков, усиление по
   диапазонам) описывают RTL; строка калибровки ступеней для Airspy пишет «none - Overload uses
   the nominal steps», хотя для Airspy она недоступна. Не менялось.
2. Виден ли Airspy R2 в том же списке устройств, не проверено; открытие откажет, если у него
   нет 3 или 6 МС/с.
3. Для Airspy без сообщения не действуют: усиление по диапазонам, автоусиление и проверка
   пиков (профиль не умеет перемерять с другим усилением).
4. Перегруженные плитки Airspy не закрашиваются; надёжность определения перегрузки не
   заявляется.
5. CSV и sdb2/sdb3 не хранят, каким приёмником сделан скан.
6. Есть ли в выпуске libairspy 1.0.10 все используемые функции, не проверено (запрос на чтение
   файла выпуска не был подтверждён). Загрузка `airspy.dll` и её зависимостей на Windows не
   проверена. Готовая `airspy.dll` на airspy.com не найдена.
7. Homebrew: формула `airspy` помечена устаревшей, отключение 30.05.2027.

## TODO-HW
Масштаб float32 библиотеки; `settle_samples`; `clip_level`; полезная полоса и
`tile_step_ratio`; усиление по умолчанию; `airspy_set_packing` не используется; предел уровня
пола калибровки (`cleanup.CAL_FLOOR_MAX_DB`) задан только для RTL; потери отсчётов и загрузка
процессора на настоящем потоке.

## Не проверено
Настоящий Airspy; Windows и macOS с libairspy; эфир; импорт сканов Airspy в WWB и WSM.
Проверки RTL на донгле после этапов 2–6 по-прежнему ждут контрольных сканов.
