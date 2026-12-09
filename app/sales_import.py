import csv
import re
from collections import Counter, defaultdict
from decimal import Decimal
from datetime import date, time

import psycopg
from psycopg import sql
from pymongo import ReplaceOne

from app import config
from app.nosqldb import get_db

STORE_COLUMNS = ["Store_Name", "Country", "Region", "City"]

CATEGORY_COLUMNS = ["Customer_Gender","Customer_Segment","Product_Category","Sales_Channel","Order_Status","Payment_Method","Shipping_Method","Return_Flag","Return_Reason","Region","Country","City","Store_Name"]

INTEGER_COLUMNS = ["Customer_Age","Delivery_Days","Quantity","Order_Year","Inventory_Level"]

DECIMAL_COLUMNS = ["Unit_Price","Discount_Percentage","Cost_Amount","Profit","Sales_Amount","Customer_Rating"]

SQL_PURCHSE_COLUMNS = config.BOTH_DB + [c for c in config.SQL_DB if c not in STORE_COLUMNS]

BATCH_SIZE = 1000

#Read the CSV file. Empty lines are skipped
def read_rows(csv_path):
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = set(config.EVERYTHING) - set(reader.fieldnames)
        if missing:
            raise SystemExit(f"CSV is missing columns:{missing}")
        return [{k: (v or "").strip() for k, v in row.items()} for row in reader]

#Skip identical copies, If different values but same ID something is wrong
def rm_duplicates(rows):
    unique = {}
    skipped = 0
    for row in rows:
        tid = row["Transaction_ID"]
        if tid not in unique:
            unique[tid] = row
        elif unique[tid] == row:
            skipped += 1
        else:
            raise SystemExit(f"{tid} appears twice")
    return list(unique.values()), skipped

#Making the spelling the same 
def key_spelling(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())

#Change the spelling to the most common type amongs the values
def copy_spelling(rows):
    changed = 0
    for column in CATEGORY_COLUMNS:
        counts = Counter(r[column] for r in rows if r[column])
        common = {}
        for value, _ in counts.most_common():
            common.setdefault(key_spelling(value), value)
        for r in rows:
            if r[column]:
                fixed = common[key_spelling(r[column])]
                if fixed != r[column]:
                    r[column] = fixed
                    changed += 1
    return changed

#The most common value that is not empty per key
def common_per_key(rows, key, column):
    counts = defaultdict(Counter)
    for r in rows:
        if r[column]:
            counts[r[key]][r[column]] += 1
    return {k: c.most_common(1)[0][0] for k, c in counts.items()}

#
def consist(rows):
    changed = 0
    for column in STORE_COLUMNS:
        common = common_per_key(rows, "Store_ID", column)
        for r in rows:
            if r[column] != common[r["Store_ID"]]:
                r[column] = common[r["Store_ID"]]
                changed += 1
    names = common_per_key(rows, "Product_ID", "Product_Name")
    for r in rows:
        if r["Product_Name"] != names.get(r["Product_ID"], r["Product_Name"]):
            r["Product_Name"] = names[r["Product_ID"]]
            changed += 1
    return changed

# Text to date, time and numbers.
def convert_types(rows):
    for r in rows:
        for c in INTEGER_COLUMNS:
            r[c] = int(float(r[c])) if r[c] else None
        for c in DECIMAL_COLUMNS:
            r[c] = Decimal(r[c]) if r[c] else None
        r["Order_Date"] = date.fromisoformat(r["Order_Date"])
        r["Order_Time"] = time.fromisoformat(r["Order_Time"])
        for c in config.EVERYTHING:
            if r[c] == "":
                r[c] = None

