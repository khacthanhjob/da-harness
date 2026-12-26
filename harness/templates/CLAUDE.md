# Power BI project

Uses the reusable harness in `harness/` (see `harness/README.md`). Project settings are in `harness.json`.

- The harness says how to build, the user says what to show. Do not add metrics, comparison periods, targets or conclusions the user has not asked for: ask. Examples in the harness docs are not suggestions.
- If a choice needed for the task is empty in `harness.json` (`periods`, `cardPeriods`, `language`, `lowerIsBetter`...), ask and record the answer there.
- Before creating or changing report pages or visuals, read `harness/design/DESIGN_RULES.md`, then the file named by `designRules` if set; that file wins. Chart titles are complete, self-explanatory and in `language`.
- Use the theme named by `theme`. If it is not set, keep the report's own theme. If the file is missing, ask for it; do not invent a replacement.
- KPI cards: use `python harness/scripts/build_card.py` for the sub-measures (calculation, title, label, color) and the visual. Do not write them by hand. For sub-measures it does not cover (targets, shares) and any other label measure, follow `harness/design/MEASURE_RULES.md`.
- After building or changing a card, run `python harness/scripts/check_card_values.py <Name.Report>` with the report open (`build_card.py --report` does it by itself). Fix K1-K8 before handing over and look at K9: a sub-measure must not contradict its main measure.
- Font sizes, visual sizes and rounded corners: use `python harness/scripts/sync_layout.py <Name.Report>` (preview first, then `--apply`). Do not place them by hand. Run it again after adding a card or a chart.
- Every page with data has a "data updated" line between the filters and the first chart (after `header_rows.py`): `python harness/scripts/update_line.py <Name.Report>`. If `updateLine.lines` is empty, ask which date column tells how recent each data source is.
- Page header: use `python harness/scripts/header_rows.py <Name.Report>` (preview first, then `--apply`) after adding a page or a filter. First row: logo, page title, page navigation on the right; second row: buttons, dropdowns, date filters on the right. Every set of buttons needs a title that says what it filters. Then take a screenshot and check by eye that logo, title and navigation are level; if the logo picture has empty margins, set `header.logoOffset`.
- Tables and matrices: after adding or moving columns, run `python harness/scripts/pair_columns.py <Name.Report>` (preview first, then `--apply`), so that a share or change stands right next to its measure, in the same color.
- After changing a report, run `python harness/scripts/check_report_design.py <.pbix or .Report>` and fix every `LỖI`.
- After editing `.Report` or `.SemanticModel` files yourself, run `python harness/scripts/desktop_bridge.py reload <Name.Report>` (`--model` for the semantic model), then check the pages with its `screenshot` command. Harness scripts reload by themselves. Never add `--discard-unsaved` without asking.
- Do not refresh data unless it is needed: when the user wants the newest data, or after changing a calculated column, a calculated table or a source query. A "Refresh now" bar after a layout, format or measure change is no reason. When needed, make all model edits first, then run `python harness/scripts/desktop_bridge.py refresh <Name.Report>` once; it leaves unsaved work, so ask the user to press Ctrl+S.
- After changing measures, run `python harness/scripts/check_model.py <.pbix> [<other .pbix>]`. Fix every `LỖI`; ask before deleting measures it calls unused.
- Keep `harness/` free of anything specific to this report: put it in `harness.json`.
