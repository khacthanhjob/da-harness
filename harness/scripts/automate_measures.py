"""
Graph-Driven Measure Automation Script for Power BI (via Power BI Modeling MCP Server).

Given an origin measure in the semantic model (or a brand-new origin measure definition):
  1. Connects to Power BI Desktop (or TMDL folder / cached semantic_model.json) via powerbi-modeling-mcp.exe
  2. Reads the live semantic model metadata (tables, columns, measures, relationships, Date table)
  3. Builds the dependency-ordered Creation Plan (Origin -> Period Shift -> Diff -> Diff % -> Label)
  4. Generates a focused Measure Creation Graph (Interactive HTML + Mermaid .mmd + JSON) showing:
       - Upstream table/column/measure dependencies
       - Existing vs NEW/UPDATE measures with topological creation steps (Step 1..4)
  5. Optionally validates every generated DAX expression against the live model via `dax_query_operations(Validate)`
  6. When `--apply` is passed, creates/updates the measures atomically in Power BI Desktop
     using `measure_operations(Create/Update)` with transaction support!

Default mode is SAFE DRY-RUN (readonly) so you always see the graph & DAX preview before modifying the PBIX.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
from rich.console import Console
from rich.table import Table

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from build_measure_graph import (  # noqa: E402
    build_graph_from_model,
    detect_date_table,
    export_mermaid_measures,
    extract_focused_subgraph,
    generate_interactive_html,
    graph_to_json_dict,
)
from extract_model import connect_to_model, extract_full_model  # noqa: E402
from pbi_mcp_client import PowerBIMCPClient  # noqa: E402
from project_config import DEFAULTS, ConfigError, ProjectConfig, load_config  # noqa: E402

console = Console()


def load_templates(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def clean_measure_base_name(name: str) -> str:
    """Strip leading '#' and extra spaces for prefix-style naming (e.g. '# Measure A' -> 'Measure A')."""
    return re.sub(r"^\s*#\s*", "", name).strip()


def expand_required_layers(requested_layers: List[str], style_cfg: Dict[str, Any]) -> List[str]:
    """Ensure prerequisite layers (e.g. period & diff before label) are included in topological order."""
    layer_defs = style_cfg["layers"]
    required: Set[str] = set()

    def add_with_deps(layer_name: str) -> None:
        if layer_name == "origin" or layer_name in required:
            return
        if layer_name not in layer_defs:
            raise ValueError(
                f"Unknown layer '{layer_name}'. Valid layers: {list(layer_defs.keys())}"
            )
        for dep in layer_defs[layer_name].get("dependsOn", []):
            add_with_deps(dep)
        required.add(layer_name)

    for l in requested_layers:
        add_with_deps(l)

    return sorted(required, key=lambda k: layer_defs[k]["step"])


def generate_measure_plan(
    model_data: Dict[str, Any],
    origin_name: str,
    templates: Dict[str, Any],
    periods: List[str],
    layers: List[str],
    style: str = "modern",
    target_table: Optional[str] = None,
    label_table: Optional[str] = None,
    date_col: Optional[str] = None,
    format_string: Optional[str] = None,
    pct_mode: str = "growth",
    yoy_mode: str = "standard",
    overwrite: bool = False,
    origin_dax: Optional[str] = None,
    origin_folder: Optional[str] = None,
    max_date_measure: Optional[str] = None,
    new_origin_table: Optional[str] = None,
    colors: Optional[Dict[str, str]] = None,
    lower_is_better: Set[str] = frozenset(),
    language: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build the complete dependency-ordered plan of measures to create/update from an origin measure.
    """
    if not periods:
        raise ValueError(
            "No comparison period chosen: list them in harness.json (periods, or cardPeriods for cards) or pass "
            f"--periods. Valid periods: {', '.join(templates['periods'])}"
        )
    measures = model_data.get("measures", [])
    existing_map = {
        m["name"].lower(): m for m in measures if isinstance(m, dict) and m.get("name")
    }

    origin_existing = existing_map.get(origin_name.lower())
    planned: List[Dict[str, Any]] = []

    if origin_existing is None:
        if not origin_dax:
            similar = [
                m["name"]
                for m in measures
                if isinstance(m, dict)
                and origin_name.lower() in m.get("name", "").lower()
            ][:10]
            raise ValueError(
                f"Origin measure '{origin_name}' was not found in the semantic model. "
                f"Pass --origin-dax to create it first, or pick an existing measure. "
                f"Similar matches: {similar}"
            )
        resolved_table = target_table or new_origin_table
        if not resolved_table:
            raise ValueError("Set measureTable in harness.json or pass --table to create a new origin measure.")
        resolved_fmt = format_string if format_string is not None else "#,0.00"
        origin_def = {
            "tableName": resolved_table,
            "name": origin_name,
            "expression": origin_dax,
            "displayFolder": origin_folder or "",
            "formatString": resolved_fmt,
            "description": f"Origin measure created via automation.",
            "role": "origin",
            "creationStep": 0,
            "status": "new",
            "action": "create",
            "dependsOnMeasures": [],
        }
        planned.append(origin_def)
        canonical_origin = origin_name
    else:
        canonical_origin = origin_existing["name"]
        resolved_table = target_table or origin_existing["tableName"]
        resolved_fmt = (
            format_string
            if format_string is not None
            else (origin_existing.get("formatString") or "#,0.00")
        )

    if not date_col:
        detected = detect_date_table(
            model_data.get("tables", []), model_data.get("columns", [])
        )
        date_col = detected.get("daxRef") or templates.get("defaultDateColumn", "'Date'[Date]")

    style_cfg = templates["styles"].get(style)
    if not style_cfg:
        raise ValueError(
            f"Unknown style '{style}'. Valid styles: {list(templates['styles'].keys())}"
        )

    ordered_layers = expand_required_layers(layers, style_cfg)
    period_defs = templates["periods"]
    colors = {**DEFAULTS["cardColors"], **(colors or {})}
    up, down = ("bad", "good") if canonical_origin.lower() in lower_is_better else ("good", "bad")
    clean_base = clean_measure_base_name(canonical_origin)
    # A change of a percentage is shown in percentage points, see design/MEASURE_RULES.md.
    in_points = "%" in resolved_fmt
    point_unit = templates.get("pointUnits", {}).get(language, " pp")

    number_format = templates.get("numberFormats", {}).get(language, 'VAR number = "#,0.##"')

    # Generate derived measures per period in strict topological order (layer 1 -> 4)
    for period in periods:
        if period not in period_defs:
            raise ValueError(
                f"Unknown period '{period}'. Valid periods: {list(period_defs.keys())}"
            )
        p_cfg = period_defs[period]
        ctx: Dict[str, str] = {
            "origin": canonical_origin,
            "base": canonical_origin,
            "clean_base": clean_base,
            "period": period,
            "date_col": date_col,
            "origin_format": resolved_fmt,
            "max_date_measure": max_date_measure or "",
            "up_color": colors[up],
            "down_color": colors[down],
            "neutral_color": colors["neutral"],
            "point_unit": point_unit,
            # DAX that sets `number` to a format string for `amount`: the measure itself stays a number.
            "number_format": number_format,
            # Percentage points have to be text inside the format string, in the notation of the reader.
            "change_number": 'VAR number = """" & FORMAT(ABS(amount) * 100, "#,0.0", USERCULTURE()) & '
                             f'"{point_unit}"""' if in_points else number_format,
        }

        layer_measure_names: Dict[str, str] = {"origin": canonical_origin}

        for layer_key in ordered_layers:
            l_cfg = style_cfg["layers"][layer_key]
            points_label = layer_key == "label" and in_points and "daxTemplatePoints" in l_cfg
            if layer_key == "diff_pct" and in_points and "diff_pct" not in layers:
                continue  # only needed by a label in percent
            m_name = l_cfg["namePattern"].format(**ctx)
            layer_measure_names[layer_key] = m_name
            ctx[f"{layer_key}_measure"] = m_name

            # Choose DAX template
            if layer_key == "title":
                titles = p_cfg["titleTemplates"]
                if language not in titles:
                    raise ValueError(f"Set language in harness.json for card titles. Available: {', '.join(titles)}")
                dax = titles[language].format(**ctx)
            elif layer_key == "period":
                if period == "YoY" and yoy_mode == "maxdate" and p_cfg.get("daxTemplateMaxDate"):
                    template = p_cfg["daxTemplateMaxDate"]
                else:
                    template = p_cfg["daxTemplate"]
                if "{max_date_measure}" in template and not max_date_measure:
                    raise ValueError(f"Set maxDateMeasure in harness.json to create period '{period}' up to a date.")
                dax = template.format(**ctx)
            elif layer_key == "diff_pct":
                tpl_key = "daxTemplateRatio" if pct_mode == "ratio" else "daxTemplateGrowth"
                dax = l_cfg[tpl_key].format(**ctx)
            else:
                dax = l_cfg["daxTemplatePoints" if points_label else "daxTemplate"].format(**ctx)

            folder = l_cfg["displayFolderPattern"].format(**ctx)
            fmt = l_cfg.get("formatString", "").format(**ctx)
            fmt_expression = l_cfg.get("formatExpression", "").format(**ctx)
            if layer_key == "compare" and in_points:
                fmt_expression = ""  # a percentage needs no unit
            host_table = (
                label_table
                if (layer_key in ("label", "title", "compare", "change", "color") and label_table)
                else resolved_table
            )

            existing = existing_map.get(m_name.lower())
            if existing:
                action = "update" if overwrite else "skip"
                status = "update" if overwrite else "existing"
            else:
                action = "create"
                status = "new"

            deps = [
                layer_measure_names[d]
                for d in l_cfg.get("dependsOn", [])
                if d in layer_measure_names and not (points_label and d == "diff_pct")
            ]

            planned.append(
                {
                    "tableName": host_table,
                    "name": m_name,
                    "expression": dax,
                    "displayFolder": folder,
                    "formatString": "" if fmt_expression else fmt,
                    "formatStringExpression": fmt_expression,
                    "description": f"Auto-generated {layer_key} ({period})"
                    + ("." if layer_key == "title" else f" from [{canonical_origin}]."),
                    "role": l_cfg.get("role", layer_key),
                    "period": period,
                    "layerKey": layer_key,
                    "creationStep": l_cfg["step"],
                    "status": status,
                    "action": action,
                    "dependsOnMeasures": deps,
                }
            )

    # Sort globally by creationStep (topological order: step 0 -> 1 -> 2 -> 3 -> 4)
    planned.sort(key=lambda x: (x["creationStep"], x.get("period", ""), x["name"]))

    return {
        "originMeasure": canonical_origin,
        "targetTable": resolved_table,
        "dateColumn": date_col,
        "style": style,
        "periods": periods,
        "layers": ordered_layers,
        "pctMode": pct_mode,
        "yoyMode": yoy_mode,
        "summary": {
            "totalPlanned": len(planned),
            "toCreate": sum(1 for m in planned if m["action"] == "create"),
            "toUpdate": sum(1 for m in planned if m["action"] == "update"),
            "toSkipExisting": sum(1 for m in planned if m["action"] == "skip"),
        },
        "measures": planned,
    }


