# Exports

Everything the platform makes as a file lands here, in the repo (owner decision, 19 Nov 2026).

| Folder | What | In git |
|---|---|---|
| `decks/` | Finished decks from the deck runner (`~/tools/claude-cli-proxy/deck_runner.py`): `<date>-<title>-<run>.pptx`, and the `.pdf` when the run made one | yes |
| `runs/` | The runner's working folder per run: brief, data, drafts, renders, events, state | no (`.gitignore`) |

The runner's folders default to this repo (`DECK_REPO`, override with `DECK_RUNS_DIR` / `DECK_EXPORTS_DIR`). The app's
own downloads (dashboard decks, PDFs, CSVs) are made in memory and go straight to the browser; they are not stored on
the server.
