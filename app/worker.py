import time
import psycopg
from psycopg.rows import dict_row
from pymongo import WriteConcern
from pymongo.errors import DuplicateKeyError, PyMongoError
from app import config
from app.nosqldb import get_db

# The replication worker. Copies changes from PostgreSQL to MongoDB


#Keys must match the entity names in replication.sql
ENTITY_COL = {
    "data_table": config.MONGO_DATATABLE
}
#Where outbox entity goes in MongoDB
BATCH_SIZE = 100
ENTITY_TARGETS = {
    "data_table": (config.MONGO_DATATABLE, ""),
    "purchases": (config.MONGO_PURCHASES, "shared.")
}

# return true if user paused replication
def is_paused(conn):
    row = conn.execute("SELECT paused FROM worker_control WHERE id = 1").fetchone()
    return bool(row and row["paused"])

# Outbox event to MongoDB
def apply_event(db, event):
    coll = db[ENTITY_COL[event["entity"]]].with_options(write_concern=WriteConcern("majority"))

    if event["op"] == "delete":
        coll.delete_one({"_id": event["record_id"]})
        return

    try:
        coll.update_one(
            {"_id": event["record_id"], "sql_version": {"$lt": event["version"]}},
            {"$set":{**event["payload"], "sql_version": event["version"]}},
            upsert=True,
        )
    except DuplicateKeyError:
        pass

#Returns how many events were handeled
def process_batch(conn, db):
    with conn.transaction():
        events = conn.execute("""
            SELECT id, entity, record_id, op, version, payload FROM outbox WHERE processed_at IS NULL ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED
    """, (BATCH_SIZE,)).fetchall()

        for event in events:
            apply_event(db, event)
            conn.execute("UPDATE outbox SET processed_at = now() WHERE id = %s", (event["id"],))
    return len(events)

#Main loop where timed check for the outbox untill stoped
def run():
    db = get_db()
    with psycopg.connect(config.POSTGRES_URL, autocommit =True, row_factory=dict_row) as conn:
        print("Worker started.")
        while True:
            try:
                if is_paused(conn):
                    time.sleep(config.WORKER_TIME)
                    continue
                handeled = process_batch(conn, db)
                if handeled:
                    print(f"Replicated {handeled} change")
                else:
                    time.sleep(config.WORKER_TIME)
            except PyMongoError as error:
                print(f"MongoDB error {error}")
                time.sleep(5)

#Apply one otbox event to MongoDB
def apply_event(db, event):
    collection_name ,prefix = ENTITY_TARGETS[event["entity"]]
    collection = db[collection_name].with_options(write_concern=WriteConcern("majority"))
    if event["op"] == "delete":
        collection.delete_one({"_id": event["record_id"]})
        return

    new_values = {prefix + field: value for field, value in event["payload"].items()}

    if event["entity"] == "purchses" and event["payload"].get("order_date"):
        new_values["order_year"] = int(event["payload"]["order_date"][:4])

    try:
        collection.update_one(
            {"_id": event["record_id"], "sql_version": {"$lt": event["version"]}}, {"$set": {**new_values, "sql_version": event["version"]}},upsert=True
        )
    except DuplicateKeyError:
        pass

if __name__ =="__main__":
    try:
        run()
    except KeyboardInterrupt:
        print("worker stopped")