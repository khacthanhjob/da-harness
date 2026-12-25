"""
Semantic Model & Measure Dependency Graph Builder for Power BI.

Reads extracted semantic model metadata (from Power BI Modeling MCP Server) and builds:
  1. Full Measure Dependency & Lineage Graph (Tables -> Columns -> Origin Measures -> Derived Measures)
  2. Focused Creation Preview Graph for a specific Origin Measure (showing Existing vs New planned measures
     and topological creation order)
  3. Coverage Matrix showing which periods and layers (Diff/Diff%/Label) each Origin Measure already has
  4. Exports:
     - JSON graph (node-link + analysis metadata)
     - Mermaid diagrams (.mmd) for Measure Lineage and Semantic Model Relationships
     - Self-contained interactive HTML Graph Explorer (zoom, pan, search, filter, DAX inspector)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_config import ConfigError, ProjectConfig, load_config  # noqa: E402


# Regexes for DAX parsing
RE_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
RE_LINE_COMMENT = re.compile(r"(?:--|//)[^\r\n]*")
RE_STRING_LITERAL = re.compile(r'"(?:[^"]|"")*"')
# Matches 'Table Name'[Column Name] or TableName[Column Name]
RE_QUALIFIED_REF = re.compile(
    r"(?:'([^']+)'|([A-Za-z_][A-Za-z0-9_ ]*?))\[([^\]]+)\]"
)
# Matches standalone [Name] not preceded by ' or identifier char
RE_UNQUALIFIED_BRACKET = re.compile(r"(?<![A-Za-z0-9_'\.])\[([^\]]+)\]")

TIME_INTEL_FUNCS = [
    "PREVIOUSYEAR",
    "PREVIOUSMONTH",
    "PREVIOUSDAY",
    "PREVIOUSQUARTER",
    "SAMEPERIODLASTYEAR",
    "TOTALYTD",
    "TOTALMTD",
    "TOTALQTD",
    "DATESYTD",
    "DATESMTD",
    "DATESQTD",
    "DATEADD",
    "PARALLELPERIOD",
    "DATESINPERIOD",
]


def strip_dax_noise(expr: str) -> str:
    """Remove comments and string literals from DAX so references parse cleanly."""
    if not expr:
        return ""
    cleaned = RE_BLOCK_COMMENT.sub(" ", expr)
    cleaned = RE_LINE_COMMENT.sub(" ", cleaned)
    cleaned = RE_STRING_LITERAL.sub('""', cleaned)
    return cleaned


def parse_dax_references(
    expression: str,
    known_measures: Dict[str, str],
    known_tables: Dict[str, str],
    known_columns: Dict[Tuple[str, str], Tuple[str, str]],
) -> Dict[str, Any]:
    """
    Parse a DAX expression into:
      - measure_refs: list of canonical measure names referenced
      - column_refs: list of (canonical_table, canonical_column) tuples referenced
      - time_functions: list of time-intelligence DAX functions used
    """
    cleaned = strip_dax_noise(expression)
    measure_refs: Set[str] = set()
    column_refs: Set[Tuple[str, str]] = set()

    # 1. Qualified references: 'Table'[ColOrMeasure] or Table[ColOrMeasure]
    for m in RE_QUALIFIED_REF.finditer(cleaned):
        raw_table = (m.group(1) or m.group(2) or "").strip()
        raw_obj = m.group(3).strip()
        t_key = raw_table.lower()
        o_key = raw_obj.lower()
        # Handle hierarchy suffix like 'Date'[Date].[Year] — base col is [Date]
        if (t_key, o_key) in known_columns:
            column_refs.add(known_columns[(t_key, o_key)])
        elif o_key in known_measures:
            measure_refs.add(known_measures[o_key])
        elif t_key in known_tables:
            # Known table with column possibly missed by list (e.g. calculated/date part)
            column_refs.add((known_tables[t_key], raw_obj))

    # Remove qualified refs before scanning unqualified [Measure]
    without_qualified = RE_QUALIFIED_REF.sub(" ", cleaned)

    # 2. Unqualified [MeasureName]
    for m in RE_UNQUALIFIED_BRACKET.finditer(without_qualified):
        raw_obj = m.group(1).strip()
        o_key = raw_obj.lower()
        if o_key in known_measures:
            measure_refs.add(known_measures[o_key])

    # 3. Time intelligence functions
    upper_expr = cleaned.upper()
    time_funcs = [fn for fn in TIME_INTEL_FUNCS if f"{fn}(" in upper_expr or re.search(rf"\b{fn}\s*\(", upper_expr)]

    return {
        "measure_refs": sorted(measure_refs),
        "column_refs": sorted(column_refs),
        "time_functions": time_funcs,
    }


def classify_table(
    table: Dict[str, Any],
    relationships: List[Dict[str, Any]],
    measure_counts: Dict[str, int],
    config: ProjectConfig,
) -> str:
    name = table.get("name", "")
    lower = name.lower()
    if table.get("isHidden") and ("localdatetable" in lower or "datetabletemplate" in lower):
        return "auto_date"
    if lower == "date" or table.get("dataCategory") == "Time":
        return "date"
    if "parameter" in lower and measure_counts.get(name, 0) == 0:
        return "field_parameter"
    if measure_counts.get(name, 0) > 0 and table.get("columnCount", 0) <= 2:
        return "measure_table"

    # Determine fact vs dim via relationship cardinality (fromTable = Many side -> Fact)
    is_many_side = any(r.get("fromTable") == name for r in relationships)
    is_one_side = any(r.get("toTable") == name for r in relationships)
    if lower.startswith("fact") or lower in config.names("factTables"):
        return "fact"
    if is_many_side and not is_one_side:
        return "fact"
    return "dimension"


MEASURE_ROLES = (
    "origin", "period_shift", "diff", "diff_pct", "label", "ratio", "dynamic", "helper", "derived", "placeholder"
)
# Words of the harness's own naming patterns (config/measure_templates.json).
RE_LABEL = re.compile(r"\blabel\b", re.IGNORECASE)
RE_DIFF = re.compile(r"\bdiff\b", re.IGNORECASE)
RE_DIFF_PCT = re.compile(r"\bdiff\s*%", re.IGNORECASE)
RE_PERIOD = re.compile(r"\b(?:PY|PM|PD|YoY|YTD|MTD|QTD)\b", re.IGNORECASE)
RE_DYNAMIC = re.compile(r"\bRANKX\s*\(|\bSELECTEDMEASURE\s*\(|\bSELECTEDVALUE\s*\(.*\bSWITCH\s*\(", re.DOTALL)


def classify_measure_role(
    name: str,
    table_name: str,
    display_folder: str,
    expression: str,
    measure_refs: List[str],
    time_functions: List[str],
    config: ProjectConfig,
    format_string: str = "",
) -> str:
    """Role from the formula, its format and the harness's naming patterns; never from business terms.

    `measureRoles` in harness.json wins. `resolve_base_roles` then refines "origin" by what a measure refers to.
    """
    fixed = {k.lower(): v for k, v in config["measureRoles"].items()}.get(name.lower())
    if fixed:
        if fixed not in MEASURE_ROLES:
            raise ConfigError(f"Unknown role '{fixed}' for measure '{name}'. Valid roles: {', '.join(MEASURE_ROLES)}")
        return fixed
    if not expression or not expression.strip():
        return "placeholder"
    if name.lower() in config.names("helperMeasures"):
        return "helper"
    if table_name.lower() in config.names("dynamicMeasureTables"):
        return "dynamic"
    code = strip_dax_noise(expression).upper()
    text = f"{name}\n{display_folder or ''}"
    if RE_LABEL.search(text) or "UNICHAR(" in code:
        return "label"
    if RE_DIFF_PCT.search(text):
        return "diff_pct"
    if RE_DIFF.search(text):
        return "diff"
    if time_functions or (measure_refs and RE_PERIOD.search(name)):
        return "period_shift"
    if RE_DYNAMIC.search(code):
        return "dynamic"
    if "%" in (format_string or ""):
        return "ratio"
    return "origin"


def resolve_base_roles(roles: Dict[str, str], refs: Dict[str, List[str]], config: ProjectConfig) -> None:
    """A measure built on a dynamic one is dynamic; one built on a comparison is derived, not an origin."""
    fixed = {k.lower() for k in config["measureRoles"]}
    changed = True
    while changed:
        changed = False
        for name, role in roles.items():
            if role not in ("origin", "ratio") or name.lower() in fixed:
                continue
            used = {roles.get(ref) for ref in refs[name]}
            if "dynamic" in used:
                roles[name] = "dynamic"
            elif role == "origin" and used & {"period_shift", "diff", "diff_pct", "derived"}:
                roles[name] = "derived"
            changed = changed or roles[name] != role


def build_graph_from_model(
    model_data: Dict[str, Any],
    planned_measures: Optional[List[Dict[str, Any]]] = None,
    config: Optional[ProjectConfig] = None,
) -> Tuple[nx.DiGraph, Dict[str, Any]]:
    """
    Build a NetworkX DiGraph representing the semantic model tables, referenced columns,
    existing measures, and (optionally) planned new measures.
    """
    config = config or ProjectConfig()
    tables = model_data.get("tables", [])
    columns = model_data.get("columns", [])
    measures = list(model_data.get("measures", []))
    relationships = model_data.get("relationships", [])

    # Merge planned measures (marking status = 'new' or 'update')
    existing_by_lower = {
        m.get("name", "").lower(): m for m in measures if isinstance(m, dict) and m.get("name")
    }
    all_measures: List[Dict[str, Any]] = []
    for m in measures:
        if isinstance(m, dict) and m.get("name"):
            m_copy = dict(m)
            m_copy["status"] = "existing"
            all_measures.append(m_copy)

    if planned_measures:
        for pm in planned_measures:
            pm_name = pm.get("name", "")
            pm_copy = dict(pm)
            if pm_name.lower() in existing_by_lower:
                pm_copy["status"] = pm.get("status", "exists_skip")
                # Replace in list only if updating
                if pm_copy["status"] == "update":
                    all_measures = [
                        x for x in all_measures if x.get("name", "").lower() != pm_name.lower()
                    ]
                    all_measures.append(pm_copy)
            else:
                pm_copy["status"] = pm.get("status", "new")
                all_measures.append(pm_copy)

    # Lookup dictionaries
    known_measures = {m["name"].lower(): m["name"] for m in all_measures if m.get("name")}
    known_tables = {
        t["name"].lower(): t["name"]
        for t in tables
        if isinstance(t, dict) and t.get("name")
    }
    known_columns: Dict[Tuple[str, str], Tuple[str, str]] = {}
    for c in columns:
        if isinstance(c, dict) and c.get("tableName") and c.get("name"):
            known_columns[(c["tableName"].lower(), c["name"].lower())] = (
                c["tableName"],
                c["name"],
            )

    measure_counts: Dict[str, int] = defaultdict(int)
    for m in all_measures:
        measure_counts[m.get("tableName", "")] += 1
    col_counts: Dict[str, int] = defaultdict(int)
    for c in columns:
        if isinstance(c, dict) and c.get("tableName"):
            col_counts[c["tableName"]] += 1

    G = nx.DiGraph()

    # Add Table nodes (exclude hidden auto-date tables from main measure graph clutter)
    table_roles: Dict[str, str] = {}
    for t in tables:
        if not isinstance(t, dict) or not t.get("name"):
            continue
        tname = t["name"]
        t_enriched = dict(t)
        t_enriched["columnCount"] = t.get("columnCount") or col_counts.get(tname, 0)
        trole = classify_table(t_enriched, relationships, measure_counts, config)
        table_roles[tname] = trole
        if trole == "auto_date":
            continue
        G.add_node(
            f"table:{tname}",
            id=f"table:{tname}",
            label=tname,
            nodeType="table",
            role=trole,
            tableName=tname,
            columnCount=t_enriched["columnCount"],
            measureCount=measure_counts.get(tname, 0),
            isHidden=bool(t.get("isHidden", False)),
            status="existing",
        )

    # Add Relationship edges between tables
    clean_relationships = []
    for r in relationships:
        if not isinstance(r, dict):
            continue
        ft = r.get("fromTable", "")
        tt = r.get("toTable", "")
        if not ft or not tt:
            continue
        if table_roles.get(ft) == "auto_date" or table_roles.get(tt) == "auto_date":
            continue
        clean_relationships.append(r)
        if G.has_node(f"table:{ft}") and G.has_node(f"table:{tt}"):
            G.add_edge(
                f"table:{tt}",
                f"table:{ft}",
                edgeType="relationship",
                fromTable=ft,
                fromColumn=r.get("fromColumn", ""),
                toTable=tt,
                toColumn=r.get("toColumn", ""),
                crossFilteringBehavior=r.get("crossFilteringBehavior", "OneDirection"),
                isActive=bool(r.get("isActive", True)),
                label=f"{r.get('toColumn', '')} -> {r.get('fromColumn', '')}",
            )

    # First pass: add all Measure nodes
    parsed_refs: Dict[str, Dict[str, Any]] = {}
    roles: Dict[str, str] = {}
    for m in all_measures:
        mname = m["name"]
        expr = m.get("expression") or ""
        tname = m.get("tableName", "")
        folder = m.get("displayFolder", "") or ""
        refs = parse_dax_references(expr, known_measures, known_tables, known_columns)
        # Remove accidental self-reference
        refs["measure_refs"] = [r for r in refs["measure_refs"] if r.lower() != mname.lower()]
        parsed_refs[mname] = refs

        roles[mname] = m.get("role") or classify_measure_role(
            mname, tname, folder, expr, refs["measure_refs"], refs["time_functions"], config,
            m.get("formatString", "") or "",
        )
        G.add_node(
            f"measure:{mname}",
            id=f"measure:{mname}",
            label=mname,
            nodeType="measure",
            tableName=tname,
            displayFolder=folder,
            formatString=m.get("formatString", "") or "",
            description=m.get("description", "") or "",
            expression=expr,
            timeFunctions=refs["time_functions"],
            status=m.get("status", "existing"),
            creationStep=m.get("creationStep"),
        )

    resolve_base_roles(roles, {name: refs["measure_refs"] for name, refs in parsed_refs.items()}, config)
    for mname, role in roles.items():
        G.nodes[f"measure:{mname}"]["role"] = role

    # Second pass: add Column nodes (referenced by measures) and Dependency edges
    for m in all_measures:
        mname = m["name"]
        m_node = f"measure:{mname}"
        refs = parsed_refs[mname]

        for tname, cname in refs["column_refs"]:
            if table_roles.get(tname) == "auto_date":
                continue
            col_id = f"column:{tname}[{cname}]"
            if not G.has_node(col_id):
                G.add_node(
                    col_id,
                    id=col_id,
                    label=f"{tname}[{cname}]",
                    nodeType="column",
                    role="date_column" if table_roles.get(tname) == "date" else "column",
                    tableName=tname,
                    columnName=cname,
                    status="existing",
                )
            if G.has_node(f"table:{tname}"):
                G.add_edge(f"table:{tname}", col_id, edgeType="has_column")
            G.add_edge(col_id, m_node, edgeType="uses_column")

        for ref_m in refs["measure_refs"]:
            src_node = f"measure:{ref_m}"
            if G.has_node(src_node):
                G.add_edge(src_node, m_node, edgeType="uses_measure")

    # Compute measure dependency layers (topological depth among measures)
    measure_subgraph = G.subgraph(
        [n for n, d in G.nodes(data=True) if d.get("nodeType") == "measure"]
    )
    layers: Dict[str, int] = {}
    if nx.is_directed_acyclic_graph(measure_subgraph):
        for n in nx.topological_sort(measure_subgraph):
            preds = list(measure_subgraph.predecessors(n))
            layers[n] = 0 if not preds else max(layers[p] for p in preds) + 1
    else:
        for n in measure_subgraph.nodes():
            layers[n] = 0

    for n, depth in layers.items():
        G.nodes[n]["layer"] = depth
        G.nodes[n]["upstreamMeasureCount"] = len(list(measure_subgraph.predecessors(n)))
        G.nodes[n]["downstreamMeasureCount"] = len(list(measure_subgraph.successors(n)))

    # Build Origin Measure Coverage Matrix
    origin_coverage = analyze_origin_coverage(G, measure_subgraph, coverage_periods(config))

    analysis = {
        "totalTables": len([n for n, d in G.nodes(data=True) if d.get("nodeType") == "table"]),
        "totalReferencedColumns": len([n for n, d in G.nodes(data=True) if d.get("nodeType") == "column"]),
        "totalMeasures": len(measure_subgraph.nodes()),
        "totalRelationships": len(clean_relationships),
        "totalMeasureEdges": len(measure_subgraph.edges()),
        "isDAG": nx.is_directed_acyclic_graph(measure_subgraph),
        "maxMeasureDepth": max(layers.values()) if layers else 0,
        "dateTable": detect_date_table(tables, columns),
        "originCoverage": origin_coverage,
    }
    return G, analysis


def detect_date_table(tables: List[Dict[str, Any]], columns: List[Dict[str, Any]]) -> Dict[str, str]:
    """Auto-detect the primary Date table and Date key column in the semantic model."""
    for t in tables:
        if not isinstance(t, dict):
            continue
        tname = t.get("name", "")
        if t.get("isHidden"):
            continue
        if t.get("dataCategory") == "Time" or tname.lower() in ("date", "dimdate", "calendar", "dim_date"):
            # Find date column
            for c in columns:
                if c.get("tableName") == tname and (
                    c.get("isKey") or c.get("name", "").lower() == "date" or c.get("dataType") == "DateTime"
                ):
                    return {"table": tname, "column": c["name"], "daxRef": f"'{tname}'[{c['name']}]"}
            return {"table": tname, "column": "Date", "daxRef": f"'{tname}'[Date]"}
    return {"table": "Date", "column": "Date", "daxRef": "'Date'[Date]"}


def coverage_periods(config: ProjectConfig) -> List[str]:
    """The project's periods, or every period the templates know when none are chosen."""
    return config["periods"] or list(json.loads(config.templates_path.read_text(encoding="utf-8"))["periods"])


