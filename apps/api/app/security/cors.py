"""Explicit CORS configuration helpers."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings


def configure_cors(app: FastAPI, settings: Settings) -> None:
    """Register explicit CORS policy without wildcard credential combinations."""
    origins = settings.allowed_cors_origins
    if not origins:
        return

    allow_credentials = "*" not in origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            settings.csrf_header_name,
        ],
        expose_headers=["X-Correlation-ID", "Retry-After"],
    )
