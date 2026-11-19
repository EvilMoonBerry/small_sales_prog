import psycopg
from pymongo import MongoClient

from app import config

def confirm_postgres():
    with psycopg.connect(config.POSTGRES_URL) as conn:
        version = conn.execute("select version()").fetchone()[0]
    print("PostgreSQL OK:", version.split(" on ") [0])

def confirm_mongo():
    client = MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=5000)
    try:
        hello = client.admin.command("hello")
        version = client.server_info()["version"]
        print(f"MONGODB OK: {version}, replica {hello.get('setName')},")
        print(f"primary={hello.get('isWritablePrimary')}")
    finally:
        client.close()

if __name__ == "__main__":
    ok = True
    for confirmation in (confirm_postgres, confirm_mongo):
        try:
            confirmation()
        except Exception as error:
            ok = False
            print(f"{confirmation.__name__} fail: {error}")
    raise SystemExit(0 if ok else 1)