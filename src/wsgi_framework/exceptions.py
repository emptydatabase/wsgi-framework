from abc import ABC
from typing import Any


class HTTPError(Exception, ABC):
    status: int

    def __init_subclass__(cls, status: int) -> None:
        super().__init_subclass__()
        cls.status = status

    def __init__(self, body: Any = None, headers: dict[str, str] | None = None):
        super().__init__(self.status)
        self.body = body
        self.headers = headers


class BadRequest(HTTPError, status=400):
    ...


class NotFound(HTTPError, status=404):
    ...


class MethodNotAllowed(HTTPError, status=405):
    ...


class NotAcceptable(HTTPError, status=406):
    ...


class Conflict(HTTPError, status=409):
    ...


class PayloadTooLarge(HTTPError, status=413):
    ...


class InternalServerError(HTTPError, status=500):
    ...
