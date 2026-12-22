rtlsdr.dll scanner-v9 (пробная сборка 22.12.2026) - раздельное усиление LNA, микшера и VGA

Что нового по сравнению со scanner-v8
  Две функции: rtlsdr_set_tuner_gain_ext() и rtlsdr_get_tuner_gain_ext().
  VGA (усилитель после микшера) можно задать вручную: коды 0..15, примерно
  от -4,7 до 40,8 дБ по замерам на 928 МГц (не на вашем донгле).
  Обычные 29 ступеней и автоматическое усиление пишут в тюнер то же, что v8
  (VGA код 8 = 16,3 дБ): проверено на модели USB, на донгле НЕ проверено.

Для чего
  Замер tools\vga_probe.py: перенести часть усиления из LNA и микшера в VGA и
  посмотреть, станет ли меньше ложных пиков без потери чувствительности.
  Выигрыш не доказан. Сканер сам VGA не меняет; обычная сборка - v8.

Только Windows x64. macOS и Linux остаются на v8.

Установка (сканер закрыт, окружение сканера активно)
  python drivers\rtlsdr-scanner-v9\install_dll.py
Откат на то, что было до v9
  python drivers\rtlsdr-scanner-v9\install_dll.py rollback

Сборка: source\build_all.sh (rtl-sdr-blog aed0ea1 + патчи 0001-0010, libusb
v1.0.30), модель USB: source\model\run_model.sh. Лицензии: source\COPYING.*