def analyze_origin_coverage(G: nx.DiGraph, measure_subgraph: nx.DiGraph, periods: List[str]) -> List[Dict[str, Any]]:
    """For every origin measure, which periods and derived layers already exist."""
    results = []
    for n, d in sorted(measure_subgraph.nodes(data=True), key=lambda x: (x[1].get("tableName", ""), x[1].get("label", ""))):
        if d.get("role") != "origin":
            continue
        descendants = [measure_subgraph.nodes[x] for x in nx.descendants(measure_subgraph, n)]
        desc_names = [x["label"] for x in descendants]
        roles = {x["role"] for x in descendants}
        coverage = {
            period: any(re.search(rf"\b{re.escape(period)}\b", x, re.IGNORECASE) for x in desc_names)
            for period in periods
        }
        coverage |= {"Diff": "diff" in roles, "Diff%": "diff_pct" in roles, "Label": "label" in roles}
        results.append(
            {
                "name": d["label"],
                "tableName": d.get("tableName", ""),
                "displayFolder": d.get("displayFolder", ""),
                "formatString": d.get("formatString", ""),
                "expression": d.get("expression", ""),
                "downstreamCount": len(descendants),
                "downstreamMeasures": sorted(desc_names),
                "coverage": coverage,
            }
        )
    return results


