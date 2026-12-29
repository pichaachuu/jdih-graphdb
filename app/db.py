import os
from arango import ArangoClient
from dotenv import load_dotenv

load_dotenv()

ARANGO_URL = os.getenv("ARANGO_URL", "http://localhost:8529")
ARANGO_DB = os.getenv("ARANGO_DB", "jdih_ketenagakerjaan")
ARANGO_ROOT_PASSWORD = os.getenv("ARANGO_ROOT_PASSWORD")


def get_db():
    if not ARANGO_ROOT_PASSWORD:
        raise ValueError("ARANGO_ROOT_PASSWORD belum di-set di .env")
    client = ArangoClient(hosts=ARANGO_URL)
    return client.db(ARANGO_DB, username="root", password=ARANGO_ROOT_PASSWORD)
