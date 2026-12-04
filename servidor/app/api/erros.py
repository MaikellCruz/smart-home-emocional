"""Formato único de erro: {"erro": {"codigo", "mensagem", "detalhes"}}."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ErroApi(Exception):
    """Erro de negócio ou de autorização lançado pelas rotas."""

    def __init__(
        self,
        status: int,
        codigo: str,
        mensagem: str,
        detalhes: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(mensagem)
        self.status = status
        self.codigo = codigo
        self.mensagem = mensagem
        self.detalhes = detalhes or []


def _corpo(codigo: str, mensagem: str, detalhes: list[dict[str, Any]]) -> dict[str, Any]:
    return {"erro": {"codigo": codigo, "mensagem": mensagem, "detalhes": detalhes}}


def registrar_tratadores(app: FastAPI) -> None:
    @app.exception_handler(ErroApi)
    async def _erro_api(_: Request, exc: ErroApi) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status, content=_corpo(exc.codigo, exc.mensagem, exc.detalhes)
        )

    @app.exception_handler(RequestValidationError)
    async def _validacao(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Requisição malformada ou fora dos limites → 400 (a especificação reserva 422
        # para regras de negócio, como ROTINA_ALEXA sem nome de rotina).
        detalhes = [
            {
                "campo": ".".join(str(p) for p in erro.get("loc", []) if p != "body"),
                "problema": erro.get("msg", ""),
            }
            for erro in exc.errors()
        ]
        return JSONResponse(
            status_code=400,
            content=_corpo("REQUISICAO_INVALIDA", "A requisição tem campos inválidos.", detalhes),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        codigos = {404: "NAO_ENCONTRADO", 405: "METODO_NAO_PERMITIDO"}
        return JSONResponse(
            status_code=exc.status_code,
            content=_corpo(codigos.get(exc.status_code, "ERRO_HTTP"), str(exc.detail), []),
        )
