"""Minimal OData v4 query support: $filter, $orderby, $top, $skip, $select, $count.

Power Apps / Power Automate connectors commonly send OData-style queries, so the
API accepts the same syntax. Field names are whitelisted and values are always
bound as SQL parameters, so user input is never concatenated into SQL.

Supported $filter: `field op value` (op: eq ne gt ge lt le) and
`contains(field,'text')`, combined with `and`. Limitation: `or`, parentheses and
string values containing the word " and " are not supported.
"""
import re

OPS = {"eq": "=", "ne": "!=", "gt": ">", "ge": ">=", "lt": "<", "le": "<="}
CLAUSE = re.compile(
    r"^\s*(?:contains\(\s*(\w+)\s*,\s*'((?:[^']|'')*)'\s*\)"
    r"|(\w+)\s+(eq|ne|gt|ge|lt|le)\s+('(?:[^']|'')*'|-?\d+(?:\.\d+)?|true|false))\s*$",
    re.IGNORECASE,
)
MAX_TOP = 200


class ODataError(ValueError):
    pass


def _value(raw: str):
    if raw.startswith("'"):
        return raw[1:-1].replace("''", "'")
    if raw.lower() in ("true", "false"):
        return 1 if raw.lower() == "true" else 0
    return float(raw) if "." in raw else int(raw)


def _check(field: str, allowed: set) -> str:
    if field not in allowed:
        raise ODataError(f"Unknown field '{field}'. Allowed: {', '.join(sorted(allowed))}")
    return field


def parse_filter(expr: str, allowed: set):
    clauses, params = [], []
    for part in re.split(r"\s+and\s+", expr.strip(), flags=re.IGNORECASE):
        m = CLAUSE.match(part)
        if not m:
            raise ODataError(f"Unsupported $filter expression: '{part}'")
        if m.group(1):
            field = _check(m.group(1), allowed)
            clauses.append(f"{field} LIKE ? ESCAPE '\\'")
            text = m.group(2).replace("''", "'")
            text = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params.append(f"%{text}%")
        else:
            field = _check(m.group(3), allowed)
            clauses.append(f"{field} {OPS[m.group(4).lower()]} ?")
            params.append(_value(m.group(5)))
    return " AND ".join(clauses), params


def query_entity(conn, table, allowed, filter_=None, orderby=None, top=50, skip=0, select=None, base_where="", base_params=()):
    """Run an OData-style query and return (rows, total_count)."""
    allowed = set(allowed)
    where, params = [], list(base_params)
    if base_where:
        where.append(base_where)
    if filter_:
        clause, fparams = parse_filter(filter_, allowed)
        where.append(clause)
        params += fparams
    where_sql = f" WHERE {' AND '.join(where)}" if where else ""

    cols = "*"
    if select:
        cols = ", ".join(_check(c.strip(), allowed) for c in select.split(","))

    order_sql = ""
    if orderby:
        items = []
        for item in orderby.split(","):
            bits = item.strip().split()
            direction = bits[1].lower() if len(bits) > 1 else "asc"
            if len(bits) > 2 or direction not in ("asc", "desc"):
                raise ODataError(f"Bad $orderby: '{item}'")
            items.append(f"{_check(bits[0], allowed)} {direction.upper()}")
        order_sql = " ORDER BY " + ", ".join(items)

    top = max(0, min(top, MAX_TOP))
    skip = max(0, skip)
    total = conn.execute(f"SELECT COUNT(*) FROM {table}{where_sql}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT {cols} FROM {table}{where_sql}{order_sql} LIMIT ? OFFSET ?", params + [top, skip]
    ).fetchall()
    return [dict(r) for r in rows], total
