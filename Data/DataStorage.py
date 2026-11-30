from abc import ABC, abstractmethod


# Interface for where Omnimics stores its data. Managers only talk to this, so the
# SQLite version (DBStorage) can later be swapped for Postgres without touching them.
class DataStorage(ABC):
    def __init__(self, storage_type: str) -> None:
        self.storage_type = storage_type

    # runs one write and returns the new row's id (for INSERTs)
    @abstractmethod
    def execute(self, sql: str, params: tuple = ()) -> int:
        pass

    @abstractmethod
    def execute_many(self, sql: str, rows: list) -> None:
        pass

    # every matching row, as a list of dicts
    @abstractmethod
    def query_all(self, sql: str, params: tuple = ()) -> list[dict]:
        pass

    # the first matching row as a dict, or None
    @abstractmethod
    def query_one(self, sql: str, params: tuple = ()) -> dict | None:
        pass

    # the first column of the first row, or None
    @abstractmethod
    def query_scalar(self, sql: str, params: tuple = ()):
        pass

    @abstractmethod
    def commit(self) -> None:
        pass

    @abstractmethod
    def rollback(self) -> None:
        pass
