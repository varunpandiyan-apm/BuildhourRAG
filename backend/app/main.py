from app.api import chat, meta
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.ratelimit import RateLimitMiddleware, SlidingWindowLimiter
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="HDFC Mutual Fund FAQ Assistant",
        description="Facts-only FAQ assistant over official Groww pages. No investment advice.",
        version="0.1.0",
    )

    # Phase 9: abuse protection for the only expensive endpoint. Health checks
    # are intentionally exempt so platform probes never get a 429.
    limiter = SlidingWindowLimiter(settings.rate_limit_per_min)
    app.state.rate_limiter = limiter
    app.add_middleware(RateLimitMiddleware, limiter=limiter)

    # Added last so CORS wraps the limiter and 429s still carry CORS headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        # The browser reads this on a 429 to show "try again in Ns".
        expose_headers=["Retry-After"],
    )

    app.include_router(meta.router, prefix="/api")
    app.include_router(chat.router, prefix="/api")

    return app


app = create_app()
