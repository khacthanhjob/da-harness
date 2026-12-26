"""
Extract full semantic model metadata from Power BI Desktop (or TMDL/BIM)
using Microsoft Power BI Modeling MCP Server (powerbi-modeling-mcp.exe).

Outputs:
  - <outputDir>/semantic_model.json : Complete structured metadata (tables, columns,
                                 measures with DAX expressions, relationships,
                                 calculation groups, calendars, model stats)
  - --export-tmdl folder           : Optional TMDL export of the semantic model
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pbi_mcp_client import PowerBIMCPClient  # noqa: E402
from project_config import ConfigError, load_config  # noqa: E402
from read_pbix import read_pbix  # noqa: E402


def normalize_text(text: str) -> str:
    """Case-insensitive, accent-insensitive normalization for Vietnamese matching."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return stripped.replace("đ", "d").replace("Đ", "D").lower().strip()


def find_matching_instance(
    instances: List[Dict[str, Any]], target_name: str
) -> Optional[Dict[str, Any]]:
    if not instances:
        return None
    if not target_name:
        # Never guess between open reports: the caller may be about to write to one.
        return instances[0] if len(instances) == 1 else None

    target_norm = normalize_text(target_name)
    for inst in instances:
        haystack = " ".join(
            str(inst.get(k, "") or "")
            for k in (
                "parentWindowTitle",
                "windowTitle",
                "name",
                "displayName",
                "databaseName",
                "connectionString",
            )
        )
        if target_norm in normalize_text(haystack):
            return inst

    # Fallback: if exactly one PBIDesktop instance is running and its window title
    # is blank (e.g. launched headless / background), connect to it directly.
    pbi_instances = [
        i
        for i in instances
        if str(i.get("parentProcessName", "")).lower() == "pbidesktop"
    ]
    if len(pbi_instances) == 1 and not str(
        pbi_instances[0].get("parentWindowTitle", "") or ""
    ).strip():
        return pbi_instances[0]
    return None


def connect_to_model(
    client: PowerBIMCPClient,
    target_name: str = "",
    connection_string: Optional[str] = None,
    tmdl_folder: Optional[str] = None,
    wait_seconds: int = 30,
) -> Dict[str, Any]:
    """Connect to Power BI Desktop instance, explicit connection string, or TMDL folder."""
    if tmdl_folder:
        return client.call_tool(
            "connection_operations",
            {
                "request": {
                    "operation": "ConnectFolder",
                    "folderPath": str(Path(tmdl_folder).resolve()),
                }
            },
        )

    if connection_string:
        return client.call_tool(
            "connection_operations",
            {
                "request": {
                    "operation": "Connect",
                    "connectionString": connection_string,
                }
            },
        )

    deadline = time.time() + max(wait_seconds, 1)
    last_instances: List[Dict[str, Any]] = []
    while True:
        res = client.call_tool(
            "connection_operations",
            {"request": {"operation": "ListLocalInstances"}},
        )
        instances = res.get("data", []) if isinstance(res, dict) else []
        last_instances = instances
        match = find_matching_instance(instances, target_name)
        if match:
            conn_str = match.get("connectionString")
            data_source = match.get("dataSource")
            req: Dict[str, Any] = {"operation": "Connect"}
            if conn_str:
                req["connectionString"] = conn_str
            elif data_source:
                req["connectionString"] = f"Data Source={data_source}"
                req["dataSource"] = data_source
            else:
                raise RuntimeError(f"Matched instance has no connectionString: {match}")
            conn_res = client.call_tool("connection_operations", {"request": req})
            return {"instance": match, "connection": conn_res}

        if time.time() >= deadline:
            break
        time.sleep(2)

    raise RuntimeError(
        f"Could not find running Power BI Desktop instance matching '{target_name}'. "
        "Set reportName in harness.json or pass --instance. "
        f"Available local instances: {json.dumps(last_instances, ensure_ascii=False)}"
    )


