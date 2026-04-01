from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse

from app.config import Settings
from app.errors import GitHubAPIError, OAuthConfigurationError
from app.github_client import GitHubClient
from app.models import ErrorResponse, HealthResponse, IssueCreateRequest, IssueResponse, RepoResponse
from app.session_store import SessionStore


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or Settings.from_env()

    app = FastAPI(
        title="GitHub Cloud Connector",
        description="OAuth-based GitHub connector exposing repository and issue actions.",
        version="0.1.0",
    )
    app.state.settings = resolved_settings
    app.state.github_client = GitHubClient(resolved_settings)
    app.state.session_store = _build_session_store(resolved_settings)

    @app.exception_handler(GitHubAPIError)
    async def github_api_error_handler(_: Request, exc: GitHubAPIError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(OAuthConfigurationError)
    async def oauth_configuration_handler(_: Request, exc: OAuthConfigurationError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content={"detail": exc.message})

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Invalid request.", "errors": jsonable_encoder(exc.errors())},
        )

    @app.get("/health", response_model=HealthResponse, tags=["System"])
    async def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.get(
        "/auth/login",
        responses={500: {"model": ErrorResponse}},
        tags=["Auth"],
    )
    async def auth_login(request: Request) -> RedirectResponse:
        settings = _get_settings(request)
        _ensure_oauth_ready(settings)
        state = request.app.state.session_store.create_oauth_state()
        auth_url = request.app.state.github_client.build_authorization_url(state)
        return RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)

    @app.get(
        "/auth/callback",
        responses={400: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
        tags=["Auth"],
    )
    async def auth_callback(
        request: Request,
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
    ) -> JSONResponse:
        settings = _get_settings(request)
        _ensure_oauth_ready(settings)

        if error:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"GitHub authorization failed: {error}")
        if not code:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing authorization code.")
        if not request.app.state.session_store.consume_oauth_state(state):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth state.")

        access_token = await request.app.state.github_client.exchange_code_for_token(code)
        session_token = request.app.state.session_store.create_session_token(access_token)

        response = JSONResponse({"message": "Authentication successful."})
        response.set_cookie(
            key=settings.session_cookie_name,
            value=session_token,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
        )
        return response

    @app.get(
        "/repos",
        response_model=list[RepoResponse],
        responses={401: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
        tags=["Repositories"],
    )
    async def list_repositories(
        request: Request,
        access_token: Annotated[str, Depends(require_access_token)],
    ) -> list[RepoResponse]:
        repos = await request.app.state.github_client.list_repositories(access_token)
        return [RepoResponse.model_validate(repo) for repo in repos]

    @app.get(
        "/repos/{owner}/{repo}/issues",
        response_model=list[IssueResponse],
        responses={
            401: {"model": ErrorResponse},
            403: {"model": ErrorResponse},
            404: {"model": ErrorResponse},
            502: {"model": ErrorResponse},
        },
        tags=["Issues"],
    )
    async def list_issues(
        request: Request,
        owner: str,
        repo: str,
        access_token: Annotated[str, Depends(require_access_token)],
        state: Literal["open", "closed", "all"] = Query(default="open"),
    ) -> list[IssueResponse]:
        issues = await request.app.state.github_client.list_issues(access_token, owner, repo, state)
        return [IssueResponse.model_validate(issue) for issue in issues]

    @app.post(
        "/repos/{owner}/{repo}/issues",
        response_model=IssueResponse,
        responses={
            400: {"model": ErrorResponse},
            401: {"model": ErrorResponse},
            403: {"model": ErrorResponse},
            404: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
            502: {"model": ErrorResponse},
        },
        tags=["Issues"],
    )
    async def create_issue(
        request: Request,
        owner: str,
        repo: str,
        payload: IssueCreateRequest,
        access_token: Annotated[str, Depends(require_access_token)],
    ) -> IssueResponse:
        issue = await request.app.state.github_client.create_issue(
            access_token=access_token,
            owner=owner,
            repo=repo,
            title=payload.title,
            body=payload.body,
        )
        return IssueResponse.model_validate(issue)

    return app


def _build_session_store(settings: Settings) -> SessionStore | None:
    if not settings.app_session_secret:
        return None

    return SessionStore(
        secret_key=settings.app_session_secret,
        oauth_state_ttl_seconds=settings.oauth_state_ttl_seconds,
    )


def _get_settings(request: Request) -> Settings:
    return request.app.state.settings


def _ensure_oauth_ready(settings: Settings) -> None:
    if not settings.oauth_ready:
        raise OAuthConfigurationError(
            "OAuth is not configured. Set GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET, APP_SESSION_SECRET, and BASE_URL."
        )


def require_access_token(
    request: Request,
) -> str:
    settings = _get_settings(request)
    session_store = request.app.state.session_store
    if session_store is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Session store is not configured.",
        )

    session_token = request.cookies.get(settings.session_cookie_name)
    access_token = session_store.get_access_token(session_token)
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Complete the OAuth flow first.",
        )

    return access_token


app = create_app()
