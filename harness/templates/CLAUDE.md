# Power BI project

Uses the reusable harness in `harness/` (see `harness/README.md`). Project settings are in `harness.json`.

- Before creating or changing report pages or visuals, read `harness/design/DESIGN_RULES.md` and follow it. Chart titles are in Vietnamese, complete and self-explanatory.
- Use the theme `harness/design/themes/thanh-theme.json`. If the file is missing, ask for it; do not invent a replacement.
- KPI cards: use `python harness/scripts/build_card.py` for the sub-measures (calculation, title, label, color) and the visual. Do not write them by hand.
- Page header, font sizes and visual sizes: use `python harness/scripts/sync_layout.py <Name.Report>` (preview first, then `--apply`). Do not place them by hand.
- After changing a report, run `python harness/scripts/check_report_design.py <.pbix or .Report>` and fix every `LỖI`.
- After changing measures, run `python harness/scripts/check_model.py <.pbix> [<other .pbix>]`. Fix every `LỖI`; ask before deleting measures it calls unused.
- Keep `harness/` free of anything specific to this report: put it in `harness.json`.
