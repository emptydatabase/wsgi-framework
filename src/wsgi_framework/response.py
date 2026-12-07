import gzip
import http.client
import json
from typing import Any
from wsgiref.headers import Headers

from .exceptions import HTTPError, InternalServerError, NotAcceptable


def get_status_message(status: int, default: str | None = None):
    message = http.client.responses.get(status)
    if message is None:
        if default is None:
            raise InternalServerError
        message = default
    return f"{status} {message}"


class Response:
    @staticmethod
    def from_any(result: Any):
        if isinstance(result, Response):
            return result
        try:
            return Response(200, result)
        except HTTPError as exc:
            return Response.from_error(exc)

    @staticmethod
    def from_error(exc: HTTPError):
        return Response(status=exc.status, body=exc.body, headers=exc.headers)

    def __init__(
            self,
            status: int,
            body: Any = None,
            headers: dict[str, str] | None = None,
    ):
        headers = headers or {}

        self.status = status
        self.headers = Headers(list(headers.items()))

        if body is None:
            self.content = b""
        elif isinstance(body, bytes):
            self.content = body
        elif isinstance(body, str):
            self.content = body.encode()
        elif isinstance(body, (list, dict, tuple)):
            self.content = json.dumps(body).encode()
            if "Content-Type" not in self.headers:
                self.headers["Content-Type"] = "application/json"
        else:
            raise InternalServerError

    def encode(self, accept_encoding: list[str] | None = None):
        accept_encoding = accept_encoding or []
        headers = Headers(list(self.headers.items()))

        if len(accept_encoding) == 0:
            encoded = self.content
        else:
            for encoding in accept_encoding:
                if encoding == "gzip":
                    headers["Content-Encoding"] = "gzip"
                    encoded = gzip.compress(self.content, mtime=0)
                    break
                elif encoding in ("identity", "*"):
                    encoded = self.content
                    break
            else:
                raise NotAcceptable

        headers["Content-Length"] = str(len(encoded))
        return (
            get_status_message(self.status),
            list(headers.items()),
            [encoded]
        )

    def __repr__(self) -> str:
        return f"<Response {self.status}>"
