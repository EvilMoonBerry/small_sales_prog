from fastapi import FastAPI
from app import config, sqldb

app = FastAPI(title="small sales program SQL and NiSQL data")

#Check if API running
@app.get("/api/health")
def health():
    return {"status ": "ok"}

#Which datbase owns what and what can be edited safely
@app.get("/api/schema")
def schema():
    return{"SQL": config.SQL_DB, "NoSQL": config.NOSQL_DB, "both": config.BOTH_DB, "Editable": sqldb.FIELD_EDIT,}