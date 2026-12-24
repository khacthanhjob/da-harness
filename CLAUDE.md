# da-harness

- Before creating or changing report pages or visuals, read `design/DESIGN_RULES.md` and follow it. Chart titles are in Vietnamese, complete and self-explanatory.
- Use the theme `design/themes/thanh-theme.json`. If the file is missing, ask for it; do not invent a replacement.
- After changing a report, run `python scripts/check_report_design.py <.pbix or .Report>` and fix every `LỖI`.
- Tests: `python -m unittest discover tests` and `npm test --prefix tools/pbi-auto-reload`.
