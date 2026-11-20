from pymongo import MongoClient, TEXT
from app import config

_client = None

TABLES = [
    config.MONGO_CUSTOMERS,
    config.MONGO_PRODUCTS,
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

if __name__ == "__main__":
    start_mongo_tables()
    db = get_db()
    for name in TABLES:
        index = [ix["name"] for ix in db[name].list_indexes()]
        print(f"{name}, : {index}")