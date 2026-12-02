from app.database.base import Base
from app import models

print("Registered SQLAlchemy tables:")

for table_name in Base.metadata.tables:
    print("-", table_name)

expected = {
    "users",
    "repositories",
    "coding_sessions",
    "messages",
}

actual = set(Base.metadata.tables.keys())

assert expected.issubset(actual), (
    f"Missing tables: {expected - actual}"
)

print("\nAll six models registered successfully!")