"""A deliberately limited HTTP fixture used only by the controlled-local adapter."""

from fastapi import FastAPI, Response

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

OPENAPI_FIXTURE = {
    "openapi": "3.1.0",
    "info": {"title": "Controlled Local API Fixture", "version": "1.0.0"},
    "paths": {
        "/health": {
            "get": {
                "responses": {
                    "200": {"description": "Fixture health response"},
                }
            }
        }
    },
}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/web/config")
def web_config() -> Response:
    response = Response(
        content="<html><title>Controlled local fixture</title></html>",
        media_type="text/html",
        headers={
            "Allow": "GET, HEAD, OPTIONS",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        },
    )
    response.set_cookie("fixture_session", "controlled-local-only")
    return response


@app.get("/api/openapi.json")
def openapi_document() -> dict[str, object]:
    return OPENAPI_FIXTURE
