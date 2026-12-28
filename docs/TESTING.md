# Testing

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q -m "not windows and not altium"
```

The suite has about 8,400 tests in `tests/`. It covers the checks, calculators, file readers, placement, routing, server
and UI logic. Altium is replaced by a fake, so no Altium is needed. Expect tens of minutes on one core: the routing tests
route whole boards. A single file runs on its own, for example `python -m pytest -q tests/test_four_layer.py`.

| marker | needs | how to run |
|---|---|---|
| none | Python, git, Node.js (for the UI tests) | the command above |
| `windows` | Windows itself | `python -m pytest -q -m "windows or altium"` on a Windows PC |
| `altium` | a running Altium Designer | the same, after `set PCB_ADVISOR_ALTIUM=1` |

A test that lacks what it needs is skipped and says why. The browser tests also need `pip install playwright==1.63.0` and
Chromium at `/opt/pw-browsers/chromium`.

## GitHub Actions

All three workflows are started by hand (Actions tab > the workflow > Run workflow):

| workflow | what it runs |
|---|---|
| `tests.yml` | the portable suite on Linux |
| `check.yml` | the suite on Linux, Windows and macOS, and the worked example |
| `install.yml` | the real installers on Windows and macOS, with git and from a ZIP |

## Worth looking at

| test | what it proves |
|---|---|
| `tests/test_stm32_board_offline.py` | a 60-part STM32 board: 45 of 45 nets routed, 0 violations, same result every run |
| `tests/test_live_stm32_routing.py` | a 26-part board first routed live in Altium: 18 of 18 nets |
| `tests/test_four_layer.py` | 4-layer stack-up, planes and refusals |
| `tests/test_static_gates.py` | UI JavaScript, Python lint, structure of the Altium script |

The agent's quality is measured separately: [BENCHMARK.md](BENCHMARK.md).
