from app.db.connections import get_postgres_engine
from app.models import Base

def create_tables():
    engine = get_postgres_engine()

    print("Checking PostgreSQL connection...")

    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")

    print("PostgreSQL connected successfully.")

    print("Creating missing tables...")

    Base.metadata.create_all(bind=engine)

    print("Table creation completed.")

    print("Registered tables:")
    for table_name in Base.metadata.tables.keys():
        print(f"- {table_name}")

if __name__ == "__main__":
    create_tables()