def extract_focused_subgraph(G: nx.DiGraph, origin_measure: str) -> nx.DiGraph:
    """
    Extract the complete lineage graph centered on an origin measure using only
    data-dependency edges (has_column, uses_column, uses_measure):
      - All upstream dependencies (columns, tables, upstream measures)
      - The origin measure itself
      - All downstream derived measures (both existing and planned new ones)
      - Date table/columns referenced by derived measures
    """
    target_node = f"measure:{origin_measure}"
    if not G.has_node(target_node):
        for n, d in G.nodes(data=True):
            if d.get("nodeType") == "measure" and d.get("label", "").lower() == origin_measure.lower():
                target_node = n
                break
    if not G.has_node(target_node):
        raise ValueError(f"Measure '{origin_measure}' not found in semantic model graph.")

    dep_edges = [
        (u, v)
        for u, v, d in G.edges(data=True)
        if d.get("edgeType") != "relationship"
    ]
    G_dep = G.edge_subgraph(dep_edges)
    if not G_dep.has_node(target_node):
        return G.subgraph([target_node]).copy()

    ancestors = nx.ancestors(G_dep, target_node)
    descendants = nx.descendants(G_dep, target_node)
    keep: Set[str] = {target_node} | ancestors | descendants

    # Include upstream columns/tables of descendants (e.g., 'Date'[Date] and 'Date' table)
    for dnode in list(descendants):
        for pred in G_dep.predecessors(dnode):
            keep.add(pred)
            for ppred in G_dep.predecessors(pred):
                if G.nodes[ppred].get("nodeType") == "table":
                    keep.add(ppred)

    return G_dep.subgraph(keep).copy()


