"""Upgrade a Phase 1 database to Phase 2 without losing data. Safe to run more than once."""
import shutil
from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateTable
from app import create_app, db
from app.models import Copy

app = create_app()  # create_all() adds the new exchange tables
with app.app_context():
    inspector = inspect(db.engine)
    copy_columns = {c["name"] for c in inspector.get_columns("copy")}
    note_columns = {c["name"] for c in inspector.get_columns("notification")}
    if "owner_id" in copy_columns and "read" in note_columns:
        print("Database is already up to date.")
    else:
        path = db.engine.url.database
        shutil.copy(path, path + ".phase1.bak")
        with db.engine.begin() as conn:
            if "read" not in note_columns:
                conn.execute(text('ALTER TABLE notification ADD COLUMN "read" BOOLEAN NOT NULL DEFAULT 0'))
            if "owner_id" not in copy_columns:
                # SQLite cannot drop NOT NULL, so the copy table is rebuilt.
                ddl = str(CreateTable(Copy.__table__).compile(db.engine))
                conn.execute(text(ddl.replace("CREATE TABLE copy ", "CREATE TABLE copy_new ", 1)))
                columns = "id, book_id, institution_id, condition, status"
                conn.execute(text(f"INSERT INTO copy_new ({columns}) SELECT {columns} FROM copy"))
                conn.execute(text("DROP TABLE copy"))
                conn.execute(text("ALTER TABLE copy_new RENAME TO copy"))
                for index in Copy.__table__.indexes:
                    index.create(conn)
        print(f"Upgraded. Backup saved to {path}.phase1.bak")
