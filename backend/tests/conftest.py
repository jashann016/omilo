import os

# Must be set before app.config is imported anywhere.
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_oxieats.db")