#Write data into SQL (shared and SQL olnly)
def write_postgres(rows):
    shops = {}
    for r in rows:
        shops[r["Store_ID"]] = {c.lower(): r[c] for c in ["Store_ID"] + STORE_COLUMNS}

    shop_table = sql.Identifier(config.SQL_SHOPS)
    purchase_table = sql.Identifier(config.SQL_PURCHASES)

    shop_insert = sql.SQL("""
        INSERT INTO {table} (store_id, store_name, country, region, city) VALUES (%(store_id)s,%(store_name)s, %(country)s, %(region)s, %(city)s) ON CONFLICT (store_id) DO UPDATE SET store_name = EXCLUDED.store_name, country =EXCLUDED.country, region = EXCLUDED.region, city = EXCLUDED.city
    """).format(table=shop_table)
    columns = [c.lower() for c in SQL_PURCHSE_COLUMNS]
    purchase_insert = sql.SQL("""
        INSERT INTO {table} ({columns}) VALUES ({values}) ON CONFLICT (transaction_id) DO UPDATE SET {updates}, version = 1, updated_at = now()
    """).format(
        table=purchase_table,
        columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
        values=sql.SQL(", "). join(map(sql.Placeholder, columns)),
        updates = sql.SQL(", ").join(sql.SQL("{c} = EXCLUDED.{c}").format(c=sql.Identifier(c)) for c in columns if c != "transaction_id")
    )

    with psycopg.connect(config.POSTGRES_URL) as conn:
        #if reset:
            #conn.execute(sql.SQL("TRUNCATE {}, {}").format(purchase_table, shop_table))
        with conn.cursor() as cur:
            cur.executemany(shop_insert, list(shops.values()))
            cur.executemany(purchase_insert, [{c.lower(): r[c] for c in SQL_PURCHSE_COLUMNS} for r in rows])


def to_mongo(value):
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value,Decimal):
        return float(value)
    return value

# Write for Mongo (shared and mongo only)
def write_mongo(rows):
    collection = get_db()[config.MONGO_PURCHASES]
    operations = []
    for r in rows:
        doc ={
            "shared":{c.lower(): to_mongo(r[c]) for c in config.BOTH_DB if c != "Transaction_ID"},
            **{c.lower(): to_mongo(r[c]) for c in config.NOSQL_DB},
            "sql_version": 1,
            "doc_version": 1,
        }
        operations.append(ReplaceOne({"_id": r["Transaction_ID"]}, doc, upsert=True))
    for start in range(0, len(operations), BATCH_SIZE):
        collection.bulk_write(operations[start:start +BATCH_SIZE],ordered=False)


def printer():
    with psycopg.connect(config.POSTGRES_URL) as conn:
        shops = conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(config.SQL_SHOPS))).fetchone()[0]
        purchases = conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(config.SQL_PURCHASES))).fetchone()[0]
        documents = get_db()[config.MONGO_PURCHASES].count_documents({})
        print(f" PostgreSQL: {purchases} purchases, {shops} shops")
        print(f"MongoDB: {documents} purchases")

# Record values that are strange 
def wierd_stuff(rows):
    found = Counter()
    for r in rows:
        q, price, disc = r["Quantity"], r["Unit_Price"],r["Discount_Percentage"]
        if q is not None and q <= 0:
            found["quantity 0 or negative"] +=1
        if disc is not None and disc > 100:
            found["discount over 100%"] +=1
        if r["Customer_Age"] is not None and not 16 <= r["Customer_Age"] <= 100:
            found["Customer age under 16 and over 100"] += 1
        if None not in (q,price,disc):
            expected = (q*price*(1-disc/100)).quantize(Decimal("0.01"))
            if abs(expected - r["Sales_Amount"])>Decimal("0.02"):
                found["Sales_Amount differs from its formula"] += 1
        if abs(r["Sales_Amount"]- r["Cost_Amount"]-r["Profit"])>Decimal("0.02"):
            found["Profit differs from Sales -Costs"] += 1
    return found

def main():
    print("yeay")
    config.validate_ownership()

    rows = read_rows("data/Sales_transactions_2022_2025.csv")
    print(f"Rows read: {len(rows)}")
    rows, skipped = rm_duplicates(rows)
    print(f"Duplicate ropws skipped: {skipped}")
    print(f"Spelling changed: {copy_spelling(rows)}")
    print(f"Store and product values changed: {consist(rows)}")
    convert_types(rows)
    print("Anomalies:")
    for name, count in wierd_stuff(rows).items():
        print(f" {name}: {count}")

    
    write_postgres(rows)
    write_mongo(rows)
    printer()






if __name__== "__main__":
    main()