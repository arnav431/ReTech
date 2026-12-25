"""Compose-only provisioning. Production roles are provisioned separately."""
import os
from pathlib import Path
from psycopg import connect, sql

with connect(os.environ["DATABASE_URL"].replace("postgresql+psycopg:", "postgresql:")) as conn:
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname='retech_app'").fetchone():
        conn.execute("CREATE ROLE retech_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
    password = conn.pgconn.encrypt_password(os.environ["APP_DB_PASSWORD"].encode(), b"retech_app", b"scram-sha-256")
    conn.execute(sql.SQL("ALTER ROLE retech_app PASSWORD {}").format(sql.Literal(password.decode())))
    conn.execute(Path("grants.sql").read_text())
