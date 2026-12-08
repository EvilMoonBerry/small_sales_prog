import re
from pymongo import MongoClient, TEXT, ReturnDocument
from app import config
from app.sqldb import FIELD_EDIT, VersionConflict

FIELD_EDIT = ["description","data_type","example_value","business_meaning"]

_client = None

TABLES = [
    #config.MONGO_CUSTOMERS,
    #config.MONGO_PRODUCTS,
    config.MONGO_PURCHASES,
    config.MONGO_DATATABLE,
]

def get_db():
    global _client
    if _client is None:
        _client = MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=5000)
    return _client[config.MONGO_DB]

def start_mongo_tables():
    db = get_db()
    tables = set(db.list_collection_names())
    for table in TABLES:
        if table not in tables:
            db.create_collection(table)

#Return in MongoDB that contains "text" in its field. Rename _id to match sql
def search_row(text):
    model = {"$regex": re.escape(text), "$options": "i"}
    query = {"$or": [{field:model} for field in FIELD_EDIT]}
    docs = get_db()[config.MONGO_DATATABLE].find(query).sort("_id")
    return [{"column_name": doc.pop("_id"),**doc} for doc in docs]

def get_row(column_name):
    col = get_db()[config.MONGO_DATATABLE].find_one({"_id": column_name})
    if col is None:
        return None
    col["column_name"] = col.pop("_id")
    return col

def update_row(column_name, expected_ver, changes):
    unknown = set(changes) - set(FIELD_EDIT)
    if unknown:
        raise ValueError(f"Cant edit: {unknown}")
    if not changes:
        raise ValueError("Nothing changed")
    doc = get_db()[config.MONGO_DATATABLE].find_one_and_update(
        {"_id": column_name,"storage":"nosql","doc_version": expected_ver},
        {"$set": changes, "$inc": {"doc_version":1}},
        return_document=ReturnDocument.AFTER,
    )
    if doc is None:
        raise VersionConflict(f"{column_name}: not found of {expected_ver} out of date")
    doc["column_name"] = doc.pop("_id")
    return doc

if __name__ == "__main__":
    start_mongo_tables()
    db = get_db()
    for name in TABLES:
        index = [ix["name"] for ix in db[name].list_indexes()]
        print(f"{name}, : {index}")