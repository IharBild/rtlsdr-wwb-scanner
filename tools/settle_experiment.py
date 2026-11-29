#!/usr/bin/env python3
"""Опыт: окно сканера, в котором после перестройки выбрасывается меньше отсчётов.

    python tools/settle_experiment.py          4096 отсчётов
    python tools/settle_experiment.py 8192     другое число (кратно 512)

Меняется только чтение после перестройки в проходе скана; чтения после смены
усиления по-прежнему выбрасывают NUM_SAMPLES_DISCARDED = 16384 (это не
измерялось). Действует, пока открыто это окно; обычный запуск wwb_scanner-ui
не меняется. В логе при каждом скане есть строка "samples dropped after a
retune". TODO-HW: годится ли меньшее число, решают сканы на донгле.
"""
import sys

DEFAULT = 4096


def main(argv=None, run=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        n = int(argv[0]) if argv else DEFAULT
    except ValueError:
        n = None
    from wwb_scanner.scanner import sample_processing as sp
    if not hasattr(sp, 'RETUNE_SAMPLES_DISCARDED'):
        raise SystemExit('The installed program is older than this tool (%s): install '
                         'the same build as this folder.' % sp.__file__)
    if len(argv) > 1 or n is None or n % 512 or not 512 <= n <= sp.NUM_SAMPLES_DISCARDED:
        raise SystemExit('usage: settle_experiment.py [N], N a multiple of 512 from 512 to %d'
                         % sp.NUM_SAMPLES_DISCARDED)
    sp.RETUNE_SAMPLES_DISCARDED = n
    print('EXPERIMENT: %d samples dropped after a retune (normal: %d)'
          % (n, sp.NUM_SAMPLES_DISCARDED), flush=True)
    if run is None:
        from wwb_scanner.ui import launch
        sys.argv = [sys.argv[0]]
        run = launch.run
    return run()


if __name__ == '__main__':
    sys.exit(main())
