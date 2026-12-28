"""DuckDB helpers: expose the parquet files as SQL tables and run the .sql files."""
import duckdb

from config import DATA_DIR, SQL_DIR

TABLES = ["users", "sessions", "events", "carts", "orders"]


def connect():
    con = duckdb.connect()
    for t in TABLES:
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{DATA_DIR / (t + '.parquet')}')")
    return con


def run_sql_file(con, name):
    """Run sql/<name> and return a pandas DataFrame."""
    return con.execute((SQL_DIR / name).read_text()).df()
