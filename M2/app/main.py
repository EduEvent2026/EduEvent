from fastapi import FastAPI

from app.api.routes import router
from app.errors import ErrorResponse, register_error_handlers

app = FastAPI(title="EduEvent – Moduł 2", version="0.1.0")
register_error_handlers(app)
app.include_router(router, prefix="/api/v1", responses={"4XX": {"model": ErrorResponse}})


@app.get("/health", tags=["System"])
def health() -> dict[str, str]:
    return {"status": "ok", "module": "M2"}