def safe_call(
    client: PowerBIMCPClient, tool: str, request: Dict[str, Any]
) -> Any:
    try:
        return client.call_tool(tool, {"request": request})
    except Exception as exc:
        return {"_error": str(exc)}


def unwrap_list(resp: Any) -> List[Dict[str, Any]]:
    if isinstance(resp, list):
        return resp
    if isinstance(resp, dict):
        for key in ("data", "items", "tables", "measures", "columns", "relationships", "results"):
            val = resp.get(key)
            if isinstance(val, list):
                return val
    return []


def extract_full_model(
    target_name: str,
    output_json: Path,
    connection_string: Optional[str] = None,
    tmdl_folder: Optional[str] = None,
    export_tmdl_dir: Optional[Path] = None,
    wait_seconds: int = 30,
) -> Dict[str, Any]:
    with PowerBIMCPClient(readonly=True) as client:
        conn_info = connect_to_model(
            client,
            target_name=target_name,
            connection_string=connection_string,
            tmdl_folder=tmdl_folder,
            wait_seconds=wait_seconds,
        )

        databases = safe_call(client, "database_operations", {"operation": "List"})
        model_info = safe_call(client, "model_operations", {"operation": "Get"})
        model_stats = safe_call(client, "model_operations", {"operation": "GetStats"})

        # Tables
        tables_list_resp = safe_call(client, "table_operations", {"operation": "List"})
        tables_summary = unwrap_list(tables_list_resp)
        table_names = [t.get("name") for t in tables_summary if isinstance(t, dict) and t.get("name")]

        tables_detail: List[Dict[str, Any]] = []
        if table_names:
            get_resp = safe_call(
                client,
                "table_operations",
                {
                    "operation": "Get",
                    "references": [{"name": n} for n in table_names],
                },
            )
            for res_item in unwrap_list(get_resp):
                if isinstance(res_item, dict) and isinstance(res_item.get("data"), dict):
                    tables_detail.append(res_item["data"])
                elif isinstance(res_item, dict) and res_item.get("name"):
                    tables_detail.append(res_item)
            if not tables_detail:
                tables_detail = tables_summary

        # Columns (flatten grouped [{tableName, columns: [...]}] response)
        all_columns: List[Dict[str, Any]] = []
        cols_list_resp = safe_call(client, "column_operations", {"operation": "List"})
        cols_groups = unwrap_list(cols_list_resp)
        for item in cols_groups:
            if isinstance(item, dict) and isinstance(item.get("columns"), list):
                tname = item.get("tableName", "")
                for col in item["columns"]:
                    if isinstance(col, dict):
                        c_copy = dict(col)
                        c_copy.setdefault("tableName", tname)
                        all_columns.append(c_copy)
            elif isinstance(item, dict):
                all_columns.append(item)

        # Measures (flatten grouped [{tableName, measures: [...]}], then batch Get full DAX)
        measures_list_resp = safe_call(client, "measure_operations", {"operation": "List"})
        measures_groups = unwrap_list(measures_list_resp)
        measures_summary: List[Dict[str, Any]] = []
        for item in measures_groups:
            if isinstance(item, dict) and isinstance(item.get("measures"), list):
                tname = item.get("tableName", "")
                for m in item["measures"]:
                    if isinstance(m, dict):
                        m_copy = dict(m)
                        m_copy.setdefault("tableName", tname)
                        measures_summary.append(m_copy)
            elif isinstance(item, dict) and item.get("name"):
                measures_summary.append(item)

        measures_detail: List[Dict[str, Any]] = []
        if measures_summary:
            refs = [
                {"tableName": m["tableName"], "name": m["name"]}
                for m in measures_summary
                if m.get("name") and m.get("tableName")
            ]
            for i in range(0, len(refs), 50):
                chunk = refs[i : i + 50]
                m_get = safe_call(
                    client,
                    "measure_operations",
                    {"operation": "Get", "references": chunk},
                )
                for res_item in unwrap_list(m_get):
                    if isinstance(res_item, dict) and isinstance(res_item.get("data"), dict):
                        measures_detail.append(res_item["data"])
                    elif isinstance(res_item, dict) and res_item.get("name"):
                        measures_detail.append(res_item)
        if not measures_detail:
            measures_detail = measures_summary

        # Relationships (unwrap results[].data)
        rels_list_resp = safe_call(client, "relationship_operations", {"operation": "List"})
        rels_summary = unwrap_list(rels_list_resp)
        rels_detail: List[Dict[str, Any]] = []
        if rels_summary:
            rel_refs = [
                {"name": r["name"]}
                for r in rels_summary
                if isinstance(r, dict) and r.get("name")
            ]
            if rel_refs:
                r_get = safe_call(
                    client,
                    "relationship_operations",
                    {"operation": "Get", "references": rel_refs},
                )
                for res_item in unwrap_list(r_get):
                    if isinstance(res_item, dict) and isinstance(res_item.get("data"), dict):
                        rels_detail.append(res_item["data"])
                    elif isinstance(res_item, dict):
                        rels_detail.append(res_item)
            if not rels_detail:
                rels_detail = rels_summary

        # Calculation groups & calendars (best effort)
        calc_groups = safe_call(
            client, "calculation_group_operations", {"operation": "ListGroups"}
        )
        calendars = safe_call(client, "calendar_operations", {"operation": "List"})

        tmdl_export_result = None
        if export_tmdl_dir:
            export_tmdl_dir.mkdir(parents=True, exist_ok=True)
            tmdl_export_result = safe_call(
                client,
                "database_operations",
                {
                    "operation": "ExportToTmdlFolder",
                    "tmdlFolderPath": str(export_tmdl_dir.resolve()),
                },
            )

        payload = {
            "targetName": target_name,
            "connection": conn_info,
            "databases": databases,
            "model": model_info,
            "stats": model_stats,
            "tables": tables_detail,
            "tablesSummary": tables_summary,
            "columns": all_columns,
            "measures": measures_detail,
            "measuresSummary": measures_summary,
            "relationships": rels_detail,
            "calculationGroups": calc_groups,
            "calendars": calendars,
            "tmdlExport": tmdl_export_result,
        }

        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return payload


