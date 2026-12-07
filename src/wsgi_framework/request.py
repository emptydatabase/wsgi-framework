import json
from contextvars import ContextVar
from dataclasses import dataclass, InitVar, KW_ONLY
from functools import cached_property
from io import BufferedReader
from json import JSONDecodeError
from typing import Any
from urllib.parse import urlsplit, parse_qs, unquote
from wsgiref.headers import Headers
from wsgiref.util import request_uri

from .exceptions import BadRequest, PayloadTooLarge
from .utils import singleton

ctx_request: ContextVar[Request] = ContextVar("ctx_request")
request = singleton(ctx_request)


@dataclass
class Request:
    _: KW_ONLY
    url: str
    method: str = "GET"
    headers_dict: InitVar[dict[str, str] | None] = None
    input: BufferedReader | None = None
    content_type: str = "text/plain"
    content_length: int = 0
    max_content_length: int | None = None

    @staticmethod
    def from_environ(environ: dict[str, Any], max_content_length: int | None = None):
        try:
            content_length = int(environ.get("CONTENT_LENGTH") or "0")
        except ValueError:
            raise BadRequest
        if content_length < 0:
            raise BadRequest
        return Request(
            url=request_uri(environ),
            method=environ["REQUEST_METHOD"],
            headers_dict={
                k[5:].replace("_", "-"): v
                for k, v in environ.items()
                if k.startswith("HTTP_")
            },
            input=environ["wsgi.input"],
            content_type=environ.get("CONTENT_TYPE", "text/plain"),
            content_length=content_length,
            max_content_length=max_content_length
        )

    def __post_init__(self, headers_dict: dict[str, str] | None):
        headers: dict[str, str] = headers_dict or {}
        self.headers = Headers(list(headers.items()))
        split = urlsplit(self.url)
        self.path = unquote(split.path)
        self.query = parse_qs(split.query, keep_blank_values=True)

    @cached_property
    def content(self):
        if self.input:
            content_length = self.content_length
            max_content_length = self.max_content_length

            if max_content_length is not None and content_length > max_content_length:
                raise PayloadTooLarge
            return self.input.read(content_length)
        else:
            return b""

    @cached_property
    def json(self):
        content = self.content
        try:
            return json.loads(content)
        except (JSONDecodeError, UnicodeDecodeError) as exc:
            raise BadRequest from exc
