# da-harness

- `harness/` is reusable and gets copied to other projects: keep report names, tables, measures and data out of it. Report-specific values belong in the project's `harness.json` (settings: `harness/scripts/project_config.py`).
- `examples/bao-cao-mau/` is the sample project. Run harness scripts from that folder.
- Before creating or changing report pages or visuals, read `harness/design/DESIGN_RULES.md` and follow it. Chart titles are in Vietnamese, complete and self-explanatory.
- Use the theme `harness/design/themes/thanh-theme.json`. If the file is missing, ask for it; do not invent a replacement.
- KPI cards: use `python harness/scripts/build_card.py` for the sub-measures (calculation, title, label, color) and the visual. Do not write them by hand.
- Page header, font sizes and visual sizes: use `python harness/scripts/sync_layout.py <Name.Report>` (preview first, then `--apply`). Do not place them by hand.
- After changing a report, run `python harness/scripts/check_report_design.py <.pbix or .Report>` and fix every `LỖI`.
- After changing measures, run `python harness/scripts/check_model.py <.pbix> [<other .pbix>]`. Fix every `LỖI`; ask before deleting measures it calls unused.
- Tests: `python -m unittest discover harness/tests` (needs `harness/requirements.txt`) and `npm test --prefix harness/tools/pbi-auto-reload`.
