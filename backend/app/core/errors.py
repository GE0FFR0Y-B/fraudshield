"""Erreurs applicatives : le code est stable, la traduction est faite côté interface."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("fraudshield")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str | None = None, **params):
        self.status, self.code, self.message, self.params = status, code, message or code, params
        super().__init__(code)


def _body(code: str, message: str | None = None, **extra) -> dict:
    return {"error": {"code": code, "message": message or code, **extra}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(_body(exc.code, exc.message, params=exc.params), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in e["loc"][1:]) or str(e["loc"][0]), "type": e["type"]}
                  for e in exc.errors()]
        return JSONResponse(_body("validation_error", "Invalid request", fields=fields), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = {401: "not_authenticated", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
                413: "file_too_large", 429: "too_many_requests"}.get(exc.status_code, "http_error")
        return JSONResponse(_body(code, str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("Unhandled error")  # détails dans les logs, jamais dans la réponse
        return JSONResponse(_body("internal_error", "Internal server error"), status_code=500)
