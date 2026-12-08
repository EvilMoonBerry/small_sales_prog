import csv
import psycopg
from psycopg import sql
from app import config
from app.nosqldb import get_db, start_mongo_tables


#Read the CSV file. Empty lines are skipped
def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        data = []
        for row in csv.DictReader(f):
            if not row.get("Column_Name"):
                continue
            data.append({
                "column_name": row["Column_Name"].strip(),
                "description": row["Description"],
                "data_type": row["Data_Type"],
                "example_value": row["Example_Value"],
                "business_meaning": row["Business_Meaning"]
            })
    return data

# Write SQL only and shared rows to PostgreSQL
def write_postgres(data):
    table = sql.Identifier(config.SQL_DATATABLE)
    insert = sql.SQL("""
        INSERT INTO {table} (column_name, description, data_type, example_value, business_meaning, storage)
        VALUES (%(column_name)s, %(description)s, %(data_type)s, %(example_value)s, %(business_meaning)s, %(storage)s)
        ON CONFLICT (column_name) DO UPDATE SET
            description = EXCLUDED.description,
            data_type = EXCLUDED.data_type,
            example_value = EXCLUDED.example_value,
            business_meaning = EXCLUDED.business_meaning,
            storage = EXCLUDED.storage
    """).format(table=table)
    with psycopg.connect(config.POSTGRES_URL) as conn:
        for d in data:
            if d["storage"] in ("sql", "both"):
                conn.execute(insert, d)

# Write the NoSQL only and shared row to MongoDB
def write_mongo(data):
    table = get_db()[config.MONGO_DATATABLE]
    for d in data:
        if d["storage"] in ("nosql", "both"):
            doc = {k: v for k, v in d.items() if k != "column_name"}
            if d["storage"] == "both":
                doc["sql_version"] = 1
            else:
                doc["doc_version"] =1
            table.replace_one({"_id": d["column_name"]}, doc, upsert=True)

# Print how many rows are in databases for check up
def printer():
    with psycopg.connect(config.POSTGRES_URL) as conn:
        rows = conn.execute(
            sql.SQL("SELECT storage, count(*) FROM {} GROUP BY storage").format(sql.Identifier(config.SQL_DATATABLE))
        ).fetchall()
    tabels = get_db()[config.MONGO_DATATABLE]
    print("PostgreSQL: ", dict(rows))
    print("MongoDB: ",{s: tabels.count_documents({"storage": s}) for s in ("nosql", "both")})

# Stop if csv does not contain the 36 columns that are in map
def row_checker(data):
    names = {d["column_name"] for d in data}
    excepted = set(config.EVERYTHING)
    if len(data) !=36:
        raise SystemExit (f"Got {len(data)}")
    if names != excepted:
        raise SystemExit(f"NOT in CSV: {excepted - names} . not in map:{names- excepted}")


def main():
    config.validate_ownership()
    start_mongo_tables()
    data = read_csv("data/sales_data_dictionary.csv")
    row_checker(data)

    for d in  data:
        d["storage"] = config.owner_of(d["column_name"])

    write_postgres(data)
    write_mongo(data)
    printer()




if __name__ == "__main__":
    main()