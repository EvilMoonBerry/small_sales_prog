import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app import config

# PostgresSQL access for the data rows

FIELD_EDIT = ["description","data_type","example_value","business_meaning"]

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