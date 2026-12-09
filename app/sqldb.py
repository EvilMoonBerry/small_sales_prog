import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from decimal import Decimal
from app import config

# PostgresSQL access for the data rows
FIELD_EDIT = ["description","data_type","example_value","business_meaning"]

SALES_COLUMNS = ["transaction_id","order_id","customer_id","product_id","store_id","order_status","sales_channel","product_category","payment_method","sales_representative","promotion_code","store_name","country","region","city",]

RECALC_COLUMNS = {"quantity","unit_price","discount_percentage", "cost_amount"}

#Rised when the version sent with edit is no loger the row's current version
class VersionConflict(Exception):
    """Row does not exist or it has been chnged"""

# Postgres connection helper
def connect():
    return psycopg.connect(config.POSTGRES_URL, row_factory=dict_row)

# Return row or none if it does not exist
def get_table_row(column_name):
    query = sql.SQL("SELECT * FROM {} WHERE column_name = %s").format(sql.Identifier(config.SQL_DATATABLE))
    with connect() as conn:
        return conn.execute(query, (column_name,)).fetchone()

# Return rows in PostgreSQL that contains "text" in its field
def search_row(text):
    search_cond = sql.SQL(" OR ").join(sql.SQL("{} ILIKE %(pattern)s").format(sql.Identifier(field)) for field in FIELD_EDIT)
    query = sql.SQL("SELECT * FROM {table} WHERE {conditions} ORDER BY column_name").format(table=sql.Identifier(config.SQL_DATATABLE),conditions=search_cond)
    with connect() as conn:
        return conn.execute(query, {"pattern": f"%{text}%"}).fetchall()

# Update row and record change in the outbox
def update_table_row(column_name, expected_version,changes):
    unknown = set(changes) - set(FIELD_EDIT)
    if unknown:
        raise ValueError(f"Can not edit: {(unknown)}")
    if not changes:
        raise ValueError("Nothing changed")

    set_parts = sql.SQL(", ").join(
        sql.SQL("{}={}").format(sql.Identifier(field),sql.Placeholder(field))
        for field in changes
    )
    update = sql.SQL("""
        UPDATE {table}
        SET {set_parts}, version = version + 1, updated_at = now()
        WHERE column_name = %(column_name)s AND version = %(expected_version)s
        RETURNING *
    """).format(table=sql.Identifier(config.SQL_DATATABLE), set_parts=set_parts)

    params = {**changes, "column_name": column_name, "expected_version": expected_version}

    with connect() as conn:
        row = conn.execute(update,params).fetchone()
        if row is None:
            raise VersionConflict(f"{column_name}: not found or {expected_version} out of date")
        
        if row["storage"] == "both":
            payload = {field:row[field] for field in FIELD_EDIT}
            conn.execute("""
                INSERT INTO outbox (entity, record_id, op, version, payload)
                VALUES ('data_table', %s, 'upsert', %s, %s)
            """,
            (column_name, row["version"], Jsonb(payload))
            )
    return row

#replication state change waiting in the outbox and the pause switch
def sync_status():
    with connect() as conn:
        outbox = conn.execute("""
            SELECT count(*) AS pending, EXTRACT(EPOCH FROM now() - min(created_at)) AS oldest_seconds
            FROM outbox WHERE processed_at IS NULL
        """).fetchone()
        control = conn.execute("SELECT paused FROM worker_control WHERE id=1").fetchone()

    paused = bool(control and control["paused"])
    pending = outbox["pending"]
    if paused:
        state = "paused"
    elif pending:
        state = "syncing"
    else:
        state ="in_sync"
    return {
        "state": state,
        "paused": paused,
        "pending": pending,
        "oldest_seconds": round(outbox["oldest_seconds"], 1) if pending else None,
    }

#Turn replication True or False
def set_paused(paused):
    with connect() as conn:
        conn.execute("UPDATE worker_control SET paused = %s Where id = 1", (paused,))

#Purchases joined with shops to get in one row a sale with its SQL values
def _sales_from():
    return sql.SQL("FROM {p} JOIN {s} USING (store_id)").format(p=sql.Identifier(config.SQL_PURCHASES), s=sql.Identifier(config.SQL_SHOPS))

#Transaction ID of the sales from SQL values that contain text
def search_sale_ids(text):
    query = sql.SQL("SELECT transaction_id {from_part}").format(from_part=_sales_from())
    params = {}
    if text:
        cond = sql.SQL(" OR ").join(sql.SQL("{} ILIKE %(pattern)s").format(sql.Identifier(c))for c in SALES_COLUMNS)
        query = sql.SQL("{} WHERE {}").format(query, cond)
        params = {"pattern": f"%{text}%"}
    with connect() as conn:
        return [row["transaction_id"] for row in conn.execute(query, params)]

#given sales of SQL values as transaction_id: row
def get_sales(transaction_ids):
    if not transaction_ids:
        return{}
    query = sql.SQL("""
        SELECT {p}.*, store_name, country, region, city {from_part} WHERE transaction_id = ANY(%(ids)s)
    """).format(p=sql.Identifier(config.SQL_PURCHASES), from_part=_sales_from())
    with connect() as conn:
        return {row["transaction_id"]: row for row in conn.execute(query, {"ids":list(transaction_ids)})}

# Make value strable as JSON in the outbox
def _json_value(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value

# update the PostreSQL  part of the sale 
def update_sale(transaction_id, expected_version, changes):
    table = sql.Identifier(config.SQL_PURCHASES)
    with connect() as conn:
        current = conn.execute( sql.SQL("SELECT * FROM {} WHERE transaction_id = %s FOR UPDATE").format(table),(transaction_id,)).fetchone()
        if current is None or current["version"] != expected_version:
            raise VersionConflict(f"{transaction_id}: not found or {expected_version} out of date")

        changes = dict(changes)
        if RECALC_COLUMNS & changes.keys():
            new = {**current, **changes}
            sales = (Decimal(new["quantity"]) * new["unit_price"] * (1 - new["discount_percentage"] / 100)).quantize(Decimal("0.01"))
            changes["sales_amount"] = sales
            changes["profit"] = sales - new["cost_amount"]

        set_parts = sql.SQL(", ").join(sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in changes)
        row = conn.execute(sql.SQL("""
            UPDATE {table} SET {set_parts}, version = version + 1, updated_at = now() WHERE transaction_id = %(transaction_id)s AND version = %(expected_version)s RETURNING *
        """).format(table=table, set_parts=set_parts), {**changes, "transaction_id": transaction_id, "expected_version":expected_version}
        ).fetchone()

        payload = {c.lower(): _json_value(row[c.lower()]) for c in config.BOTH_DB if c != "Transaction_ID"}
        conn.execute("""
            INSERT INTO outbox (entity, record_id, op, version, payload)
            VALUES ('purchases', %s, 'upsert', %s, %s)
        """, (transaction_id, row["version"], Jsonb(payload)))
    return row

