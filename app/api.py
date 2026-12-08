from fastapi import FastAPI, HTTPException, Query
from app import config, sqldb, nosqldb
from typing import Literal
from pydantic import BaseModel
from app.sqldb import VersionConflict


app = FastAPI(title="small sales program SQL and NiSQL data")

COLUMN_NAMES = {c.lower():c for c in config.EVERYTHING}

#Check if API running
@app.get("/api/health")
def health():
    return {"status ": "ok"}

#Which datbase owns what and what can be edited safely
@app.get("/api/schema")
def schema():
    return{"SQL": config.SQL_DB, "NoSQL": config.NOSQL_DB, "both": config.BOTH_DB, "Editable": sqldb.FIELD_EDIT,}

# search data from databases. Mtched_shows where the search was found
@app.get("/api/search")
def search(q: str ="", scope: Literal["all", "sql", "nosql"]= "all"):

    results = {}
    def combine(row,source):
        key=row["column_name"]
        if key not in results:
            results[key]={
                "column_name": key,
                "storage": row["storage"],
                "matched_in":[],
                "values":{field: row.get(field) for field in sqldb.FIELD_EDIT},
            }
        results[key]["matched_in"].append(source)

    if scope in ("all", "sql"):
        for row in sqldb.search_row(q):
            combine(row,"sql")
    if scope in ("all", "nosql"):
        for row in nosqldb.search_row(q):
            combine(row, "nosql")
    rows = sorted(results.values(), key=lambda r: r["column_name"])
    return{"query":q, "scope":scope, "count":len(rows), "results":rows}


#one row that has each databases cpy shown separately
@app.get("/api/rows/{column_name}")
def get_row(column_name: str):
    sql_row =sqldb.get_table_row(column_name)
    nosql_row = nosqldb.get_row(column_name)
    if sql_row is None and nosql_row is None:
        raise HTTPException(status_code=404, detail=f"no rows called {column_name}")

    def copy_of(row, versio_field):
        if row is None:
            return None
        return{"version": row.get(versio_field), "values": {field: row.get(field) for field in sqldb.FIELD_EDIT},}

    storage = (sql_row or nosql_row)["storage"]
    sql_copy = copy_of(sql_row, "version")
    nosql_copy=copy_of(nosql_row, "sql_version" if storage == "both" else "doc_version")

    in_sync = None
    if sql_copy and nosql_copy:
        in_sync = sql_copy["version"] == nosql_copy["version"]

    return {
        "column_name": column_name,
        "storage": (sql_row or nosql_row)["storage"],
        "sql": sql_copy,
        "nosql": nosql_copy,
        "in_sync": in_sync,
    }


class EditRequest(BaseModel):
    version: int
    changes: dict[str, str]


#edit row in database that owns it. shared rows are replicated to mongo
@app.patch("/api/rows/{column_name}")
def edit_row(column_name: str, edit:EditRequest):
    try:
        storage = config.owner_of(column_name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"no row called {column_name}")
    try:
        if storage in ("sql", "both"):
            sqldb.update_table_row(column_name, edit.version, edit.changes)
        else:
            nosqldb.update_row(column_name, edit.version, edit.changes)
    except VersionConflict:
        raise HTTPException(status_code=409, detail= "some one changed this row already")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return get_row(column_name)

#Status of repliaction state
@app.get("/api/sync-status")
def get_sync_status():
    return sqldb.sync_status()

#Stop copying edits to MongoDB
@app.post("/api/replication/pause")
def pause_replication():
    sqldb.set_paused(True)
    return sqldb.sync_status()

#satrt copying again
@app.post("/api/replication/resume")
def resume_replication():
    sqldb.set_paused(False)
    return sqldb.sync_status()

#PostgreSQl sale row
def sql_sale_value(row):
    return {COLUMN_NAMES[k]: v for k, v in row.items() if k in COLUMN_NAMES}

#MongoDB sale document
def nosql_sale_values(doc):
    flat = {"transaction_id": doc["_id"], **doc.get("shared",{})}
    flat.update({k: v for k, v in doc.items() if k in COLUMN_NAMES})
    return {COLUMN_NAMES[k]: v for k, v in flat.items() if k in COLUMN_NAMES}

#search sale transactions from all data or in one database 
@app.get("/api/sales/search")
def search_sales(q: str="", scope: Literal["all", "sql","nosql"]=all, limit: int = Query(50, ge=1, le=200),offset: int = Query(0, ge=0),):
    sql_ids = set(sqldb.search_sale_ids(q)) if scope in ("all", "sql") else set ()
    nosql_ids = set(nosqldb.search_sales_ids(q)) if scope in ("all","nosql") else set()
    matches = sorted(sql_ids | nosql_ids)

    page = matches[offset:offset + limit]
    sql_rows = sqldb.get_sales(page) if scope in ("all", "sql") else {}
    nosql_docs = nosqldb.get_sales(page) if scope in ("all","nosql") else {}

    result = []
    for tid in page:
        values = {}
        if tid in nosql_docs:
            values.update(nosql_sale_values(nosql_docs[tid]))
        if tid in sql_rows:
            values.update(sql_sale_value(sql_rows[tid]))
        result.append({
            "transaction_id": tid, "matched_in": [name for name, ids in (("sql", sql_ids), ("nosql", nosql_ids)) if tid in ids], "values":values,
        })

    return  {"query": q, "scope": scope, "total": len(matches), "limit": limit, "offset": offset, "results": result}


# one sale, with each database's copy shown separatelly
@app.get("/api/sales/{transaction_id}")
def get_sale(transaction_id: str):
    sql_row = sqldb.get_sales([transaction_id]).get(transaction_id)
    nosql_doc = nosqldb.get_sales([transaction_id]).get(transaction_id)
    if sql_row is None and nosql_doc is None:
        raise HTTPException(status_code=404, detail=f"No sale called {transaction_id}")

    sql_copy = None
    if sql_row is not None:
        sql_copy = {"version": sql_row["version"], "values": sql_sale_value(sql_row)}

    nosql_copy = None
    if nosql_doc is not None:
        nosql_copy = {"version": nosql_doc.get("sql_version"), "values": nosql_sale_values(nosql_doc)}

    in_sync = None
    if sql_copy and nosql_copy:
        in_sync = sql_copy["version"] == nosql_copy["version"]

    return {"transaction_id": transaction_id, "sql": sql_copy, "nosql": nosql_copy, "in_sync": in_sync}