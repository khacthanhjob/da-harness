# Power BI Semantic Model Graph & Measure Automation (`da-harness`)

Powered by **[microsoft/powerbi-modeling-mcp](https://github.com/microsoft/powerbi-modeling-mcp)** (`v1.0.1`, Windows x64), connected to [`source/Báo cáo bán hàng.pbix`](source/Báo%20cáo%20bán%20hàng.pbix).

## Project Structure

```text
d:\Project\da-harness\
├── .mcp.json                               # Registers powerbi-modeling-mcp in Claude Code
├── source\
│   └── Báo cáo bán hàng.pbix               # Source Power BI report
├── tools\
│   ├── powerbi-modeling-mcp\
│   │   └── powerbi-modeling-mcp.exe        # Microsoft Power BI Modeling MCP v1.0.1 (win-x64)
│   └── pbi-auto-reload\                    # Reloads Desktop when PBIP files change on disk
├── config\
│   └── measure_templates.json              # Customizable DAX & naming templates (modern / prefix)
├── design\
│   ├── DESIGN_RULES.md                     # Report design rules: titles, layout, chart choice
│   └── themes\                             # Report theme (thanh-theme.json, to be added)
├── scripts\
│   ├── check_report_design.py              # Checks a report against the design rules (read-only)
│   ├── pbi_mcp_launcher.py                # Starts the MCP server for .mcp.json (Windows / Linux)
│   ├── pbi_mcp_client.py                   # Stdio JSON-RPC 2.0 client for powerbi-modeling-mcp.exe
│   ├── extract_model.py                    # Extracts live semantic model metadata + TMDL export
│   ├── build_measure_graph.py              # Builds full semantic model & measure dependency graph
│   └── automate_measures.py                # Graph-driven measure automation CLI (dry-run / validate / apply)
└── output\
    ├── semantic_model.json                 # Full extracted model metadata (26 tables, 151 measures, 18 rels)
    ├── tmdl_export\                        # Exported TMDL snapshot (31 files)
    ├── measure_dependency_graph.html       # Interactive full semantic model & measure lineage explorer
    ├── measure_graph.json / .mmd           # Graph JSON & Mermaid measure lineage diagram
    ├── model_erd.mmd                       # Mermaid semantic model ERD
    └── creation_graph_<origin>.html / .mmd # Focused Measure Creation Graph per origin measure
```

---

## Quick Start

> Make sure **`Báo cáo bán hàng.pbix`** is open in Power BI Desktop before running live MCP commands.

### 1. List Origin Measures & Coverage Matrix

See every origin measure in `Báo cáo bán hàng.pbix` and which derived layers (`PY`, `PM`, `PD`, `YoY`, `Diff`, `Diff%`, `Label`) already exist:

```powershell
python scripts\automate_measures.py --list-origins
```

### 2. Preview & Validate Derived Measures + Generate Creation Graph (Safe Dry-Run)

Generates the interactive **Measure Creation Graph** (`output/creation_graph_<origin>.html` & `.mmd`) showing upstream tables/columns, the origin measure, and all planned derived measures in strict topological order (`Step 1` → `Step 4`), and validates every generated DAX expression live via MCP `dax_query_operations(Validate)`:

```powershell
python scripts\automate_measures.py `
  --origin "# Average Order Value" `
  --periods "PY,PM,PD,YoY" `
  --style modern `
  --validate-dax
```

### 3. Apply (Create Measures Atomically in Power BI Desktop via MCP)

Once you've reviewed the creation graph and DAX validation, pass `--apply` to create the measures in Power BI Desktop inside a transaction via `measure_operations(Create)`:

```powershell
python scripts\automate_measures.py `
  --origin "# Average Order Value" `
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
| `--periods` | `PY,PM,PD,YoY` | Comma-separated periods: `PY`, `PM`, `PD`, `YoY`, `YTD`, `MTD`, `QTD` |
| `--layers` | `period,diff,diff_pct,label` | Layers to generate (prerequisite layers are auto-included) |
| `--style` | `modern` | `modern` (`Sum Lost Revenue (Churned)` 16-measure pattern) or `prefix` (`# PY ...` legacy pattern) |
| `--pct-mode` | `growth` | `growth` = `DIVIDE(this - vs, vs, 0)` (recommended) or `ratio` = `DIVIDE(this, vs, 0)` |
| `--yoy-mode` | `standard` | `standard` = `SAMEPERIODLASTYEAR('Date'[Date])` or `maxdate` (`[# MaxDate] - 365` filter) |
| `--table` | *(auto)* | Host table for created measures (auto-detected from origin measure) |
| `--label-table` | *(same as `--table`)* | Optional separate table for Label measures (e.g. `Label`) |
| `--overwrite` | `False` | Update existing derived measures instead of skipping them |
| `--validate-dax` | `False` | Validate all generated DAX against live Power BI Desktop via MCP |
| `--apply` | `False` | Execute transactional `Create`/`Update` in Power BI Desktop (omit for safe dry-run) |

### 5. Re-extract Model & Rebuild Full Interactive Graph

```powershell
python scripts\extract_model.py --instance "Báo cáo bán hàng" --export-tmdl output\tmdl_export
python scripts\build_measure_graph.py --model-json output\semantic_model.json --out-dir output
```

---

## Report Design Rules

[`design/DESIGN_RULES.md`](design/DESIGN_RULES.md) covers theme, chart titles, layout and chart choice. Check a `.pbix` or a PBIR `.Report` folder against it (Python only, Power BI Desktop not needed):

```powershell
python scripts\check_report_design.py "source\Báo cáo bán hàng.pbix"
```

---

## Auto-Reload Power BI Desktop (No "Apply external changes" Click)

| How the change is made | What Desktop does |
| --- | --- |
| Live MCP connection (`automate_measures.py --apply`, or the MCP server in `readwrite` mode) | Updates the open model directly; no files change on disk, so nothing to apply. Save with Ctrl+S. |
| Editing PBIP files on disk (`.Report`, `.SemanticModel`) | Shows the external-changes banner. The watcher below reloads for you. |

[`tools/pbi-auto-reload`](tools/pbi-auto-reload) uses Microsoft's `@microsoft/powerbi-desktop-bridge-cli`. It needs Windows, Node.js 20+, a Power BI Desktop version with Desktop Bridge, and a report saved as `.pbip` (**File > Save as**); `.pbix` files are not supported.

Install once, open the `.pbip` in Power BI Desktop, then start the watcher **before** editing files:

```powershell
npm install --prefix tools\pbi-auto-reload
node tools\pbi-auto-reload\index.js "D:\path\to\Sales.Report"
```

- A reload discards unsaved changes in Desktop, so the watcher does not reload while Desktop reports any. Measures created over a live connection count until you press Ctrl+S.
- Some Desktop builds (2.157.627.0, for example) always report unsaved changes. Add `--discard-unsaved` there, and only when all edits are made on disk.
- Files with invalid JSON are not reloaded until fixed.

---

## Using `powerbi-modeling-mcp` Directly from an AI Agent

### Claude Code

[`.mcp.json`](.mcp.json) registers the server for this project. Open the project in Claude Code, approve `powerbi-modeling-mcp` when asked, and check it with `/mcp`.

[`scripts/pbi_mcp_launcher.py`](scripts/pbi_mcp_launcher.py) starts the server (`python` must be on `PATH`):

| Platform | Server | Can open |
| --- | --- | --- |
| Windows | Bundled `.exe` | Power BI Desktop (live), TMDL folders |
| Linux / cloud | npm package, same version, via `npx` (needs Node.js) | TMDL folders such as `output/tmdl_export` |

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
      "command": "D:\\Project\\da-harness\\tools\\powerbi-modeling-mcp\\powerbi-modeling-mcp.exe",
      "args": [
        "--start",
        "--readonly",
        "--accepteula"
      ]
    }
  }
}
```
