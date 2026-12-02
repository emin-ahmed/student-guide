"""python -m app.db.init_db  -- applies schema.sql to DATABASE_URL."""
from app.db.models import apply_schema, engine

if __name__ == "__main__":
    apply_schema(engine)
    print("schema applied")
