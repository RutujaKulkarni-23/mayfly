from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db import check_db, init_db
from app.routers import meta, orders
from app.schemas import HealthOut, ReadyOut


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Mayfly API", version="0.1.0", lifespan=lifespan)

app.include_router(orders.router)
app.include_router(meta.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    # Never expose DATABASE_URL, SQL, or stack traces in error responses (docs/06 §3).
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/healthz", response_model=HealthOut)
def healthz() -> HealthOut:
    return HealthOut(status="ok")


@app.get("/readyz", response_model=ReadyOut, responses={503: {"model": ReadyOut}})
def readyz() -> JSONResponse | ReadyOut:
    if not check_db():
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unreachable"},
        )
    return ReadyOut(status="ready", database="ok")
# Browser acceptance test