def validate_plan_dax_via_mcp(
    client: PowerBIMCPClient, plan: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Validate all planned measure DAX expressions against the live semantic model
    using a single DEFINE MEASURE ... EVALUATE ROW(...) query via `dax_query_operations(Validate)`.
    """
    to_check = [m for m in plan["measures"] if m["action"] in ("create", "update")]
    if not to_check:
        return {"valid": True, "message": "No new/updated measures to validate."}

    define_lines = ["DEFINE"]
    row_pairs = []
    for m in to_check:
        tbl = m["tableName"].replace("'", "''")
        mname = m["name"]
        expr = m["expression"]
        define_lines.append(f"  MEASURE '{tbl}'[{mname}] = {expr}")
        safe_col = mname.replace('"', '""')
        row_pairs.append(f'    "{safe_col}", [{mname}]')
        if m.get("formatStringExpression"):
            row_pairs.append(f'    "{safe_col} (format)", ({m["formatStringExpression"]})')

    dax_query = (
        "\n".join(define_lines)
        + "\nEVALUATE\n  ROW(\n"
        + ",\n".join(row_pairs)
        + "\n  )"
    )
    res = client.call_tool(
        "dax_query_operations",
        {"request": {"operation": "Validate", "query": dax_query}},
    )
    return {"query": dax_query, "validationResult": res}


def apply_plan_via_mcp(
    client: PowerBIMCPClient, plan: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute measure creation and updates in strict topological order (by creationStep)
    using `measure_operations` with `useTransaction: true`.
    """
    to_create = [m for m in plan["measures"] if m["action"] == "create"]
    to_update = [m for m in plan["measures"] if m["action"] == "update"]

    results: Dict[str, Any] = {"created": [], "updated": []}

    def to_mcp_def(m: Dict[str, Any]) -> Dict[str, Any]:
        obj: Dict[str, Any] = {
            "tableName": m["tableName"],
            "name": m["name"],
            "expression": m["expression"],
            "displayFolder": m.get("displayFolder", ""),
            "description": m.get("description", ""),
        }
        if m.get("formatStringExpression"):
            obj["formatStringExpression"] = m["formatStringExpression"]
        elif m.get("formatString"):
            obj["formatString"] = m["formatString"]
        return obj

    # Create step by step in topological order so dependent measures always resolve cleanly
    if to_create:
        steps = sorted({m["creationStep"] for m in to_create})
        for step in steps:
            batch = [to_mcp_def(m) for m in to_create if m["creationStep"] == step]
            resp = client.call_tool(
                "measure_operations",
                {
                    "request": {
                        "operation": "Create",
                        "definitions": batch,
                        "options": {"useTransaction": True, "continueOnError": False},
                    }
                },
            )
            results["created"].append({"step": step, "count": len(batch), "response": resp})

    if to_update:
        batch = [to_mcp_def(m) for m in to_update]
        resp = client.call_tool(
            "measure_operations",
            {
                "request": {
                    "operation": "Update",
                    "definitions": batch,
                    "options": {"useTransaction": True, "continueOnError": False},
                }
            },
        )
        results["updated"].append({"count": len(batch), "response": resp})

    return results


def export_creation_graph(
    model_data: Dict[str, Any],
    plan: Dict[str, Any],
    out_dir: Path,
    config: ProjectConfig,
) -> Dict[str, str]:
    """
    Build and save the Measure Creation Graph (JSON + Mermaid + Interactive HTML)
    highlighting existing upstream/downstream nodes vs planned NEW/UPDATE nodes.
    """
    planned_only = [m for m in plan["measures"] if m["action"] in ("create", "update")]
    G_full, analysis = build_graph_from_model(model_data, planned_measures=planned_only, config=config)
    origin_name = plan["originMeasure"]
    G_focus = extract_focused_subgraph(G_full, origin_name)

    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", origin_name).strip("_") or "origin"
    out_dir.mkdir(parents=True, exist_ok=True)

    plan_json_path = out_dir / f"plan_{safe_slug}.json"
    graph_mmd_path = out_dir / f"creation_graph_{safe_slug}.mmd"
    graph_html_path = out_dir / f"creation_graph_{safe_slug}.html"

    plan_json_path.write_text(
        json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    graph_mmd_path.write_text(
        export_mermaid_measures(G_focus, title=f"Creation Graph: {origin_name}"),
        encoding="utf-8",
    )

    # Recompute focus analysis counts for display
    focus_measures = [n for n, d in G_focus.nodes(data=True) if d.get("nodeType") == "measure"]
    focus_sub = G_focus.subgraph(focus_measures)
    focus_analysis = dict(analysis)
    focus_analysis["totalTables"] = len([n for n, d in G_focus.nodes(data=True) if d.get("nodeType") == "table"])
    focus_analysis["totalMeasures"] = len(focus_measures)
    focus_analysis["totalMeasureEdges"] = len(focus_sub.edges())
    focus_analysis["maxMeasureDepth"] = max(
        (G_focus.nodes[n].get("layer", 0) for n in focus_measures), default=0
    )

    payload = graph_to_json_dict(G_focus, focus_analysis)
    generate_interactive_html(
        payload,
        graph_html_path,
        title=f"Measure Creation Graph — {origin_name} ({plan['summary']['toCreate']} NEW)",
        focus_origin=origin_name,
    )

    return {
        "planJson": str(plan_json_path),
        "mermaidGraph": str(graph_mmd_path),
        "interactiveHtml": str(graph_html_path),
    }


def print_origin_catalog(model_data: Dict[str, Any], config: ProjectConfig) -> None:
    _, analysis = build_graph_from_model(model_data, config=config)
    tbl = Table(title=" — ".join(filter(None, ["Origin Measures Coverage Matrix", config["reportName"]])))
    tbl.add_column("Table", style="cyan")
    tbl.add_column("Origin Measure", style="bold white")
    tbl.add_column("Folder", style="dim")
    tbl.add_column("Downstream", justify="right")
    checks = list(analysis["originCoverage"][0]["coverage"]) if analysis["originCoverage"] else []
    for col in checks:
        tbl.add_column(col, justify="center")

    for row in analysis["originCoverage"]:
        cov = row["coverage"]
        mark = lambda b: "[green]✓[/green]" if b else "[dim]·[/dim]"
        tbl.add_row(
            row["tableName"],
            row["name"],
            row["displayFolder"] or "-",
            str(row["downstreamCount"]),
            *(mark(cov[col]) for col in checks),
        )
    console.print(tbl)


def print_plan_summary(plan: Dict[str, Any]) -> None:
    tbl = Table(
        title=f"Measure Automation Plan — Origin: {plan['originMeasure']} (Style: {plan['style']})"
    )
    tbl.add_column("Step", justify="center", style="cyan")
    tbl.add_column("Action", justify="center")
    tbl.add_column("Table", style="dim")
    tbl.add_column("Measure Name", style="bold white")
    tbl.add_column("Display Folder", style="magenta")
    tbl.add_column("Format", style="yellow")
    tbl.add_column("Depends On", style="dim")

    for m in plan["measures"]:
        act = m["action"]
        act_str = (
            "[bold green]CREATE[/bold green]"
            if act == "create"
            else ("[bold yellow]UPDATE[/bold yellow]" if act == "update" else "[dim]SKIP (exists)[/dim]")
        )
        tbl.add_row(
            str(m["creationStep"]),
            act_str,
            m["tableName"],
            m["name"],
            m.get("displayFolder", "-"),
            m.get("formatString", "") or "(default)",
            ", ".join(m.get("dependsOnMeasures", [])),
        )
    console.print(tbl)


def main() -> None:
    try:
        config = load_config()
    except ConfigError as error:
        sys.exit(str(error))
    parser = argparse.ArgumentParser(
        description="Automate creating Power BI derived measures from an origin measure via Power BI Modeling MCP."
    )
    parser.add_argument(
        "--instance",
        default=config["reportName"],
        help="Power BI Desktop window/model name substring.",
    )
    parser.add_argument("--connection-string", default=None)
    parser.add_argument("--tmdl-folder", default=None)
    parser.add_argument(
        "--model-json",
        default=None,
        help="Optional pre-extracted semantic_model.json (for offline dry-run without MCP).",
    )
    parser.add_argument(
        "--list-origins",
        action="store_true",
        help="List all detected origin measures and the periods and layers they already have.",
    )
    parser.add_argument(
        "--origin",
        default=None,
        help="Exact name of the origin measure (e.g. 'Measure A').",
    )
    parser.add_argument(
        "--origin-dax",
        default=None,
        help="Optional DAX expression if creating a brand-new origin measure first.",
    )
    parser.add_argument("--origin-folder", default="")
    parser.add_argument(
        "--periods",
        default=",".join(config["periods"]),
        help="Comma-separated periods: PY, PM, PD, YoY, 'YoY Full', 'YoY ToDate', YTD, MTD, QTD. Required unless set in harness.json.",
    )
    parser.add_argument(
        "--layers",
        default="period,diff,diff_pct,label",
        help="Comma-separated layers: period,diff,diff_pct,label,title,color.",
    )
    parser.add_argument(
        "--style",
        choices=["modern", "prefix"],
        default=config["style"],
        help="Naming/DAX convention: 'modern' (Measure A PY) or 'prefix' (# PY ... pattern).",
    )
    parser.add_argument(
        "--pct-mode",
        choices=["growth", "ratio"],
        default="growth",
        help="'growth' = DIVIDE(this - vs, vs, 0); 'ratio' = DIVIDE(this, vs, 0).",
    )
    parser.add_argument(
        "--yoy-mode",
        choices=["standard", "maxdate"],
        default=config["yoyMode"],
        help="'standard' = SAMEPERIODLASTYEAR('Date'[Date]); 'maxdate' = only up to the same date last year (maxDateMeasure).",
    )
    parser.add_argument("--table", default=None, help="Target table for derived measures (default: origin's table).")
    parser.add_argument("--label-table", default=config["labelTable"], help="Optional separate table for Label measures (e.g. 'Label').")
    parser.add_argument("--date-col", default=config["dateColumn"], help="Date column DAX reference (auto-detected if omitted).")
    parser.add_argument("--format-string", default=None, help="Override base formatString.")
    parser.add_argument("--templates", default=str(config.templates_path))
    parser.add_argument("--out-dir", default=str(config.output_dir))
    parser.add_argument("--overwrite", action="store_true", help="Update existing derived measures.")
    parser.add_argument("--validate-dax", action="store_true", help="Validate generated DAX against live model via MCP.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually create/update measures in Power BI Desktop via MCP (default is safe dry-run).",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)

    # 1. Load model metadata (either live via MCP or from cached JSON for offline preview)
    if args.model_json and not args.apply and not args.validate_dax:
        model_data = json.loads(Path(args.model_json).read_text(encoding="utf-8"))
    else:
        console.print(f"[cyan]Connecting to Power BI Modeling MCP ({args.instance})...[/cyan]")
        model_data = extract_full_model(
            target_name=args.instance,
            output_json=out_dir / "semantic_model.json",
            connection_string=args.connection_string,
            tmdl_folder=args.tmdl_folder,
            wait_seconds=15,
        )

    if args.list_origins:
        print_origin_catalog(model_data, config)
        return

    if not args.origin:
        parser.error("Provide --origin '<Measure Name>' or --list-origins.")

    templates = load_templates(Path(args.templates))
    periods = [p.strip() for p in args.periods.split(",") if p.strip()]
    layers = [l.strip() for l in args.layers.split(",") if l.strip()]

    # 2. Generate dependency-ordered plan
    try:
        plan = generate_measure_plan(
            model_data=model_data,
            origin_name=args.origin,
            templates=templates,
            periods=periods,
            layers=layers,
            style=args.style,
            target_table=args.table,
            new_origin_table=config["measureTable"],
            label_table=args.label_table,
            date_col=args.date_col,
            format_string=args.format_string,
            pct_mode=args.pct_mode,
            yoy_mode=args.yoy_mode,
            overwrite=args.overwrite,
            origin_dax=args.origin_dax,
            origin_folder=args.origin_folder,
            max_date_measure=config["maxDateMeasure"],
            colors=config["cardColors"],
            lower_is_better=config.names("lowerIsBetter"),
            language=config["language"],
        )
    except ValueError as error:
        parser.error(str(error))

    print_plan_summary(plan)

    # 3. Always generate the Measure Creation Graph (Mermaid + Interactive HTML + JSON)
    graph_files = export_creation_graph(model_data, plan, out_dir, config)
    console.print("\n[bold green]Generated Measure Creation Graph & Plan:[/bold green]")
    for k, v in graph_files.items():
        console.print(f"  - {k}: {v}")

    # 4. Validate DAX via MCP if requested
    if args.validate_dax or args.apply:
        with PowerBIMCPClient(readonly=not args.apply) as client:
            connect_to_model(
                client,
                target_name=args.instance,
                connection_string=args.connection_string,
                tmdl_folder=args.tmdl_folder,
                wait_seconds=15,
            )
            if args.validate_dax:
                console.print("\n[cyan]Validating generated DAX against live semantic model via MCP...[/cyan]")
                val = validate_plan_dax_via_mcp(client, plan)
                console.print_json(data=val.get("validationResult", val))

            if args.apply:
                s = plan["summary"]
                if s["toCreate"] == 0 and s["toUpdate"] == 0:
                    console.print("\n[yellow]Nothing to apply (all derived measures already exist). Use --overwrite to update.[/yellow]")
                    return
                console.print(
                    f"\n[bold green]Applying {s['toCreate']} creates and {s['toUpdate']} updates to Power BI Desktop via MCP...[/bold green]"
                )
                apply_res = apply_plan_via_mcp(client, plan)
                console.print_json(data=apply_res)
                console.print(
                    "\n[bold green]Done![/bold green] Remember to save the .pbix file in Power BI Desktop (Ctrl+S)."
                )
            else:
                console.print(
                    "\n[yellow]DRY-RUN complete (no changes written to Power BI Desktop).[/yellow] "
                    "Review the generated creation graph HTML, then re-run with [bold]--apply[/bold] to create measures."
                )
    else:
        console.print(
            "\n[yellow]DRY-RUN complete (no changes written to Power BI Desktop).[/yellow] "
            "Pass [bold]--validate-dax[/bold] to verify DAX live, or [bold]--apply[/bold] to create measures in Power BI Desktop."
        )


if __name__ == "__main__":
    main()
