# Power BI Harness

Reusable tools for Power BI projects, built on **[microsoft/powerbi-modeling-mcp](https://github.com/microsoft/powerbi-modeling-mcp)** (`v1.0.1`). It automates *how* a dashboard is built; *what* it shows is up to each project. This folder contains no metrics, business terms or design direction: those choices live in `harness.json`, outside it.

## Add It to a Project

From a checkout of the harness repository:

```powershell
python harness\init_project.py "D:\Project\<project>" --report-name "<report name>"
```

Then, in the project folder:

```powershell
pip install -r harness\requirements.txt
```

This creates `harness/`, `harness.json`, `.mcp.json`, `CLAUDE.md` and `source/`. Run the same command again to update `harness/`: your `harness.json`, `CLAUDE.md` and other MCP servers are kept, but edits made to the harness's own files are overwritten.

```text
<project>\
├── harness.json        # Settings for this report
├── .mcp.json           # Registers powerbi-modeling-mcp in Claude Code
├── CLAUDE.md           # Rules for Claude
├── source\             # .pbix / .pbip files
├── output\             # Generated model JSON, graphs, plans
└── harness\            # This folder, same in every project
```

## `harness.json`

Found from the current folder upwards. Every setting is optional; command-line flags win.

| Setting | Default | Meaning |
| --- | --- | --- |
| `reportName` | `""` | Part of the Power BI Desktop window title. If empty, exactly one report must be open |
| `outputDir` | `"output"` | Where generated files go |
| `measureTable` | `null` | Host table for brand-new origin measures |
| `labelTable` | `null` | Separate table for Label measures |
| `dateColumn` | `null` | e.g. `'Date'[Date]`; detected from the model if `null` |
| `maxDateMeasure` | `null` | Measure with the last data date; required by `--yoy-mode maxdate` |
| `style` | `"modern"` | `modern` or `prefix` |
| `periods` | `[]` | Comparison periods for derived measures. Nothing is assumed: choose them here or with `--periods` |
| `language` | `null` | `vi` or `en`: chart titles and generated card titles. Required for KPI cards |
| `theme` | `null` | Theme file of the project. `null` = keep the theme of the report |
| `themeOverrides` | `null` | JSON with changes that `apply_theme_overrides.py` merges into a theme |
| `designRules` | `null` | The project's own design rules, added to `design/DESIGN_RULES.md` |
| `maxChartsPerPage`, `minTitleWords` | `8`, `4` | Limits of the design checker |
| `autoReload` | `true` | Show changes written by harness scripts in the open Power BI Desktop |
| `autoRefresh` | `false` | Press "Refresh now" after every model reload. Off by default: refresh only when it is needed |
| `refreshButton` | `"Refresh now"` | Text of that button in the language of your Desktop |
| `pageWidth`, `visualGap` | `1920`, `16` | Page width and smallest distance between visuals, in px. The page height is free |
| `headerGap` | `32` | Distance from the title and filters to the first chart or card, in px (rule L8) |
| `companionColumnWidth` | `64` | Width in px of a table column that adds meaning to the measure before it (rule L7) |
| `updateLine` | left, no lines | "Data updated" line of each page (rule D1) |
| `cardPeriods`, `cardColors`, `lowerIsBetter` | `[]`, green/red/gray, `[]` | See [KPI Cards](#kpi-cards) |
| `header`, `fontSizes`, `fontFamily`, `titleFontFamily`, `chartSpace`, `compactCards` | See `scripts/project_config.py` | See [Header, Font Sizes and Visual Sizes](#header-font-sizes-and-visual-sizes) |
| `yoyMode` | `"standard"` | `standard` or `maxdate` |
| `measureTemplates` | `null` | Own copy of `config/measure_templates.json`, for other naming or DAX |
| `factTables` | `[]` | Fact tables not named `fact...` |
| `dynamicMeasureTables` | `[]` | Tables whose measures are all switch/parameter measures |
| `helperMeasures` | `[]` | Technical measures, not KPIs |
| `measureRoles` | `{}` | `{"<measure>": "<role>"}` for measures the graph classifies wrongly. Roles are otherwise read from the formula and format: `origin`, `period_shift`, `diff`, `diff_pct`, `label`, `ratio`, `dynamic`, `helper`, `derived` |

---

## Quick Start

> Run commands from the project folder. Make sure the report named in `harness.json` is open in Power BI Desktop before running live MCP commands.

### 1. List Origin Measures & Coverage Matrix

See every origin measure in the model and which periods and layers (`Diff`, `Diff%`, `Label`) already exist:

```powershell
python harness\scripts\automate_measures.py --list-origins
```

### 2. Preview & Validate Derived Measures + Generate Creation Graph (Safe Dry-Run)

Generates the interactive **Measure Creation Graph** (`output/creation_graph_<origin>.html` & `.mmd`) showing upstream tables/columns, the origin measure, and all planned derived measures in strict topological order (`Step 1` → `Step 4`), and validates every generated DAX expression live via MCP `dax_query_operations(Validate)`:

```powershell
python harness\scripts\automate_measures.py `
  --origin "Measure A" `
  --periods "PY,PM,PD,YoY" `
  --style modern `
  --validate-dax
```

### 3. Apply (Create Measures Atomically in Power BI Desktop via MCP)

Once you've reviewed the creation graph and DAX validation, pass `--apply` to create the measures in Power BI Desktop inside a transaction via `measure_operations(Create)`:

```powershell
python harness\scripts\automate_measures.py `
  --origin "Measure A" `
  --periods "PY,PM,PD,YoY" `
  --style modern `
  --validate-dax `
  --apply
```

> **Important:** After `--apply`, press **Ctrl+S** in Power BI Desktop to save the updated `.pbix` file.

### 4. Supported Options

| Flag | Default | Description |
| --- | --- | --- |
| `--origin` | *(required)* | Exact name of an existing origin measure (or new name when paired with `--origin-dax`) |
| `--origin-dax` | `None` | Create a brand-new origin measure first (Step 0), then derive all variants from it |
| `--periods` | `periods` in `harness.json`; required if empty | Comma-separated: `PY`, `PM`, `PD`, `YoY`, `YoY Full`, `YoY ToDate`, `YTD`, `MTD`, `QTD` |
| `--layers` | `period,diff,diff_pct,label` | Layers to generate (prerequisite layers are auto-included). Also `title`, `color`: see [KPI Cards](#kpi-cards) |
| `--style` | `modern` | `modern` (`Measure A PY`) or `prefix` (`# PY Measure A`) |
| `--pct-mode` | `growth` | `growth` = `DIVIDE(this - vs, ABS(vs))` (recommended) or `ratio` = `DIVIDE(this, vs, 0)` |
| `--yoy-mode` | `standard` | `standard` = `SAMEPERIODLASTYEAR('Date'[Date])` or `maxdate` (only up to the same date last year as `maxDateMeasure`) |
| `--table` | *(auto)* | Host table for created measures (auto-detected from origin measure) |
| `--label-table` | *(same as `--table`)* | Optional separate table for Label measures (e.g. `Label`) |
| `--overwrite` | `False` | Update existing derived measures instead of skipping them |
| `--validate-dax` | `False` | Validate all generated DAX against live Power BI Desktop via MCP |
| `--apply` | `False` | Execute transactional `Create`/`Update` in Power BI Desktop (omit for safe dry-run) |

### Two kinds of year-over-year

| Period | Last year's value | Use it for |
| --- | --- | --- |
| `YoY Full` | The whole selected period | Finished periods, or how much of last year's total has been reached |
| `YoY ToDate` | Only up to the same date as the latest data | Growth while the current period is still running |

Each gets its own value, Diff, Diff % and Label measures, so one report can show both. `YoY ToDate` needs `maxDateMeasure`. It uses the latest date in the whole model, not the last record of the current filter selection: otherwise an item without recent data would be compared with only part of last year.

`YoY` keeps the older single name, calculated according to `yoyMode`.

### 5. Re-extract Model & Rebuild Full Interactive Graph

```powershell
python harness\scripts\extract_model.py --export-tmdl output\tmdl_export
python harness\scripts\build_measure_graph.py --model-json output\semantic_model.json --out-dir output
```

---

## KPI Cards

`build_card.py` creates everything a card needs. For each main measure and each period:

| Group | Layer | Example |
| --- | --- | --- |
| Calculation | `period`, `diff`, `diff_pct` | Last year's value, difference, difference % |
| Display | `title` | `Cùng kỳ đến 11/10/2024:` (one per period, shared by all cards): left side of a row |
| Display | `compare` | `1.2 tỷ`, the compared value: right side of a row |
| Display | `change` | `(+0.2 tỷ \| 17.0% ▲)`, difference and rate: right behind the compared value |
| Display | `label` | `17% ▲`, or `–` when there is nothing to compare with. Text, not used on cards: ask for it with `--layers label` |
| Display | `color` | Good, bad or neutral color, always from the same difference as the label |

How the measures are organized, named and calculated: [`design/MEASURE_RULES.md`](design/MEASURE_RULES.md). `compare` and `change` return **numbers**. Units, sign, rate and arrow come from a dynamic format string (compatibility level 1601 or later), so decimal separators follow the language of the reader. For a measure that is itself a percentage (its format string contains `%`), the difference is in percentage points, e.g. `(+2.5 điểm % | 12.5% ▲)`.

Create the measures in the open report, then save with Ctrl+S (without `--apply` nothing is written):

```powershell
python harness\scripts\build_card.py --origin "Measure A=Label A" --origin "Measure B=Label B" --validate-dax --apply
```

Then add the card to a page. This needs a `.pbip` project whose report is in PBIR format. If the report is open in Power BI Desktop, the card appears there right away:

```powershell
python harness\scripts\build_card.py --origin "Measure A=Label A" --origin "Measure B=Label B" --model output\semantic_model.json --report "source\<report>.Report" --page "<page>"
```

`output\semantic_model.json` is refreshed at the start of every run against Power BI Desktop, so run `extract_model.py` after `--apply`. Set the place with `--x --y --width --height`. Running again for the same measures updates the card and keeps its place.

Settings in `harness.json`: `cardPeriods` (periods on the card), `cardColors` (`good`, `bad`, `neutral`), and `lowerIsBetter` (measures where an increase is bad).

---

## Header, Font Sizes and Visual Sizes

`sync_layout.py` gives every page of a `.pbip` report (PBIR format) one font size per kind of text, little empty space inside charts, tables and cards, the same rounded corners (rule L12), and equal sizes for visuals whose edges almost line up. Keep a copy or a commit first. If the report is open in Power BI Desktop, save it before running with `--apply`; the changes then appear there right away.

```powershell
python harness\scripts\sync_layout.py "source\<report>.Report"          # list the changes
python harness\scripts\sync_layout.py "source\<report>.Report" --apply  # write them
```

| Flag | Description |
| --- | --- |
| `--page "<page>"` | Only this page |
| `--snap <px>` | Align edges up to this far apart (default 4) |

`header_rows.py` gives every page the same header in two rows (rules L9 to L11, L13 and L15): logo, page title and page navigation (right corner) in the first; button filters, dropdowns and date filters (right corner) in the second. Every set of buttons shows its name above it (the title of the visual, or else its column name) and stands apart from the next set. Labels and boxes of all filters line up, and the empty space Power BI leaves around them is taken away (`header.filterInset`, in px). A click on a button filters by that button. With `header.selectAllButton` set to a text such as `"All"`, all buttons look selected while nothing is filtered: a click then takes that button out, and the extra button with that text switches all of them off and on. Missing titles are created; a missing logo or page navigation is copied from another page. All content moves down together and the page grows by the same distance. Set `dateColumn` so that every filter on the date table counts as a date filter. If the logo picture has empty margins, move it with `header.logoOffset` (`{"x": -4, "y": -1}`), then check a screenshot.

```powershell
python harness\scripts\header_rows.py "source\<report>.Report"          # preview
python harness\scripts\header_rows.py "source\<report>.Report" --apply
```

`--page "<page>"` limits it to one page. `--add-filters` also creates the filters of `header.filters` on pages that lack them; they are synced with the other pages, so the numbers on that page can change. Pages narrower than 800 px and hidden pages get no header.

`update_line.py` puts a line such as "Latest data: 12/24/2026 (2 days ago)" on the left of every page with data, in the middle of the gap between the filters and the first chart (rule D1). Run `header_rows.py` first. Declare the date columns of each source in `harness.json`; with several, the oldest last day is shown.

```json
"updateLine": {
  "corner": "left", "width": 320,
  "lines": [
    {"measure": "<Table>.<Measure>", "dates": ["<Table>[<Date column>]"]},
    {"measure": "<Table>.<Measure B>", "dates": ["<Table B>[<Date column>]"], "pages": ["<page>"]}
  ]
}
```

```powershell
python harness\scripts\update_line.py "source\<report>.Report"             # preview
python harness\scripts\update_line.py "source\<report>.Report" --measures  # create the measures, then save and run extract_model.py
python harness\scripts\update_line.py "source\<report>.Report" --apply     # add the line to the pages
```

`header_gap.py` keeps the title and filters clearly apart from the content (rule L8). `header_rows.py` already does this; use this script when only the gap has to change.

```powershell
python harness\scripts\header_gap.py "source\<report>.Report"          # preview
python harness\scripts\header_gap.py "source\<report>.Report" --apply
```

`fit_tables.py` keeps tables and matrices free of a horizontal scroll bar (rule L14). If the columns need more room than the frame has, it sets widths that add up to the frame and lets the headers wrap; tables that fit stay as they are. Widths are estimated, so check a screenshot. A matrix with a field across its columns is only reported.

```powershell
python harness\scripts\fit_tables.py "source\<report>.Report"          # preview
python harness\scripts\fit_tables.py "source\<report>.Report" --apply
```

`pair_columns.py` handles tables and matrices (rule L7). A percentage calculated only from the measure right before it, such as its share of the total or its change, becomes narrow and left-aligned next to that measure, and shares its background color scale. It reads `output/semantic_model.json`, so run `extract_model.py` first.

```powershell
python harness\scripts\pair_columns.py "source\<report>.Report"          # list the columns
python harness\scripts\pair_columns.py "source\<report>.Report" --apply  # write them
```

```json
"header": {
  "x": 24, "y": 12, "height": 52, "filterHeight": 64, "buttonHeight": 92, "navigationTabWidth": 140,
  "logo": {"path": "assets/logo.png", "width": 126, "height": 49},
  "updateMeasures": ["<Table>.<Measure>"],
  "filters": [{"field": "<Table>.<Column>", "label": "<label>"}]
},
"fontSizes": {"chartTitle": 14, "cardValue": 24},
"chartSpace": {"barGap": null},
"titleFontFamily": "<font for titles and labels>",
"fontFamily": "<font for numbers and everything else>"
```

Subtitles of charts are turned off; `"chartSubtitles": true` keeps them. Corners follow the theme: `cornerRadius` has `panel` (charts, tables, cards; default `"theme"`), `control` (buttons, page navigation) and `input` (dropdowns); the last two default to `"auto"`, 60% and 40% of the panel. Give a number to set px yourself. `null` in `fontSizes`, `chartSpace` or `cornerRadius` leaves that property alone; `"compactCards": false` leaves cards alone.

Leave `logo` out when a page already has one, or when the page background contains it. All settings and defaults are in `scripts/project_config.py`.

---

## Report Design Rules

[`design/DESIGN_RULES.md`](design/DESIGN_RULES.md) covers how to present: theme, chart titles, layout and chart choice. Add the project's own rules in the file named by `designRules`; they win. The checker compares the fonts and sizes a visual really shows, including those from the theme, with these settings. Check a `.pbix` or a PBIR `.Report` folder against it (Python only, Power BI Desktop not needed):

```powershell
python harness\scripts\check_report_design.py "source\<report>.pbix"
```

---

## Model Checks and Measure Dictionary

These read a `.pbix` directly, without Power BI Desktop and on any platform. They never change the report.

```powershell
python harness\scripts\check_model.py "source\<report A>.pbix" "source\<report B>.pbix"
```

| Code | Finds |
| --- | --- |
| M1 | Visuals or filters that refer to a measure the model no longer has |
| M2 | Measures with identical formulas |
| M3 | `/` instead of `DIVIDE` |
| M4 | Variables declared but never used |
| M5, M6 | Year-over-year by subtracting 365 days, or calculated two different ways |
| M7 | Measures that nothing in this report uses. Other reports and Excel files are not seen: review before deleting |
| M8 | Measures without a description |
| M9, M10 | Auto date/time tables; bidirectional or many-to-many relationships |
| M11 | A date table with a fixed end date that has passed |
| K1 | Card labels not calculated from the main measure and the compared value of their row |
| K2 | Label colors taken from something other than that difference |
| K3 | Change in % that is not divided by the compared value |
| K4 | A compared value that belongs to another measure |
| K5 | A main measure that depends on the label, color or text of its own row |
| K6–K9 | Numbers, arrows, colors or blanks of a row that contradict the main measure (K9, a reminder: two periods with the same compared value). Needs the report open in Power BI Desktop: `python harness\scripts\check_card_values.py <Name.Report>`. `build_card.py --report` runs it by itself |
| C1 | With two or more models: same measure name, different formula |

`LỖI` makes the exit code 1; `NHẮC` needs a look. `--all` lists every item.

```powershell
python harness\scripts\document_measures.py "source\<report>.pbix"
```

writes `output/measure_dictionary_<report>.md`: description, pages that use it, dependencies and DAX for each measure.

For a `.pbip` project, extract the model first, then name the report folder:

```powershell
python harness\scripts\extract_model.py --tmdl-folder "source\<report>.SemanticModel\definition"
python harness\scripts\check_model.py output\semantic_model.json --report "source\<report>.Report"
```

To get `semantic_model.json` from a `.pbix` without Power BI Desktop:

```powershell
python harness\scripts\extract_model.py --pbix "source\<report>.pbix"
```

---

## Auto-Reload Power BI Desktop (No "Apply external changes" Click)

| How the change is made | What Desktop does |
| --- | --- |
| Live MCP connection (`automate_measures.py --apply`, or the MCP server in `readwrite` mode) | Updates the open model directly; no files change on disk, so nothing to apply. Save with Ctrl+S. |
| Editing PBIP files on disk (`.Report`, `.SemanticModel`) | Shows the external-changes banner. The harness reloads for you, see below. |

`sync_layout.py --apply`, `header_rows.py --apply` and `build_card.py --report` apply their changes to the open report themselves. Set `autoReload` to `false` in `harness.json` to turn this off. For edits made any other way, use [`scripts/desktop_bridge.py`](scripts/desktop_bridge.py):

```powershell
python harness\scripts\desktop_bridge.py status                                    # open reports, and whether they have unsaved changes
python harness\scripts\desktop_bridge.py reload "source\<report>.Report"           # apply what is on disk now
python harness\scripts\desktop_bridge.py refresh "source\<report>.Report"          # only when needed: press "Refresh now" if Desktop shows it, and wait
python harness\scripts\desktop_bridge.py watch "source\<report>.Report"            # apply every later edit, until Ctrl+C
python harness\scripts\desktop_bridge.py screenshot "source\<report>.Report" output\pages  # save each page as an image
```

It needs Windows, Python, a Power BI Desktop version with Desktop Bridge, and a report saved as `.pbip` (**File > Save as**); `.pbix` files are not supported. Nothing has to be installed.

- A reload discards unsaved changes in Desktop, so nothing is reloaded while Desktop reports any. Measures created over a live connection count until you press Ctrl+S.
- Some Desktop builds (2.157.627.0, for example) always report unsaved changes. Add `--discard-unsaved` there, and only when all edits are made on disk.
- Files with invalid JSON are not reloaded until fixed.
- `screenshot` needs the Desktop window open, not minimized. Other windows may cover it. On a page taller than the window it shows only the top part.
- After editing `.SemanticModel` files, add `--model` to `reload`. `watch` does this by itself.
- No script refreshes data by itself. A "Refresh now" bar is no reason to refresh: do it (`refresh`) only when the newest data is needed, or after changing a calculated column, a calculated table or a source query, because those values are old until then. Layout, format and measure changes need no refresh. The mouse and the focus stay where they are; save with Ctrl+S afterwards. `autoRefresh: true` refreshes after every model reload.

[`tools/pbi-auto-reload`](tools/pbi-auto-reload) is the earlier watcher, built on Microsoft's `@microsoft/powerbi-desktop-bridge-cli`. It does the same as `watch` but needs Node.js 20+.

---

## Using `powerbi-modeling-mcp` Directly from an AI Agent

### Claude Code

`.mcp.json` registers the server for this project. Open the project in Claude Code, approve `powerbi-modeling-mcp` when asked, and check it with `/mcp`.

[`scripts/pbi_mcp_launcher.py`](scripts/pbi_mcp_launcher.py) starts the server (`python` must be on `PATH`):

| Platform | Server | Can open |
| --- | --- | --- |
| Windows | Bundled `.exe` | Power BI Desktop (live), TMDL folders |
| Linux / cloud | npm package, same version, via `npx` (needs Node.js) | TMDL folders such as an exported `output/tmdl_export` |

The server starts **read-only**. To let the agent create or change measures, set `PBI_MCP_MODE` before starting Claude Code:

```powershell
$env:PBI_MCP_MODE = "readwrite"
claude
```

`.mcp.json` passes `--accepteula`, which accepts Microsoft's license terms for the server.

### Other MCP clients (`mcp_config.json`)

If you also want your IDE / AI agent to call `powerbi-modeling-mcp` tools directly as a native MCP server:

```json
{
  "mcpServers": {
    "powerbi-modeling-mcp": {
      "command": "D:\\Project\\<project>\\harness\\tools\\powerbi-modeling-mcp\\powerbi-modeling-mcp.exe",
      "args": [
        "--start",
        "--readonly",
        "--accepteula"
      ]
    }
  }
}
```
