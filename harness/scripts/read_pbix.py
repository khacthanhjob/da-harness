"""Read a semantic model straight from a .pbix file: no Power BI Desktop, any platform.

Returns the parts of the `extract_model.py` format that the harness uses.
Only imported models are stored in the file; a report with a live connection has none.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

COLUMN_CALCULATED, COLUMN_ROW_NUMBER = 2, 3
PARTITION_SOURCES = {2: "Calculated", 4: "M"}
DATA_TYPES = {2: "String", 6: "Int64", 8: "Double", 9: "DateTime", 10: "Decimal", 11: "Boolean", 17: "Binary"}
CARDINALITY = {1: "One", 2: "Many"}
CROSS_FILTER = {1: "OneDirection", 2: "BothDirections", 3: "Automatic"}

TABLES = "SELECT ID, Name, DataCategory, Description, IsHidden FROM [Table] ORDER BY ID"
PARTITIONS = "SELECT TableID, Type, QueryDefinition FROM [Partition] ORDER BY ID"
COLUMNS = """
SELECT t.Name AS tableName, COALESCE(c.ExplicitName, c.InferredName) AS name, c.Type AS type,
       COALESCE(NULLIF(c.ExplicitDataType, 1), c.InferredDataType) AS dataType,
       c.IsHidden AS isHidden, c.IsKey AS isKey, c.Expression AS expression, c.FormatString AS formatString
FROM [Column] c JOIN [Table] t ON t.ID = c.TableID ORDER BY c.ID"""
MEASURES = """
SELECT t.Name AS tableName, m.Name AS name, m.Expression AS expression, m.Description AS description,
       m.FormatString AS formatString, m.IsHidden AS isHidden, m.DisplayFolder AS displayFolder, m.ID AS id
FROM Measure m JOIN [Table] t ON t.ID = m.TableID ORDER BY m.ID"""
MEASURE = 8  # ObjectType
DYNAMIC_FORMATS = f"SELECT ObjectID AS id, Expression AS expression FROM FormatStringDefinition WHERE ObjectType = {MEASURE}"
RELATIONSHIPS = """
SELECT r.Name AS name, r.IsActive AS isActive, r.CrossFilteringBehavior AS crossFilter,
       ft.Name AS fromTable, COALESCE(fc.ExplicitName, fc.InferredName) AS fromColumn, r.FromCardinality AS fromCard,
       tt.Name AS toTable, COALESCE(tc.ExplicitName, tc.InferredName) AS toColumn, r.ToCardinality AS toCard
FROM Relationship r
JOIN [Table] ft ON ft.ID = r.FromTableID JOIN [Column] fc ON fc.ID = r.FromColumnID
JOIN [Table] tt ON tt.ID = r.ToTableID JOIN [Column] tc ON tc.ID = r.ToColumnID ORDER BY r.ID"""


def read_pbix(path: Path) -> Dict[str, Any]:
    try:
        from pbixray import PBIXRay
    except ImportError as error:
        raise ValueError("pbixray is not installed: pip install -r harness/requirements.txt") from error

    source = PBIXRay(str(path))
    # pbixray's own tables leave out format strings, so read its metadata database.
    # This is a private attribute: requirements.txt pins the version.
    connection = source._metadata.source._db.conn

    def rows(sql: str) -> List[Dict[str, Any]]:
        cursor = connection.cursor()
        result = []
        for row in cursor.execute(sql):
            names = [column[0] for column in cursor.getdescription()]
            result.append(dict(zip(names, row)))
        return result

    partitions: Dict[int, List[Dict[str, Any]]] = {}
    for p in rows(PARTITIONS):
        partitions.setdefault(p["TableID"], []).append(
            {"sourceType": PARTITION_SOURCES.get(p["Type"], "Other"), "expression": p["QueryDefinition"] or ""}
        )
    tables = [
        {
            "name": t["Name"],
            "dataCategory": t["DataCategory"] or "",
            "description": t["Description"] or "",
            "isHidden": bool(t["IsHidden"]),
            "partitionDetails": partitions[t["ID"]],
        }
        for t in rows(TABLES)
        if t["ID"] in partitions and not t["Name"].startswith(("H$", "R$", "U$"))
    ]
    known = {t["name"] for t in tables}
    columns = [
        {
            "tableName": c["tableName"],
            "name": c["name"],
            "dataType": DATA_TYPES.get(c["dataType"], "Unknown"),
            "isHidden": bool(c["isHidden"]),
            "isKey": bool(c["isKey"]),
            "isCalculated": c["type"] == COLUMN_CALCULATED,
            "expression": c["expression"] or "",
            "formatString": c["formatString"] or "",
        }
        for c in rows(COLUMNS)
        if c["type"] != COLUMN_ROW_NUMBER and c["tableName"] in known
    ]
    try:
        formats = {r["id"]: r["expression"] or "" for r in rows(DYNAMIC_FORMATS)}
    except Exception:  # models of an older compatibility level do not have this table
        formats = {}
    measures = [
        {**{k: v or "" for k, v in m.items() if k not in ("isHidden", "id")}, "isHidden": bool(m["isHidden"]),
         "formatStringExpression": formats.get(m["id"], "")}
        for m in rows(MEASURES)
    ]
    relationships = [
        {
            "name": r["name"],
            "isActive": bool(r["isActive"]),
            "crossFilteringBehavior": CROSS_FILTER.get(r["crossFilter"], "Unknown"),
            "fromTable": r["fromTable"],
            "fromColumn": r["fromColumn"],
            "fromCardinality": CARDINALITY.get(r["fromCard"], "Unknown"),
            "toTable": r["toTable"],
            "toColumn": r["toColumn"],
            "toCardinality": CARDINALITY.get(r["toCard"], "Unknown"),
        }
        for r in rows(RELATIONSHIPS)
    ]
    return {
        "targetName": path.stem,
        "tables": tables,
        "columns": columns,
        "measures": measures,
        "relationships": relationships,
    }


def load_model(path: Path) -> Dict[str, Any]:
    """Load a model from a .pbix or from a semantic_model.json."""
    if path.suffix.lower() == ".pbix":
        return read_pbix(path)
    return json.loads(path.read_text(encoding="utf-8-sig"))