def export_mermaid_erd(model_data: Dict[str, Any], config: ProjectConfig) -> str:
    """Generate Mermaid flowchart for the Semantic Model table relationships."""
    lines = ["flowchart LR"]
    tables = model_data.get("tables", [])
    columns = model_data.get("columns", [])
    rels = model_data.get("relationships", [])
    measures = model_data.get("measures", [])
    m_counts = defaultdict(int)
    for m in measures:
        if isinstance(m, dict):
            m_counts[m.get("tableName", "")] += 1
    c_counts = defaultdict(int)
    for c in columns:
        if isinstance(c, dict) and c.get("tableName"):
            c_counts[c["tableName"]] += 1

    def sid(name: str) -> str:
        return "T_" + re.sub(r"[^A-Za-z0-9_]", "_", name)

    visible_tables = {}
    for t in tables:
        if not isinstance(t, dict) or not t.get("name"):
            continue
        t_enriched = dict(t)
        t_enriched["columnCount"] = t.get("columnCount") or c_counts.get(t["name"], 0)
        trole = classify_table(t_enriched, rels, m_counts, config)
        if trole == "auto_date":
            continue
        visible_tables[t["name"]] = (t_enriched, trole)

    # Group by role
    groups = defaultdict(list)
    for tname, (t, trole) in visible_tables.items():
        groups[trole].append((tname, t))

    group_titles = {
        "date": "Date Dimension",
        "fact": "Fact Tables",
        "dimension": "Dimension Tables",
        "measure_table": "Measure Tables",
        "field_parameter": "Field Parameters",
    }
    for role in ("date", "fact", "dimension", "measure_table", "field_parameter"):
        items = groups.get(role, [])
        if not items:
            continue
        lines.append(f'    subgraph {role}["{group_titles[role]}"]')
        for tname, t in sorted(items):
            cnt_info = (
                f"{m_counts[tname]} measures"
                if role == "measure_table"
                else f"{t.get('columnCount', 0)} cols"
            )
            lines.append(f'        {sid(tname)}["{tname} ({cnt_info})"]')
        lines.append("    end")

    for r in rels:
        ft, tt = r.get("fromTable", ""), r.get("toTable", "")
        if ft in visible_tables and tt in visible_tables:
            arrow = "<-->" if r.get("crossFilteringBehavior") == "BothDirections" else "-->"
            lbl = f"{r.get('toColumn', '')} = {r.get('fromColumn', '')}"
            lines.append(f'    {sid(tt)} {arrow}|"{lbl}"| {sid(ft)}')

    return "\n".join(lines) + "\n"


def export_mermaid_measures(G: nx.DiGraph, title: str = "Measure Dependency Graph") -> str:
    """Generate Mermaid flowchart for measure lineage (supports existing + planned nodes)."""
    lines = ["flowchart LR"]

    def nid(node_id: str) -> str:
        return "N_" + re.sub(r"[^A-Za-z0-9_]", "_", node_id)

    # Style classes
    lines.extend(
        [
            "    classDef tableNode fill:#1e293b,stroke:#64748b,color:#f8fafc,stroke-width:1.5px",
            "    classDef colNode fill:#0f766e,stroke:#2dd4bf,color:#f0fdfa,stroke-width:1.5px",
            "    classDef originNode fill:#1d4ed8,stroke:#60a5fa,color:#eff6ff,stroke-width:2.5px",
            "    classDef periodNode fill:#7c3aed,stroke:#c4b5fd,color:#f5f3ff,stroke-width:1.5px",
            "    classDef diffNode fill:#b45309,stroke:#fcd34d,color:#fffbeb,stroke-width:1.5px",
            "    classDef pctNode fill:#be185d,stroke:#f9a8d4,color:#fdf2f8,stroke-width:1.5px",
            "    classDef labelNode fill:#047857,stroke:#6ee7b7,color:#ecfdf5,stroke-width:1.5px",
            "    classDef newNode fill:#065f46,stroke:#34d399,color:#ecfdf5,stroke-width:3px,stroke-dasharray: 5 3",
        ]
    )

    role_class = {
        "origin": "originNode",
        "period_shift": "periodNode",
        "diff": "diffNode",
        "diff_pct": "pctNode",
        "ratio": "pctNode",
        "label": "labelNode",
    }

    for n, d in sorted(G.nodes(data=True), key=lambda x: (x[1].get("nodeType", ""), x[1].get("layer", -1), x[1].get("label", ""))):
        ntype = d.get("nodeType")
        lbl = d.get("label", n).replace('"', "'")
        status = d.get("status", "existing")
        step = d.get("creationStep")
        if status == "new":
            prefix = f"[NEW Step {step}] " if step else "[NEW] "
            lbl = prefix + lbl
        elif status == "update":
            lbl = "[UPDATE] " + lbl

        if ntype == "table":
            lines.append(f'    {nid(n)}[("{lbl}")]:::tableNode')
        elif ntype == "column":
            lines.append(f'    {nid(n)}["{lbl}"]:::colNode')
        elif ntype == "measure":
            cls = "newNode" if status in ("new", "update") else role_class.get(d.get("role", ""), "periodNode")
            lines.append(f'    {nid(n)}["{lbl}"]:::{cls}')

    for u, v, ed in G.edges(data=True):
        etype = ed.get("edgeType", "")
        if etype == "relationship":
            continue
        if etype == "has_column":
            lines.append(f"    {nid(u)} -.-> {nid(v)}")
        elif etype == "uses_column":
            lines.append(f"    {nid(u)} --> {nid(v)}")
        elif etype == "uses_measure":
            v_status = G.nodes[v].get("status", "existing")
            arrow = "==>" if v_status in ("new", "update") else "-->"
            lines.append(f"    {nid(u)} {arrow} {nid(v)}")

    return "\n".join(lines) + "\n"


def graph_to_json_dict(G: nx.DiGraph, analysis: Dict[str, Any]) -> Dict[str, Any]:
    nodes = []
    for n, d in G.nodes(data=True):
        node_obj = dict(d)
        node_obj["id"] = n
        nodes.append(node_obj)
    edges = []
    for u, v, d in G.edges(data=True):
        edge_obj = dict(d)
        edge_obj["source"] = u
        edge_obj["target"] = v
        edges.append(edge_obj)
    return {
        "analysis": analysis,
        "nodes": nodes,
        "edges": edges,
    }


