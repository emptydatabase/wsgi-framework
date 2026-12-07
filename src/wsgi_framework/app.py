from collections.abc import Iterable
from contextlib import contextmanager
from typing import Any
from wsgiref.simple_server import make_server
from wsgiref.types import StartResponse

from .config import AppConfig, ctx_app_config
from .database import Database, ctx_db, ModelGroup, init_sqlite
from .exceptions import HTTPError
from .request import Request, ctx_request
from .response import Response, get_status_message
from .router import Router
from .utils import split_header


class App:
    def __init__(
            self,
            router: Router,
            models: ModelGroup | None = None,
            config: AppConfig | None = None,
            debug: bool = False,
            initialize_sqlite: bool = True,
    ):
        if initialize_sqlite:
            init_sqlite()
        self._router = router
        self._models = models or ModelGroup()
        self._config = config or AppConfig()
        self._models.init()
        self._debug = debug

    def run(self, host: str | None = None, port: int | None = None):
        host = host or "localhost"
        if port is None:
            port = 5000
        with make_server(host, port, self) as http:
            print(f"Serving on http://{host}:{port}")
            print("Ctrl-C to stop")
            try:
                http.serve_forever()
            except KeyboardInterrupt:
                print("Shutting down...")

    def __call__(self, environ: dict[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        try:
            try:
                request = Request.from_environ(environ, self._config.max_content_length)
                response = self.accept(request)
                accept_encodings = split_header(request.headers.get("Accept-Encoding"))
            except HTTPError as exc:
                response = Response.from_error(exc)
                accept_encodings = None
            status, headers, content = response.encode(accept_encodings)
            start_response(status, headers)
            return content
        except Exception as exc:
            start_response(get_status_message(500), [])
            if self._debug:
                raise exc
            return []

    def accept(self, request: Request):
        with self.context():
            token = ctx_request.set(request)
            try:
                return self._router.accept()
            finally:
                ctx_request.reset(token)

    @contextmanager
    def context(self):
        token_config = ctx_app_config.set(self._config)
        with Database(self._models, self._config.database_path) as database:
            token_db = ctx_db.set(database)
            try:
                yield
            finally:
                ctx_db.reset(token_db)
                ctx_app_config.reset(token_config)

    def create_tables(self):
        with Database(self._models, self._config.database_path, foreign_keys=False) as database:
            database.create_tables()
            database.commit()
