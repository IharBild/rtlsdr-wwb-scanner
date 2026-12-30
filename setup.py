# Copyright (c) 2017-2019 Matthew Reid. Changed since 2026-11-13 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
from setuptools import setup

# All metadata is in setup.cfg (V21.3: PEP 517 build through pyproject.toml).
setup(
    entry_points={
        'console_scripts': [
            'wwb_scanner-ui = wwb_scanner.ui.launch:run',   # V21.3: clear message without Qt
        ],
        # UX research 07.12.2026: the same window without a console window
        # (pip makes a .exe that does not open one on Windows). The first one
        # stays for the messages and the log in the console.
        'gui_scripts': [
            'wwb_scanner-window = wwb_scanner.ui.launch:run',
        ],
    },
)
