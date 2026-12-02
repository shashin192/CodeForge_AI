import logging

from fastapi import FastAPI

from app.config import settings
from app.logging_config import configure_logging
from app.api.repositories import router as repositories_router

configure_logging()

logger = logging.getLogger("codeforge")

app = FastAPI(
    title=settings.APP_NAME,
    description="Repository-Aware Persistent Multi-Agent Software Engineering Assistant",
    version=settings.APP_VERSION,
    debug=settings.DEBUG
)

app.include_router(repositories_router)

@app.on_event("startup")
async def startup_event():
    logger.info("CodeForge AI backend starting...")


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("CodeForge AI backend shutting down...")


@app.get("/")
async def root():
    logger.info("Root endpoint accessed")

    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION
    }