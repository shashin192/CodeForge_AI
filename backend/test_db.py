from sqlalchemy import text
from app.database.session import engine


def test_database_connection():
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT version(), current_database()")
            )

            version, database = result.fetchone()

            print("\nDatabase connection successful!")
            print("Database:", database)
            print("PostgreSQL:", version)

    except Exception as error:
        print("Database connection failed:", error)
        raise


if __name__ == "__main__":
    test_database_connection()