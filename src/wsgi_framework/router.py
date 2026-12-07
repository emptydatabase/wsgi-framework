import inspect
import re
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Callable
from functools import wraps
from inspect import Parameter
from itertools import product
from re import Pattern

from .exceptions import NotFound, MethodNotAllowed, NotAcceptable, BadRequest
from .request import request
from .response import Response
from .utils import split_header


class RouterABC[T](ABC):
    @abstractmethod
    def accept(self) -> T:
        ...


class Router(RouterABC[Response]):
    def __init__(self):
        self._endpoints: dict[str, dict[str, dict[str | None, Callable]]] = defaultdict(lambda: defaultdict(dict))
        self._patterns: dict[str, Pattern[str]] = {}

    def endpoint(
            self,
            path: str,
            method: str | list[str] = "GET",
            content_type: str | list[str] | None = None
    ):
        def decorator(function):
            endpoint = wrap_endpoint(function)
            if path not in self._patterns:
                self._patterns[path] = re.compile(path)
            if isinstance(method, list):
                methods = method
            else:
                methods = [method]
            if isinstance(content_type, list):
                content_types = content_type
            else:
                content_types = [content_type]

            for m, ct in product(methods, content_types):
                if ct in self._endpoints[path][m]:
                    raise ValueError
                self._endpoints[path][m][ct] = endpoint

            return function

        return decorator

    def accept(self) -> Response:
        # Route
        for path, path_endpoints in self._endpoints.items():
            match = self._patterns[path].fullmatch(request.path)
            if match:
                break
        else:
            raise NotFound

        method_endpoints = path_endpoints.get(request.method)
        if method_endpoints is None:
            raise MethodNotAllowed

        for accept in [*split_header(request.headers.get("Accept")), None]:
            endpoint = method_endpoints.get(accept)
            if endpoint:
                break
        else:
            raise NotAcceptable

        # Run
        result = endpoint(*match.groups())

        # Wrap response
        response = Response.from_any(result)
        if accept:
            response.headers["Content-Type"] = accept
        return response


def wrap_endpoint(endpoint):
    @wraps(endpoint)
    def wrapper(*args):
        iter_params = iter(parameters.values())
        parsed_args = (
            cast(item, next(iter_params).annotation)
            for item in args
        )
        return endpoint(*parsed_args)

    parameters = inspect.signature(endpoint).parameters
    return wrapper


def cast(value, annotation):
    if annotation is Parameter.empty:
        return value
    elif isinstance(annotation, type):
        if issubclass(annotation, str):
            return value
        elif issubclass(annotation, int):
            return int(value)
    raise NotImplementedError
