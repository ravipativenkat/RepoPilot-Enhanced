"""RepoPilot FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api import activity, automation, directories, github, projects, reports, security, system, tasks, team
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.paths import PathNotAllowed
from app.core.redaction import redact_text
from app.core.security import LocalRequestGuardMiddleware
from app.database.session import init_db
from app.github.service import GitHubError
from app.repository.automation import PlanError
from app.repository.git import GitError
from app.security.service import SecurityBlocked
from app.services.policy import ConfirmationRequired
from app.services.workflow import WorkflowError

logger = get_logger("main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    init_db()
    logger.info("RepoPilot backend started (version %s)", __version__)
    yield
    logger.info("RepoPilot backend stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="RepoPilot API",
        version=__version__,
        description="Local-first developer productivity platform API.",
        debug=False,
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(LocalRequestGuardMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-RepoPilot-Client", "X-API-Token"],
    )

    @app.exception_handler(SecurityBlocked)
    async def security_blocked_handler(_request: Request, exc: SecurityBlocked):
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc), "code": "security_blocked", "findings": exc.findings, "scan_id": exc.scan_id},
        )

    @app.exception_handler(ConfirmationRequired)
    async def confirmation_handler(_request: Request, exc: ConfirmationRequired):
        return JSONResponse(status_code=400, content={"detail": str(exc), "code": "confirmation_required"})

    @app.exception_handler(PlanError)
    async def plan_error_handler(_request: Request, exc: PlanError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "code": "plan_error"})

    @app.exception_handler(WorkflowError)
    async def workflow_error_handler(_request: Request, exc: WorkflowError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(GitHubError)
    async def github_error_handler(_request: Request, exc: GitHubError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(GitError)
    async def git_error_handler(_request: Request, exc: GitError):
        return JSONResponse(status_code=502, content={"detail": redact_text(str(exc)), "code": "git_error"})

    @app.exception_handler(PathNotAllowed)
    async def path_handler(_request: Request, exc: PathNotAllowed):
        return JSONResponse(status_code=403, content={"detail": str(exc), "code": "path_not_allowed"})

    @app.exception_handler(PermissionError)
    async def permission_handler(_request: Request, exc: PermissionError):
        return JSONResponse(status_code=403, content={"detail": str(exc), "code": "not_allowed"})

    @app.exception_handler(ValueError)
    async def value_error_handler(_request: Request, exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc), "code": "bad_request"})

    prefix = "/api/v1"
    from app.api import integration

    for module in (system, directories, projects, automation, security, github, activity, integration, team, tasks, reports):
        app.include_router(module.router, prefix=prefix)
    return app


app = create_app()
