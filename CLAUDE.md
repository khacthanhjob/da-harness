# da-harness

- Purpose: a harness that automates and improves how dashboards are built, without steering what they show. The sample reports are only test material.
- `harness/` is reusable and gets copied to other projects: keep report names, tables, measures, metrics, business terms and design direction out of it, examples and tests included (use `Measure A`, `Chỉ số A`). `harness/tests/test_neutral.py` checks this. Report-specific values belong in the project's `harness.json` (settings: `harness/scripts/project_config.py`).
- `examples/bao-cao-mau/` is the sample project. Run harness scripts from that folder.
- Before creating or changing report pages or visuals, read `harness/design/DESIGN_RULES.md`, then the project's own `designRules` file (see its `harness.json`); that file wins.
- Use the project's `theme`. If the file is missing, ask for it; do not invent a replacement.
- KPI cards: use `python harness/scripts/build_card.py` for the sub-measures (calculation, title, label, color) and the visual. Do not write them by hand. For sub-measures it does not cover (targets, shares) and any other label measure, follow `harness/design/MEASURE_RULES.md`.
- Page header, font sizes and visual sizes: use `python harness/scripts/sync_layout.py <Name.Report>` (preview first, then `--apply`). Do not place them by hand.
- After changing a report, run `python harness/scripts/check_report_design.py <.pbix or .Report>` and fix every `LỖI`.
- After editing `.Report` or `.SemanticModel` files yourself, run `python harness/scripts/desktop_bridge.py reload <Name.Report>` (`--model` for the semantic model), then check the pages with its `screenshot` command. Harness scripts reload by themselves. Never add `--discard-unsaved` without asking.
- After changing measures, run `python harness/scripts/check_model.py <.pbix> [<other .pbix>]`. Fix every `LỖI`; ask before deleting measures it calls unused.
- Tests: `python -m unittest discover harness/tests` (needs `harness/requirements.txt`) and `npm test --prefix harness/tools/pbi-auto-reload`.
