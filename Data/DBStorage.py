import os
import sqlite3

from flask import g, has_app_context

from Data.DataStorage import DataStorage
from Data.storage_errors import ConstraintError


# SQLite version of DataStorage. Inside a web request each request gets its own
# connection (closed by close() at the end of the request); outside one, such as in
# tests or the seed script, one connection is kept and reused.
class DBStorage(DataStorage):
    def __init__(self, db_path: str, schema_path: str) -> None:
        super().__init__("sqlite")
        self.db_path = db_path
        self.schema_path = schema_path
        self.__connection = None

    def __connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def connection(self) -> sqlite3.Connection:
        if has_app_context():
            if "omnimics_db" not in g:
                g.omnimics_db = self.__connect()
            return g.omnimics_db
        if self.__connection is None:
            self.__connection = self.__connect()
        return self.__connection

    # called when a web request ends; anything not committed is discarded
    def close(self, _error=None) -> None:
        connection = g.pop("omnimics_db", None) if has_app_context() else None
        if connection is not None:
            connection.close()

    def close_shared(self) -> None:
        if self.__connection is not None:
            self.__connection.close()
            self.__connection = None

    # creates the tables if the database file doesn't exist yet
    def create_schema(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        try:
            with open(self.schema_path, encoding="utf-8") as f:
                connection.executescript(f.read())
            connection.commit()
        finally:
            connection.close()

    def execute(self, sql: str, params: tuple = ()) -> int:
        try:
            return self.connection().execute(sql, params).lastrowid
        except sqlite3.IntegrityError as e:
            raise ConstraintError(str(e)) from e

    def execute_many(self, sql: str, rows: list) -> None:
        try:
            self.connection().executemany(sql, rows)
        except sqlite3.IntegrityError as e:
            raise ConstraintError(str(e)) from e

    def query_all(self, sql: str, params: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.connection().execute(sql, params).fetchall()]

    def query_one(self, sql: str, params: tuple = ()) -> dict | None:
        row = self.connection().execute(sql, params).fetchone()
        return dict(row) if row else None

    def query_scalar(self, sql: str, params: tuple = ()):
        row = self.connection().execute(sql, params).fetchone()
        return row[0] if row else None

    def commit(self) -> None:
        self.connection().commit()

    def rollback(self) -> None:
        self.connection().rollback()