def main() -> None:
    try:
        config = load_config()
    except ConfigError as error:
        sys.exit(str(error))
    parser = argparse.ArgumentParser(
        description="Extract Power BI semantic model metadata via Power BI Modeling MCP."
    )
    parser.add_argument(
        "--instance",
        default=config["reportName"],
        help="Substring of Power BI Desktop window/model name to connect to.",
    )
    parser.add_argument("--pbix", type=Path, default=None, help="Read this .pbix directly, without Power BI Desktop.")
    parser.add_argument("--connection-string", default=None)
    parser.add_argument("--tmdl-folder", default=None)
    parser.add_argument(
        "--output",
        default=str(config.output_dir / "semantic_model.json"),
    )
    parser.add_argument(
        "--export-tmdl",
        default=None,
        help="Optional directory to export TMDL files.",
    )
    parser.add_argument("--wait", type=int, default=30)
    args = parser.parse_args()

    if args.pbix:
        if args.export_tmdl:
            parser.error("--export-tmdl needs Power BI Desktop; it cannot be used with --pbix.")
        try:
            payload = read_pbix(args.pbix)
        except (OSError, ValueError) as error:
            sys.exit(f"Cannot read {args.pbix}: {error}")
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        payload = extract_full_model(
            target_name=args.instance,
            output_json=Path(args.output),
            connection_string=args.connection_string,
            tmdl_folder=args.tmdl_folder,
            export_tmdl_dir=Path(args.export_tmdl) if args.export_tmdl else None,
            wait_seconds=args.wait,
        )
    print(
        json.dumps(
            {
                "output": args.output,
                "tables_count": len(payload.get("tables", [])),
                "columns_count": len(payload.get("columns", [])),
                "measures_count": len(payload.get("measures", [])),
                "relationships_count": len(payload.get("relationships", [])),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
