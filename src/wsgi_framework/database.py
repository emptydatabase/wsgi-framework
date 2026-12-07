import json
import sqlite3
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import MISSING
from pathlib import Path
from sqlite3 import OperationalError
from types import TracebackType
from typing import Any

from .exceptions import NotFound, Conflict
from .model import ModelGroup, Model
from .utils import singleton

CURRENT_TIMESTAMP: int = object()  # type: ignore
AUTOINCREMENT: int = object()  # type: ignore

ctx_db: ContextVar[Database] = ContextVar("ctx_db")
db = singleton(ctx_db)


def init_sqlite():
    sqlite3.register_adapter(list, json.dumps)
    sqlite3.register_adapter(dict, json.dumps)
    sqlite3.register_converter("JSON", json.loads)

    sqlite3.register_adapter(bool, int)
    sqlite3.register_converter("BOOL", lambda data: bool(int(data)))


class Database:
    def __init__(self, models: ModelGroup, path: str | Path, foreign_keys: bool = True):
        self._models = models
        self._path = path
        self._foreign_keys = foreign_keys

    def __enter__(self):
        self._connection = sqlite3.connect(self._path, detect_types=sqlite3.PARSE_DECLTYPES)
        self._cursor = self._connection.cursor()
        if self._foreign_keys:
            self.execute("PRAGMA foreign_keys=ON")
        self.execute("PRAGMA journal_mode=WAL")
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None):
        self._cursor.close()
        self._connection.close()

    def execute(self, sql: str, parameters: Sequence = ()):
        try:
            self._cursor.execute(sql, parameters)
        except OperationalError as exc:
            raise

    def commit(self):
        self._connection.commit()

    def create_tables(self):
        for model in self._models:
            columns = []
            constraints = []

            for name, col in model.__columns__.items():
                if isinstance(col.base_type, type):
                    if issubclass(col.base_type, str):
                        sql_type = "TEXT"
                    elif issubclass(col.base_type, bool):
                        sql_type = "BOOL"
                    elif issubclass(col.base_type, int):
                        sql_type = "INTEGER"
                    elif issubclass(col.base_type, (list, dict)):
                        sql_type = "JSON"
                    else:
                        raise NotImplementedError
                else:
                    raise NotImplementedError

                if isinstance(col.default, type):
                    if issubclass(col.default, list):
                        sql_type += " DEFAULT X'5b5d'"
                    elif issubclass(col.default, dict):
                        sql_type += " DEFAULT X'7b7d'"
                    else:
                        raise NotImplementedError
                elif isinstance(col.default, str):
                    sql_type += f" DEFAULT '{col.default.replace("'", "''")}'"
                elif isinstance(col.default, bool):
                    sql_type += f" DEFAULT {int(col.default)}"
                elif isinstance(col.default, int):
                    sql_type += f" DEFAULT {col.default}"
                elif col.default is CURRENT_TIMESTAMP:
                    sql_type += " DEFAULT CURRENT_TIMESTAMP"
                elif col.default is AUTOINCREMENT:
                    if not col.primary_key:
                        sql_type += " AUTOINCREMENT"
                elif col.default is MISSING:
                    sql_type += " NOT NULL"
                elif col.default is None:
                    pass
                else:
                    raise NotImplementedError

                columns.append(f"{name} {sql_type}")
                if col.references:
                    other_def, other_col = col.references
                    other = self._models[type(other_def)]
                    constraints.append(f"FOREIGN KEY ({name}) REFERENCES {other.__name__}({other_col})")
                if col.primary_key:
                    constraints.append(f"PRIMARY KEY ({name})")
                if col.unique:
                    constraints.append(f"UNIQUE ({name})")

            query = (
                f"CREATE TABLE IF NOT EXISTS {model.__name__}"
                " (" +  ", ".join([*columns, *constraints]) + ")"
            )
            self.execute(query)

    def add[T](self, instance: T) -> T:
        self.insert(instance)
        self.commit()
        return self.select_one(type(instance), rowid=self._cursor.lastrowid)

    def insert(self, instance):
        if not isinstance(instance, Model):
            raise TypeError
        model = type(instance)
        data = {}
        for name in model.__columns__:
            if not hasattr(instance, name):
                continue
            value = getattr(instance, name)
            if value is AUTOINCREMENT:
                continue
            data[name] = value
        query = (
            "INSERT INTO " + model.__name__ +
            " (" + ", ".join(data) + ")"
            " VALUES (" + ", ".join(["?"] * len(data)) + ")"
        )
        self.execute(query, tuple(data.values()))

    def select[T](
            self,
            model: type[T],
            primary_key: Any = None,
            limit: int | None = None,
            rowid: int | None = None,
    ) -> list[T]:
        if not issubclass(model, Model):
            raise TypeError
        where = {}
        if primary_key is not None:
            where[model.__primary_key__.name] = primary_key
        if rowid is not None:
            where["rowid"] = rowid
        if not where:
            raise ValueError
        query = (
            "SELECT " + ", ".join(model.__columns__) +
            " FROM " + model.__name__ +
            " WHERE " + " AND ".join(f"{col} = ?" for col in where)
        )
        if limit is not None:
            query += f" LIMIT {limit}"
        self.execute(query, tuple(where.values()))
        results = self._cursor.fetchall()
        return [
            model(**dict(zip(model.__columns__, row)))
            for row in results
        ]

    def select_one[T](
            self,
            model: type[T],
            primary_key: Any = None,
            rowid: int | None = None
    ) -> T:
        results = self.select(model, primary_key, 2, rowid)
        if len(results) == 0:
            raise NotFound
        elif len(results) == 1:
            return results[0]
        else:
            raise Conflict

    def select_one_or_none[T](self, model: type[T], primary_key: Any) -> T | None:
        results = self.select(model, primary_key, 2)
        if len(results) == 0:
            return None
        elif len(results) == 1:
            return results[0]
        else:
            raise Conflict

    def update(self, instance: object):
        if not isinstance(instance, Model):
            raise TypeError
        model = type(instance)
        columns = {
            col.name: getattr(instance, col.name)
            for col in model.__columns__.values()
        }
        primary_key = columns.pop(model.__primary_key__.name)
        query = (
            "UPDATE " + model.__name__ +
            " SET " + ", ".join(f"{col} = ?" for col in columns) +
            f" WHERE {model.__primary_key__.name} = ?"
        )
        params = [*columns.values(), primary_key]
        self.execute(query, params)
