from fastapi import FastAPI
from app import config, sqldb, nosqldb
from typing import Literal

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