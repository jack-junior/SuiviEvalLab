# A tour of the code

This page is for a new contributor. It explains how the pieces fit, where to look when you want to change something, and walks through one real feature from the screen down to the statistics. Read it with [architecture.md](architecture.md) (the layers and the key files) and [conventions.md](conventions.md) (the rules).

## The idea in one minute

SuiviEvalLab is a Windows desktop application. What the user sees is a React interface running in Electron. It never computes anything. Every action is a call to the Python engine, a separate process that owns the project file and the business rules. Anything statistical goes one level further, to a persistent R process that uses the `survey` package.

```
screen (React)  ->  call("indicator.save", {...})
   -> main process (allowlist, file tokens)
      -> Python engine (JSON-RPC): checks, saves, orchestrates
         -> R worker: estimates, intervals, tests, reproducible script
```

The project is one SQLite file (`.sme`). The raw data is stored once and never modified. Cleaning rules, indicators and analyses are small JSON records, so cleaned data and results are always recomputed from the raw data and the journal.

## Where things live

| You want to change | Look in |
|---|---|
| A screen, a form, a label | `apps/desktop/src/renderer/screens/`, texts in `i18n/messages.ts` |
| What the interface may ask the engine | `ALLOWED` in `apps/desktop/src/main/main.ts` |
| A rule about indicators, datasets, cleaning | `engine/python/sme_engine/` (`indicators.py`, `datasets.py`, `cleaning.py`) |
| How a request is handled | `service.py` (data and analysis), `project_setup.py` and the other modules that register RPC methods |
| A statistic, an interval, a test | `engine/r/R/*.R`, with Python tests in `engine/python/tests/` |
| The Word report or the Excel exports | `report.py`, `reports.py`, `plan.py` |
| Synchronisation between devices | `sync.py`, `server/relay.py` |
| Build, installer, checks | `.github/workflows/`, `tools/` |

## Run it and test it

```bash
# engine tests (fast, needs R for the statistical ones)
cd engine/python && python -m pytest -q

# the application, with live reload of the interface
cd apps/desktop && npm ci && npm start

# what CI runs on the interface
npm run typecheck && npm run lint && npm run build
```

`npm run lint` also runs three project checks: every message exists in French and English (`tools/check-i18n.mjs`), every source file carries the licence header (`tools/check-headers.mjs`) and the colours meet WCAG AA (`tools/check-contrast.mjs`). The end-to-end test (`tools/e2e/electron-smoke.mjs`) drives the real application with Playwright; CI runs it on the Windows installer.

## Branches and pull requests

The 1.0 work happens on `feat/v1`, and `main` is only updated at the release. Branch from `feat/v1`, open your pull request against `feat/v1` and not against `main`. Every push to `feat/v1` builds the Windows installer in CI, which is how the team tests. Keep a pull request to one subject, add tests for the behaviour you change, and run the checks of [CONTRIBUTING.md](../CONTRIBUTING.md) before you push.

## A feature from top to bottom: custom indicator types

Users can define their own indicator type with a formula, for example a relative risk `(A/B)/(C/D)` where A to D are counts taken from the data. It crosses every layer, so it is a good map of the code.

1. **The formula is parsed, never executed.** `engine/python/sme_engine/custom_types.py` reads the text with a small parser (numbers, quantity letters, `+ - * / ^`, parentheses, `log`, `exp`, `sqrt`) and rewrites it as an R expression over `.A`, `.B`. Anything else is rejected with an error key. The types of a project are kept as JSON in the `meta` table, under `indicator_types`.
2. **The indicator says what each letter means.** An indicator with unit `custom` stores the type it uses and, for each quantity, conditions on columns (a count) or a numeric column (a sum). `indicators.py` validates the shape, `Service.save_indicator` cleans it, and `Service._prepare_custom` turns the data into one numeric column per quantity.
3. **R does the statistics.** `sme_custom_one` in `engine/r/R/estimate.R` computes the weighted total of each quantity with `svytotal`, then applies the formula and gets the standard error with `svycontrast`, which is the delta method. The interval is linear or logarithmic. The same file builds the script the user can export.
4. **Everything that shows an indicator follows.** The report, the monitoring plan and the comparison of two collections have a branch for the custom unit (`report.py`, `plan.py`, `Service._compare_custom`). The unit names live in a dictionary in each module, so a new unit has to be added to all of them.
5. **The interface.** `screens/CustomTypes.tsx` is the manager (create, edit, delete), `screens/IndicatorRule.tsx` binds the quantities to columns, `screens/Indicators.tsx` ties them together. The calls are `indicator_type.save`, `indicator_type.delete` and `indicator.save`, each added to `ALLOWED` in `main.ts`.
6. **Tests.** `engine/python/tests/test_custom_types.py` checks the parser, the type rules, a relative risk against a hand calculation (with and without weights), the comparison of two collections and the plan export.

## Adding something yourself

A new engine method, in short: write the logic in the right Python module, register the RPC method, add its name to `ALLOWED`, call it from the interface with `call<T>("name", params)`, and add the types to `renderer/api.ts`. If it needs a statistic, put the R function in `engine/r/R/` first and test it against a direct R call.

A new screen: add a view name in `state.tsx`, a menu entry and the render in `App.tsx`, the screen in `screens/`, and every text in both languages in `i18n/messages.ts` (use the same key in French and English, `npm run lint` fails if one is missing).

Things that surprise new contributors:

- File paths never come from the interface. Dialogs run in the main process and hand back a token that the host swaps for the path.
- Server tokens and passwords are never stored in the project file and never sent back to the interface.
- Results are cached in memory by a key built from the data and the settings. When you add a setting that changes a result, make sure it is part of the key.
- The project schema has a version number; changing the shape of a table needs a migration, and a bump breaks files that carry the old number. Prefer a new key in `meta` or a new field in a JSON record, which older files simply do not have.
- The interface is French and English. Write a message in both, with no placeholder left out.
