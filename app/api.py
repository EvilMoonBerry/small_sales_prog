from fastapi import FastAPI, HTTPException
from app import config, sqldb, nosqldb
from typing import Literal
from pydantic import BaseModel
from app.sqldb import VersionConflict

app = FastAPI(title="small sales program SQL and NiSQL data")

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