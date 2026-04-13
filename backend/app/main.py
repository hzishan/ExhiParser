from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .core.config import settings
from .routers import vendors, parser

app = FastAPI(
    title="VRM API",
    description="Vendor Relationship Management — NocoDB Backend",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(vendors.router, prefix="/api/v1")
app.include_router(parser.router,  prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok"}
