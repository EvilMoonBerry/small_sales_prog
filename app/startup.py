import psycopg
from psycopg import sql

from app import config, csv_reader, sales_import
from app.nosqldb import get_db, start_mongo_tables

def sql_count(table):
    with psycopg.connect(config.POSTGRES_URL) as conn:
        return conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()[0]

def main():
    start_mongo_tables()
    db = get_db()

    if sql_count(config.SQL_DATATABLE) == 0 or db[config.MONGO_DATATABLE].count_documents({}) == 0:
        print("Import the data dictionary...")
        csv_reader.main()
    else:
        print("Data dictionary already loaded")

    if sql_count(config.SQL_PURCHASES) == 0 or db[config.MONGO_DATATABLE].count_documents({}) == 0:
        print("Importing the sales transaction...")
        sales_import.main()
    else:
        print("Sales transaction already loaded")


if __name__ == "__main__":
    main()