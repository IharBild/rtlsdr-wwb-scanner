# rtlsdr-wwb-scanner: rules for coding agents

RF scanner for wireless microphone and in-ear coordination (RTL-SDR), with
export to Shure Wireless Workbench and Sennheiser WSM. A wrong level or an
invented point costs interference during a show: accuracy comes first.

Code map, data flow and invariants: `docs/ARCHITECTURE.md`.
Current task: `docs/TASK-v23.md`. Stage reports and test counts: `docs/reports/`.
Do not take facts from older skills or notes about earlier versions.

## Commands

    python tools/check.py --fast           while editing (stops at the first failure)
    python tools/check.py --full           the only run that means "done"
    python tools/check.py --fast tests/test_x.py     one file
    python tools/check.py --full --verbose           the whole pytest output
    python tools/qa_ui.py                  program window with the simulator
    python tools/qa_perf.py                speed and memory without a dongle

Tests need no dongle (`tests/sim.py`). Without a display set
`QT_QPA_PLATFORM=offscreen`. Linux sandbox: `sh tools/sandbox_setup.sh`.

## Rules

1. Work only inside this repository. The main branch is `v4-fixes` (one line
   of development since 02.12.2026): commit there, or on a branch of the task
   that is merged into it. Only commits that pass `tools/check.py --full` or a
   named targeted test go in. Never commit to `master` (rule 9 covers push).
2. Python 3.11+, window in PySide6 only, levels in dBFS/Hz only, gaps of a scan
   are never filled with invented values, license GPL-2.0-only: no code and no
   dependency under GPL v3, LGPL v3 or Apache-2.0 (no pyrtlsdr, PySide6-Addons,
   Qt Charts, Qt Graphs); what goes into a build is in `tools/portable/contents.py`.
3. TDD for code: a failing test first.
4. RTL-SDR behaviour does not change. Existing tests pass without changed
   expected values. When code moves, only module names in imports, monkeypatch
   and source reading may change in tests; list every such edit. Anything else:
   stop and explain.
5. One stage at a time; after a stage report and wait.
6. Hardware values nobody measured are marked `# TODO-HW`. Never say that
   something was checked on hardware when it was not.
7. No new dependencies without asking. Code comments and GUI texts in English,
   reports to the owner in Russian.
8. When a requirement is unclear or differs from the code, ask one question and stop.
9. Without an explicit "yes" of the owner: no push, tag, release,
   `git reset --hard`, `git clean`, history rewrite or branch deletion.

## Reading and editing code

- In a file longer than 400 lines find the place with a search first, then read
  the whole function, its callers and its tests.
- For DSP, USB, threads and before moving code, read the whole file.
- Make targeted edits; do not rewrite whole files.
- Read the docstring of a module and its entry in `docs/ARCHITECTURE.md` before
  changing it.
- Keep the "why" comments next to the code they explain.
- New tests of the V23 task are named `test_<module>_<what is checked>.py`.
  Existing tests keep their names.

## Do not read

- `drivers/*/x64`, `drivers/*/x86`: built DLLs and programs.
- `tests/reference/*.sdb3`, `tools/manifest_*.json`: data, read by the tests.
- Scan data, logs and calibration files: summarise them with a short script.