def generate_interactive_html(
    graph_payload: Dict[str, Any],
    output_html: Path,
    title: str = "Power BI Semantic Model & Measure Dependency Graph",
    focus_origin: Optional[str] = None,
) -> None:
    """
    Generate a self-contained, zero-CDN interactive HTML DAG visualizer.
    Features:
      - Layered left-to-right DAG layout (Tables -> Columns -> Origin -> Layer 1..N)
      - Filter by Origin Measure family, Measure Table, Role, or Search text
      - Highlight upstream/downstream lineage path on node click
      - Side inspector showing full DAX expression, formatString, displayFolder, and Creation Plan status
      - Pan & Zoom (mouse wheel + drag) + Reset View
    """
    safe_json = json.dumps(graph_payload, ensure_ascii=False).replace("</", "<\\/")
    safe_title = html.escape(title)
    focus_js = json.dumps(focus_origin or "", ensure_ascii=False)

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{safe_title}</title>
<style>
  :root {{
    --bg: #0b1120;
    --panel: #111827;
    --panel2: #1e293b;
    --border: #334155;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --origin: #2563eb;
    --period: #7c3aed;
    --diff: #d97706;
    --pct: #db2777;
    --label: #059669;
    --dynamic: #0891b2;
    --new: #10b981;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: var(--bg); color: var(--text); height: 100vh; display: flex; flex-direction: column; overflow: hidden;
  }}
  header {{
    background: var(--panel); border-bottom: 1px solid var(--border);
    padding: 10px 16px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; z-index: 10;
  }}
  header h1 {{ font-size: 15px; margin: 0; font-weight: 600; color: #f8fafc; white-space: nowrap; }}
  .badge {{ font-size: 11px; background: var(--panel2); border: 1px solid var(--border); padding: 2px 8px; border-radius: 999px; color: var(--muted); }}
  .controls {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-left: auto; }}
  input, select, button {{
    background: var(--panel2); color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 6px 10px; font-size: 12px; outline: none;
  }}
  input:focus, select:focus {{ border-color: var(--accent); }}
  button {{ cursor: pointer; font-weight: 500; }}
  button:hover {{ background: #334155; }}
  .main {{ flex: 1; display: flex; overflow: hidden; position: relative; }}
  .canvas-wrap {{ flex: 1; position: relative; overflow: hidden; background: radial-gradient(circle at 20% 20%, #13203b 0%, #0b1120 70%); }}
  svg {{ width: 100%; height: 100%; cursor: grab; user-select: none; }}
  svg:active {{ cursor: grabbing; }}
  .sidebar {{
    width: 380px; background: var(--panel); border-left: 1px solid var(--border);
    display: flex; flex-direction: column; overflow: hidden;
  }}
  .sidebar-section {{ padding: 14px 16px; border-bottom: 1px solid var(--border); }}
  .sidebar-scroll {{ flex: 1; overflow-y: auto; padding: 14px 16px; }}
  .kv {{ display: grid; grid-template-columns: 110px 1fr; gap: 6px 8px; font-size: 12px; margin-top: 8px; }}
  .kv .k {{ color: var(--muted); }}
  .kv .v {{ color: var(--text); word-break: break-word; }}
  pre.dax {{
    background: #020617; border: 1px solid var(--border); border-radius: 8px;
    padding: 10px 12px; font-size: 11.5px; line-height: 1.45; overflow-x: auto;
    color: #e2e8f0; margin: 8px 0 0; white-space: pre-wrap; word-break: break-word;
  }}
  .legend {{
    position: absolute; bottom: 12px; left: 12px; background: rgba(17, 24, 39, 0.92);
    border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px;
    display: flex; gap: 12px; flex-wrap: wrap; font-size: 11px; pointer-events: none;
  }}
  .legend-item {{ display: flex; align-items: center; gap: 5px; color: #cbd5e1; }}
  .dot {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
  .pill {{ display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 600; }}
  .list-item {{
    padding: 5px 8px; margin: 3px 0; background: var(--panel2); border-radius: 5px;
    font-size: 12px; cursor: pointer; border: 1px solid transparent; display: flex; justify-content: space-between; align-items: center;
  }}
  .list-item:hover {{ border-color: var(--accent); }}
  .sec-title {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); margin: 12px 0 6px; font-weight: 600; }}
  .node-box {{ cursor: pointer; transition: opacity 0.15s; }}
  .node-box.dimmed {{ opacity: 0.16; }}
  .edge-path {{ fill: none; transition: opacity 0.15s; }}
  .edge-path.dimmed {{ opacity: 0.08; }}
  .edge-path.highlighted {{ stroke-opacity: 1 !important; stroke-width: 2.5px !important; }}
  .stats-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }}
  .stat-card {{ background: var(--panel2); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; }}
  .stat-card .num {{ font-size: 18px; font-weight: 700; color: var(--accent); }}
  .stat-card .lbl {{ font-size: 11px; color: var(--muted); }}
</style>
</head>
<body>
<header>
  <h1>{safe_title}</h1>
  <span class="badge" id="statsBadge">Loading...</span>
  <div class="controls">
    <select id="originSelect" title="Focus on Origin Measure Family">
      <option value="">All Measures (Full Graph)</option>
    </select>
    <select id="tableSelect" title="Filter by Table">
      <option value="">All Tables</option>
    </select>
    <input id="searchInput" type="text" placeholder="Search measure / column..." style="width: 190px;" />
    <label style="font-size:12px;color:var(--muted);display:flex;align-items:center;gap:4px;">
      <input id="showTablesChk" type="checkbox" checked /> Tables &amp; Cols
    </label>
    <button id="fitBtn">Fit View</button>
    <button id="clearBtn">Reset</button>
  </div>
</header>
<div class="main">
  <div class="canvas-wrap">
    <svg id="svg">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
        </marker>
        <marker id="arrowNew" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#34d399" />
        </marker>
        <marker id="arrowHi" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8" />
        </marker>
      </defs>
      <g id="viewport"></g>
    </svg>
    <div class="legend">
      <div class="legend-item"><span class="dot" style="background:#334155;border:1px solid #94a3b8"></span>Table</div>
      <div class="legend-item"><span class="dot" style="background:#0f766e"></span>Column</div>
      <div class="legend-item"><span class="dot" style="background:#2563eb"></span>Origin Measure</div>
      <div class="legend-item"><span class="dot" style="background:#7c3aed"></span>Period</div>
      <div class="legend-item"><span class="dot" style="background:#d97706"></span>Diff</div>
      <div class="legend-item"><span class="dot" style="background:#db2777"></span>Diff % / Ratio</div>
      <div class="legend-item"><span class="dot" style="background:#059669"></span>Label</div>
      <div class="legend-item"><span class="dot" style="background:#065f46;border:2px dashed #34d399"></span>NEW (Planned)</div>
    </div>
  </div>
  <aside class="sidebar">
    <div class="sidebar-section">
      <div class="stats-grid" id="statsGrid"></div>
    </div>
    <div class="sidebar-scroll" id="inspector">
      <div style="color:var(--muted);font-size:12.5px;line-height:1.5;">
        Click any node in the graph to inspect its <b>DAX expression</b>, <b>format string</b>, <b>display folder</b>, and full <b>upstream / downstream lineage</b>.
        <br/><br/>
        Use the <b>Origin Measure</b> dropdown above to isolate a single KPI family.
      </div>
    </div>
  </aside>
</div>

<script>
const GRAPH = {safe_json};
const INITIAL_ORIGIN = {focus_js};

const ROLE_COLORS = {{
  table:        {{ fill: '#1e293b', stroke: '#64748b', text: '#f8fafc' }},
  column:       {{ fill: '#115e59', stroke: '#2dd4bf', text: '#f0fdfa' }},
  date_column:  {{ fill: '#155e75', stroke: '#38bdf8', text: '#ecfeff' }},
  origin:       {{ fill: '#1d4ed8', stroke: '#60a5fa', text: '#eff6ff' }},
  period_shift: {{ fill: '#6d28d9', stroke: '#c4b5fd', text: '#f5f3ff' }},
  diff:         {{ fill: '#b45309', stroke: '#fcd34d', text: '#fffbeb' }},
  diff_pct:     {{ fill: '#be185d', stroke: '#f9a8d4', text: '#fdf2f8' }},
  ratio:        {{ fill: '#be185d', stroke: '#f9a8d4', text: '#fdf2f8' }},
  label:        {{ fill: '#047857', stroke: '#6ee7b7', text: '#ecfdf5' }},
  dynamic:      {{ fill: '#0e7490', stroke: '#67e8f9', text: '#ecfeff' }},
  helper:       {{ fill: '#374151', stroke: '#9ca3af', text: '#f3f4f6' }},
  derived:      {{ fill: '#4338ca', stroke: '#a5b4fc', text: '#eef2ff' }},
  placeholder:  {{ fill: '#3f3f46', stroke: '#71717a', text: '#d4d4d8' }},
}};

const nodeMap = new Map(GRAPH.nodes.map(n => [n.id, n]));
const outAdj = new Map();
const inAdj = new Map();
for (const n of GRAPH.nodes) {{ outAdj.set(n.id, []); inAdj.set(n.id, []); }}
for (const e of GRAPH.edges) {{
  if (e.edgeType === 'relationship') continue;
  if (outAdj.has(e.source) && inAdj.has(e.target)) {{
    outAdj.get(e.source).push(e);
    inAdj.get(e.target).push(e);
  }}
}}

// Populate dropdowns
const originSelect = document.getElementById('originSelect');
const tableSelect = document.getElementById('tableSelect');
const originNodes = GRAPH.nodes.filter(n => n.nodeType === 'measure' && n.role === 'origin').sort((a,b) => a.label.localeCompare(b.label));
for (const n of originNodes) {{
  const opt = document.createElement('option');
  opt.value = n.id;
  opt.textContent = `${{n.label}} (${{n.tableName}})`;
  originSelect.appendChild(opt);
}}
const tables = [...new Set(GRAPH.nodes.map(n => n.tableName).filter(Boolean))].sort();
for (const t of tables) {{
  const opt = document.createElement('option');
  opt.value = t;
  opt.textContent = t;
  tableSelect.appendChild(opt);
}}

// Stats
const A = GRAPH.analysis || {{}};
const newCount = GRAPH.nodes.filter(n => n.status === 'new').length;
document.getElementById('statsBadge').textContent =
  `${{A.totalTables || 0}} Tables · ${{A.totalMeasures || 0}} Measures · ${{A.totalMeasureEdges || 0}} Dependencies` + (newCount ? ` · ${{newCount}} NEW` : '');
document.getElementById('statsGrid').innerHTML = `
  <div class="stat-card"><div class="num">${{A.totalMeasures || 0}}</div><div class="lbl">Measures</div></div>
  <div class="stat-card"><div class="num">${{A.totalMeasureEdges || 0}}</div><div class="lbl">Measure Links</div></div>
  <div class="stat-card"><div class="num">${{A.maxMeasureDepth ?? 0}}</div><div class="lbl">Max Lineage Depth</div></div>
  <div class="stat-card"><div class="num" style="color:${{newCount ? '#34d399' : '#38bdf8'}}">${{newCount || A.totalRelationships || 0}}</div><div class="lbl">${{newCount ? 'Planned New Measures' : 'Table Relationships'}}</div></div>
`;

function collectReachable(startId, adj) {{
  const visited = new Set([startId]);
  const q = [startId];
  while (q.length) {{
    const cur = q.shift();
    for (const e of (adj.get(cur) || [])) {{
      const nxt = e.source === cur ? e.target : e.source;
      if (!visited.has(nxt)) {{ visited.add(nxt); q.push(nxt); }}
    }}
  }}
  return visited;
}}

let selectedId = null;
let panX = 40, panY = 40, scale = 1;
let lastBounds = {{ width: 1000, height: 600 }};

function getFilteredGraph() {{
  const originVal = originSelect.value;
  const tableVal = tableSelect.value;
  const q = document.getElementById('searchInput').value.trim().toLowerCase();
  const showTables = document.getElementById('showTablesChk').checked;

  let keep = new Set(GRAPH.nodes.map(n => n.id));
  if (!showTables) {{
    keep = new Set(GRAPH.nodes.filter(n => n.nodeType === 'measure').map(n => n.id));
  }}

  if (originVal) {{
    const up = collectReachable(originVal, inAdj);
    const down = collectReachable(originVal, outAdj);
    const family = new Set([...up, ...down]);
    // Include date columns/tables used by descendants
    for (const id of [...down]) {{
      for (const e of (inAdj.get(id) || [])) {{
        family.add(e.source);
        for (const pe of (inAdj.get(e.source) || [])) {{
          if (nodeMap.get(pe.source)?.nodeType === 'table') family.add(pe.source);
        }}
      }}
    }}
    keep = new Set([...keep].filter(id => family.has(id)));
  }}

  if (tableVal) {{
    const matching = new Set(GRAPH.nodes.filter(n => n.tableName === tableVal).map(n => n.id));
    // keep connected neighbors too
    const ext = new Set(matching);
    for (const id of matching) {{
      for (const e of (inAdj.get(id) || [])) ext.add(e.source);
      for (const e of (outAdj.get(id) || [])) ext.add(e.target);
    }}
    keep = new Set([...keep].filter(id => ext.has(id)));
  }}

  if (q) {{
    const matched = GRAPH.nodes.filter(n =>
      (n.label || '').toLowerCase().includes(q) ||
      (n.displayFolder || '').toLowerCase().includes(q) ||
      (n.expression || '').toLowerCase().includes(q)
    ).map(n => n.id);
    const ext = new Set(matched);
    for (const id of matched) {{
      for (const e of (inAdj.get(id) || [])) ext.add(e.source);
      for (const e of (outAdj.get(id) || [])) ext.add(e.target);
    }}
    keep = new Set([...keep].filter(id => ext.has(id)));
  }}

  // Drop isolated tables when filtering
  const edges = GRAPH.edges.filter(e => e.edgeType !== 'relationship' && keep.has(e.source) && keep.has(e.target));
  const usedInEdges = new Set();
  for (const e of edges) {{ usedInEdges.add(e.source); usedInEdges.add(e.target); }}
  const nodes = GRAPH.nodes.filter(n => keep.has(n.id) && (n.nodeType === 'measure' || usedInEdges.has(n.id)));
  return {{ nodes, edges }};
}}

function computeLayout(nodes, edges) {{
  // Assign columns (x-rank): 0=table, 1=column, 2+layer=measure
  const cols = new Map();
  for (const n of nodes) {{
    let rank = 2;
    if (n.nodeType === 'table') rank = 0;
    else if (n.nodeType === 'column') rank = 1;
    else rank = 2 + (n.layer ?? 0);
    if (!cols.has(rank)) cols.set(rank, []);
    cols.get(rank).push(n);
  }}
  const ranks = [...cols.keys()].sort((a,b) => a - b);
  const pos = new Map();
  const colW = 285;
  const rowH = 54;
  const boxW = 225;
  const boxH = 38;

  // Sort nodes within each rank to reduce edge crossings (barycenter heuristic)
  for (let ri = 0; ri < ranks.length; ri++) {{
    const rank = ranks[ri];
    const list = cols.get(rank);
    if (ri === 0) {{
      list.sort((a,b) => a.label.localeCompare(b.label));
    }} else {{
      list.sort((a,b) => {{
        const avgY = (node) => {{
          const preds = (inAdj.get(node.id) || []).map(e => pos.get(e.source)?.y).filter(v => v !== undefined);
          if (!preds.length) return 1e9;
          return preds.reduce((s,v) => s+v, 0) / preds.length;
        }};
        const dy = avgY(a) - avgY(b);
        if (Math.abs(dy) > 1) return dy;
        return (a.role || '').localeCompare(b.role || '') || a.label.localeCompare(b.label);
      }});
    }}
    list.forEach((n, idx) => {{
      pos.set(n.id, {{ x: ri * colW + 30, y: idx * rowH + 45, w: boxW, h: boxH, rank }});
    }});
  }}
  const maxX = ranks.length * colW + 60;
  const maxY = Math.max(400, ...[...cols.values()].map(l => l.length * rowH + 90));
  return {{ pos, ranks, maxX, maxY }};
}}

function render() {{
  const {{ nodes, edges }} = getFilteredGraph();
  const {{ pos, ranks, maxX, maxY }} = computeLayout(nodes, edges);
  lastBounds = {{ width: maxX, height: maxY }};

  const vp = document.getElementById('viewport');
  vp.innerHTML = '';

  // Column headers
  const headers = ['Tables', 'Columns', 'Layer 0: Origin / Base', 'Layer 1: Period / Derived', 'Layer 2: Diff / Composite', 'Layer 3: Diff % / Label', 'Layer 4: Label / Final', 'Layer 5+'];
  ranks.forEach((r, ri) => {{
    const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    txt.setAttribute('x', ri * 285 + 30);
    txt.setAttribute('y', 22);
    txt.setAttribute('fill', '#64748b');
    txt.setAttribute('font-size', '11');
    txt.setAttribute('font-weight', '600');
    txt.textContent = headers[r] || `Layer ${{r - 2}}`;
    vp.appendChild(txt);
  }});

  // Highlight set
  let hiNodes = null;
  if (selectedId && pos.has(selectedId)) {{
    const up = collectReachable(selectedId, inAdj);
    const down = collectReachable(selectedId, outAdj);
    hiNodes = new Set([...up, ...down]);
  }}

  // Draw edges
  const edgeGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
  for (const e of edges) {{
    const p1 = pos.get(e.source);
    const p2 = pos.get(e.target);
    if (!p1 || !p2) continue;
    const x1 = p1.x + p1.w;
    const y1 = p1.y + p1.h / 2;
    const x2 = p2.x;
    const y2 = p2.y + p2.h / 2;
    const dx = Math.max(40, (x2 - x1) * 0.5);
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', `M ${{x1}} ${{y1}} C ${{x1+dx}} ${{y1}}, ${{x2-dx}} ${{y2}}, ${{x2}} ${{y2}}`);
    const tgt = nodeMap.get(e.target);
    const isNew = tgt?.status === 'new' || tgt?.status === 'update';
    const isHi = hiNodes && hiNodes.has(e.source) && hiNodes.has(e.target);
    path.setAttribute('class', 'edge-path' + (hiNodes ? (isHi ? ' highlighted' : ' dimmed') : ''));
    path.setAttribute('stroke', isHi ? '#38bdf8' : (isNew ? '#34d399' : '#475569'));
    path.setAttribute('stroke-width', isNew ? '2' : '1.3');
    path.setAttribute('stroke-opacity', isNew ? '0.9' : '0.65');
    if (e.edgeType === 'has_column') path.setAttribute('stroke-dasharray', '4 3');
    path.setAttribute('marker-end', isHi ? 'url(#arrowHi)' : (isNew ? 'url(#arrowNew)' : 'url(#arrow)'));
    edgeGroup.appendChild(path);
  }}
  vp.appendChild(edgeGroup);

  // Draw nodes
  const nodeGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
  for (const n of nodes) {{
    const p = pos.get(n.id);
    if (!p) continue;
    const isNew = n.status === 'new' || n.status === 'update';
    const style = isNew
      ? {{ fill: '#064e3b', stroke: '#34d399', text: '#ecfdf5' }}
      : (ROLE_COLORS[n.role] || ROLE_COLORS[n.nodeType] || ROLE_COLORS.derived);
    const isDim = hiNodes && !hiNodes.has(n.id);
    const isSel = selectedId === n.id;

    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    g.setAttribute('class', 'node-box' + (isDim ? ' dimmed' : ''));
    g.setAttribute('transform', `translate(${{p.x}}, ${{p.y}})`);

    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    rect.setAttribute('width', p.w);
    rect.setAttribute('height', p.h);
    rect.setAttribute('rx', n.nodeType === 'table' ? '4' : '8');
    rect.setAttribute('fill', style.fill);
    rect.setAttribute('stroke', isSel ? '#38bdf8' : style.stroke);
    rect.setAttribute('stroke-width', isSel ? '3' : (isNew ? '2.2' : '1.3'));
    if (isNew) rect.setAttribute('stroke-dasharray', '5 3');
    g.appendChild(rect);

    const titleTxt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    titleTxt.setAttribute('x', 10);
    titleTxt.setAttribute('y', 16);
    titleTxt.setAttribute('fill', style.text);
    titleTxt.setAttribute('font-size', '11.5');
    titleTxt.setAttribute('font-weight', '600');
    const lbl = n.label.length > 30 ? n.label.slice(0, 29) + '…' : n.label;
    titleTxt.textContent = lbl;
    g.appendChild(titleTxt);

    const subTxt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    subTxt.setAttribute('x', 10);
    subTxt.setAttribute('y', 30);
    subTxt.setAttribute('fill', 'rgba(241,245,249,0.72)');
    subTxt.setAttribute('font-size', '9.8');
    const stepTag = n.creationStep ? `Step ${{n.creationStep}} · ` : '';
    const statusTag = isNew ? `[${{n.status.toUpperCase()}}] ` : '';
    subTxt.textContent = `${{statusTag}}${{stepTag}}${{n.role || n.nodeType}}` + (n.displayFolder ? ` · ${{n.displayFolder}}` : (n.tableName && n.nodeType === 'measure' ? ` · ${{n.tableName}}` : ''));
    g.appendChild(subTxt);

    g.addEventListener('click', (ev) => {{
      ev.stopPropagation();
      selectedId = n.id;
      showInspector(n);
      render();
    }});
    nodeGroup.appendChild(g);
  }}
  vp.appendChild(nodeGroup);
  applyTransform();
}}

function showInspector(n) {{
  const ins = document.getElementById('inspector');
  const ups = (inAdj.get(n.id) || []).map(e => nodeMap.get(e.source)).filter(Boolean);
  const downs = (outAdj.get(n.id) || []).map(e => nodeMap.get(e.target)).filter(Boolean);
  const esc = s => String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  const statusColor = n.status === 'new' ? '#10b981' : (n.status === 'update' ? '#f59e0b' : '#3b82f6');

  ins.innerHTML = `
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
      <span class="pill" style="background:${{statusColor}}22;color:${{statusColor}};border:1px solid ${{statusColor}}">${{esc((n.status || 'existing').toUpperCase())}}</span>
      <span class="pill" style="background:#334155;color:#e2e8f0">${{esc(n.role || n.nodeType)}}</span>
      ${{n.creationStep ? `<span class="pill" style="background:#065f46;color:#6ee7b7">Create Step ${{n.creationStep}}</span>` : ''}}
    </div>
    <h2 style="font-size:15px;margin:8px 0 4px;">${{esc(n.label)}}</h2>
    <div class="kv">
      <div class="k">Table</div><div class="v">${{esc(n.tableName || '-')}}</div>
      <div class="k">Display Folder</div><div class="v">${{esc(n.displayFolder || '-')}}</div>
      <div class="k">Format String</div><div class="v"><code>${{esc(n.formatString || '(default)')}}</code></div>
      <div class="k">Layer Depth</div><div class="v">${{n.layer !== undefined ? n.layer : '-'}}</div>
    </div>
    ${{n.expression ? `<div class="sec-title">DAX Expression</div><pre class="dax">${{esc(n.expression)}}</pre>` : ''}}
    <div class="sec-title">Upstream Dependencies (${{ups.length}})</div>
    ${{ups.length ? ups.map(u => `<div class="list-item" data-id="${{esc(u.id)}}"><span>${{esc(u.label)}}</span><span style="color:var(--muted);font-size:10px">${{esc(u.role || u.nodeType)}}</span></div>`).join('') : '<div style="color:var(--muted);font-size:12px">None (Root)</div>'}}
    <div class="sec-title">Downstream Dependents (${{downs.length}})</div>
    ${{downs.length ? downs.map(d => `<div class="list-item" data-id="${{esc(d.id)}}"><span>${{esc(d.label)}}</span><span style="color:var(--muted);font-size:10px">${{esc(d.role || d.nodeType)}}</span></div>`).join('') : '<div style="color:var(--muted);font-size:12px">None (Leaf)</div>'}}
  `;
  ins.querySelectorAll('.list-item').forEach(el => {{
    el.addEventListener('click', () => {{
      const target = nodeMap.get(el.getAttribute('data-id'));
      if (target) {{ selectedId = target.id; showInspector(target); render(); }}
    }});
  }});
}}

function applyTransform() {{
  document.getElementById('viewport').setAttribute('transform', `translate(${{panX}}, ${{panY}}) scale(${{scale}})`);
}}

function fitView() {{
  const svg = document.getElementById('svg');
  const rect = svg.getBoundingClientRect();
  const sx = (rect.width - 60) / Math.max(1, lastBounds.width);
  const sy = (rect.height - 60) / Math.max(1, lastBounds.height);
  scale = Math.max(0.2, Math.min(1.25, Math.min(sx, sy)));
  panX = 25;
  panY = 25;
  applyTransform();
}}

// Pan & Zoom
const svg = document.getElementById('svg');
let dragging = false, sx = 0, sy = 0;
svg.addEventListener('mousedown', e => {{ dragging = true; sx = e.clientX - panX; sy = e.clientY - panY; }});
window.addEventListener('mousemove', e => {{ if (!dragging) return; panX = e.clientX - sx; panY = e.clientY - sy; applyTransform(); }});
window.addEventListener('mouseup', () => dragging = false);
svg.addEventListener('click', () => {{ selectedId = null; render(); }});
svg.addEventListener('wheel', e => {{
  e.preventDefault();
  const factor = e.deltaY < 0 ? 1.12 : 0.89;
  const rect = svg.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  const newScale = Math.max(0.12, Math.min(3.0, scale * factor));
  panX = mx - (mx - panX) * (newScale / scale);
  panY = my - (my - panY) * (newScale / scale);
  scale = newScale;
  applyTransform();
}}, {{ passive: false }});

originSelect.addEventListener('change', () => {{ selectedId = originSelect.value || null; if (selectedId) showInspector(nodeMap.get(selectedId)); render(); fitView(); }});
tableSelect.addEventListener('change', () => {{ render(); fitView(); }});
document.getElementById('searchInput').addEventListener('input', () => render());
document.getElementById('showTablesChk').addEventListener('change', () => {{ render(); fitView(); }});
document.getElementById('fitBtn').addEventListener('click', fitView);
document.getElementById('clearBtn').addEventListener('click', () => {{
  originSelect.value = ''; tableSelect.value = ''; document.getElementById('searchInput').value = ''; selectedId = null; render(); fitView();
}});

if (INITIAL_ORIGIN) {{
  const matchId = 'measure:' + INITIAL_ORIGIN;
  if (nodeMap.has(matchId)) {{
    originSelect.value = matchId;
    selectedId = matchId;
    showInspector(nodeMap.get(matchId));
  }}
}}
render();
fitView();
</script>
</body>
</html>
"""
    output_html.parent.mkdir(parents=True, exist_ok=True)
    output_html.write_text(html_content, encoding="utf-8")


def main() -> None:
    try:
        config = load_config()
    except ConfigError as error:
        sys.exit(str(error))
    parser = argparse.ArgumentParser(
        description="Build Semantic Model & Measure Dependency Graph from extracted model JSON."
    )
    parser.add_argument(
        "--model-json",
        default=str(config.output_dir / "semantic_model.json"),
    )
    parser.add_argument(
        "--out-dir",
        default=str(config.output_dir),
    )
    parser.add_argument(
        "--focus-origin",
        default=None,
        help="Optional origin measure name to also export a focused subgraph.",
    )
    args = parser.parse_args()

    model_data = json.loads(Path(args.model_json).read_text(encoding="utf-8"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    G, analysis = build_graph_from_model(model_data, config=config)
    payload = graph_to_json_dict(G, analysis)

    (out_dir / "measure_graph.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "model_erd.mmd").write_text(
        export_mermaid_erd(model_data, config), encoding="utf-8"
    )
    (out_dir / "measure_graph.mmd").write_text(
        export_mermaid_measures(G), encoding="utf-8"
    )
    generate_interactive_html(
        payload,
        out_dir / "measure_dependency_graph.html",
        title=" — ".join(filter(None, [config["reportName"], "Semantic Model & Measure Dependency Graph"])),
        focus_origin=args.focus_origin,
    )

    if args.focus_origin:
        subG = extract_focused_subgraph(G, args.focus_origin)
        sub_payload = graph_to_json_dict(subG, analysis)
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", args.focus_origin).strip("_")
        (out_dir / f"focus_{safe_name}.mmd").write_text(
            export_mermaid_measures(subG, title=f"Lineage: {args.focus_origin}"),
            encoding="utf-8",
        )
        generate_interactive_html(
            sub_payload,
            out_dir / f"focus_{safe_name}.html",
            title=f"Measure Lineage — {args.focus_origin}",
            focus_origin=args.focus_origin,
        )

    print(json.dumps(analysis, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
