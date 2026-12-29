WWB Scanner - portable version (Windows 10/11, 64-bit)
=======================================================

Runs without installing Python. Unpack the folder anywhere you can write to
(a USB stick, Documents, the Desktop) and start wwb_scanner.exe.

WARNING: no DC voltage on the antenna cable
-------------------------------------------
Never connect the dongle to a coax line that carries DC. Wireless-mic receivers
and antenna distribution systems often put 10-15 V on antenna lines (to power
active antennas such as the Shure UA874, or amplifiers): this can damage the
dongle. Switch that voltage off, or put a DC block between the powered side and
the dongle; the active antenna then needs its power on the antenna side of the
block. The dongle's own 4.5 V bias tee (never switched on by this program) is no
substitute.

The dongle needs the WinUSB driver once per PC
----------------------------------------------
Plug in the RTL-SDR dongle and start the program. If the dongle has no driver
it can use, the button "Install the driver" appears; Windows then asks for
administrator rights ("unknown publisher": the helper is not signed). It
replaces the driver of the dongle's receiver interface (TV programs no longer
see it) and adds a certificate made on this PC to the trusted certificates of
Windows. Details and how to undo it: drivers/winusb-helper in the source.
By hand instead: Zadig (https://zadig.akeo.ie), Options > List All Devices,
"Bulk-In, Interface (Interface 0)" or "RTL2838UHIDIR", WinUSB, Replace Driver.
Not needed if SDR# / SDR++ / an earlier install already works on this PC.

The Airspy Mini needs nothing: Windows installs its driver by itself, and the
library for it (airspy.dll) is in this folder.

Where the data are
------------------
Everything the program writes stays in the "data" folder next to the exe:
scan history, calibrations of each dongle, window settings, logs. Take the
whole folder with you to keep them. (If the folder can not be written to,
for example under C:\Program Files, the data go to
%USERPROFILE%\wwb_scanner_data instead.)

The first start
---------------
Windows may say "Windows protected your PC": the exe is not signed.
Click "More info" > "Run anyway".
A check without scanning:  wwb_scanner.exe --selftest
(report: data\logs\selftest.txt). Program output: data\logs\console.txt,
log: data\logs\wwb_scanner.log.

Two dongles with the same serial number
---------------------------------------
Many dongles (the RTL-SDR Blog V4 too) have the serial number 00000001.
To tell two apart, give each its own number, one dongle plugged in at a time:
    rtl-tools\rtl_eeprom.exe -s 00000002
then unplug and plug it in again.

Update
------
Unpack the new version next to the old one and move the "data" folder into it.

License and source code
-----------------------
WWB Scanner is free software under the GNU General Public License, version 2
(the file LICENSE in this folder). You may copy and share it. The source code
of this version, with the dongle library patches, is at
    https://github.com/IharBild/rtlsdr-wwb-scanner  (branch v4-fixes)
the exact revision is in VERSION.txt. The original program:
    https://github.com/nocarryr/rtlsdr-wwb-scanner
Inside: Python, Qt for Python (PySide6, LGPL v3), numpy (BSD),
librtlsdr (GPL v2), libusb (LGPL v2.1, the file COPYING.libusb.LGPL-2.1),
libairspy (BSD and MIT, LICENSE.libairspy) and, in usb-driver, libwdi (LGPL v3,
COPYING.libwdi.LGPL-3.0 with COPYING.GPL-3.0).

Checking the download
---------------------
The release page lists the SHA-256 of the zip (also in the .sha256 file).
In PowerShell:  Get-FileHash WWB-Scanner-...-portable.zip
The two must match.

------------------------------------------------------------------------
WWB Scanner - портативная версия (Windows 10/11, 64 бит)

Работает без установки Python. Распакуйте папку туда, где есть право записи
(флешка, Документы, Рабочий стол), и запустите wwb_scanner.exe.

ВНИМАНИЕ: никакого постоянного напряжения на антенном кабеле
Не подключайте донгл к коаксу с постоянным напряжением. Приёмники и антенные
дистрибьюторы часто подают 10-15 В на антенные линии (для активных антенн,
например Shure UA874, или усилителей): донгл может выйти из строя. Выключите
это напряжение или поставьте DC-блок между стороной с питанием и донглом;
активной антенне питание тогда нужно подавать со стороны антенны. Собственный
bias tee донгла (4,5 В, программа его не включает) их не заменяет.

Драйвер WinUSB для донгла - один раз на каждом ПК
Подключите донгл и запустите программу. Если у донгла нет подходящего
драйвера, появится кнопка "Установить драйвер"; Windows запросит права
администратора ("неизвестный издатель": помощник не подписан). Меняется
драйвер приёмного интерфейса донгла (ТВ-программы перестают его видеть), и в
доверенные сертификаты Windows добавляется сертификат, созданный на этом ПК.
Подробности и как отменить: drivers/winusb-helper в исходном коде.
Вручную: Zadig (https://zadig.akeo.ie), Options > List All Devices,
"Bulk-In, Interface (Interface 0)" или "RTL2838UHIDIR", WinUSB, Replace Driver.
Не нужно, если на этом ПК уже работают SDR# / SDR++ / прежняя установка.

Для Airspy Mini ничего ставить не нужно: драйвер Windows ставит сама, а
библиотека (airspy.dll) лежит в этой папке.

Данные
Всё, что пишет программа, лежит в папке "data" рядом с exe: история сканов,
калибровки каждого донгла, настройки окна, журналы. Чтобы взять их с собой,
переносите папку целиком. Если в папку писать нельзя (C:\Program Files),
данные пойдут в %USERPROFILE%\wwb_scanner_data.

Первый запуск
Windows может написать "Windows защитила ваш компьютер": exe не подписан.
Нажмите "Подробнее" > "Выполнить в любом случае".
Проверка без скана:  wwb_scanner.exe --selftest  (отчёт data\logs\selftest.txt).

Два донгла с одинаковым серийным номером
У многих донглов (и у V4) номер 00000001. Чтобы их различать, запишите каждому
свой номер, подключая по одному:  rtl-tools\rtl_eeprom.exe -s 00000002
затем переподключите донгл.

Обновление
Распакуйте новую версию рядом со старой и перенесите в неё папку "data".

Лицензия и исходный код
WWB Scanner - свободная программа под лицензией GNU GPL версии 2 (файл LICENSE
в этой папке): её можно копировать и передавать. Исходный код этой версии
вместе с патчами библиотеки донгла: https://github.com/IharBild/rtlsdr-wwb-scanner
(ветка v4-fixes), точная ревизия - в VERSION.txt.
Лицензии: libusb (LGPL v2.1) - COPYING.libusb.LGPL-2.1; libairspy (BSD, MIT) -
LICENSE.libairspy; libwdi (LGPL v3, папка usb-driver) -
COPYING.libwdi.LGPL-3.0 и COPYING.GPL-3.0.

Проверка скачанного архива
На странице релиза указан SHA-256 архива (и в файле .sha256).
В PowerShell:  Get-FileHash WWB-Scanner-...-portable.zip  - значения должны совпасть.
