from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.config import Settings
from app.errors import GitHubAPIError
from app.github_client import GitHubClient


@pytest.fixture
def settings() -> Settings:
    return Settings(
        github_client_id="test-client-id",
        github_client_secret="test-client-secret",
        app_session_secret="test-session-secret",
        base_url="http://localhost:8000",
        github_api_url="https://api.github.com",
    )


@pytest.fixture
def github_client(settings: Settings) -> GitHubClient:
    return GitHubClient(settings)


@pytest.mark.anyio
async def test_get_commit_success(github_client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    mock_payload = {
        "sha": "6dcb09b5b57875f334f61aebed695e2e4193db5e",
        "html_url": "https://github.com/octocat/Hello-World/commit/6dcb09b5b57875f334f61aebed695e2e4193db5e",
        "commit": {
            "author": {
                "name": "Monalisa Octocat",
                "email": "support@github.com",
                "date": "2011-04-14T16:00:49Z",
            },
            "committer": {
                "name": "Monalisa Octocat",
                "email": "support@github.com",
                "date": "2011-04-14T16:00:49Z",
            },
            "message": "Fix all the bugs",
        },
        "author": {
            "login": "octocat",
            "id": 1,
        },
        "stats": {
            "total": 108,
            "additions": 108,
            "deletions": 0,
        },
        "files": [
            {
                "sha": "bbcd538c8e72b8c175046e27cc8f9f91e0c652f6",
                "filename": "file1.txt",
                "status": "added",
                "additions": 108,
                "deletions": 0,
                "changes": 108,
                "patch": "@@ -0,0 +1,108 @@",
            }
        ],
    }

    recorded_requests: list[httpx.Request] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        recorded_requests.append(request)
        if request.url.path == "/repos/octocat/Hello-World/commits/6dcb09b5b57875f334f61aebed695e2e4193db5e":
            return httpx.Response(200, json=mock_payload)
        return httpx.Response(404, json={"message": "Not Found"})

    transport = httpx.MockTransport(mock_handler)
    original_init = httpx.AsyncClient.__init__

    def mock_init(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", mock_init)

    commit = await github_client.get_commit(
        access_token="gho_test123",
        owner="octocat",
        repo="Hello-World",
        ref="6dcb09b5b57875f334f61aebed695e2e4193db5e",
    )

    assert len(recorded_requests) == 1
    req = recorded_requests[0]
    assert req.method == "GET"
    assert req.url.path == "/repos/octocat/Hello-World/commits/6dcb09b5b57875f334f61aebed695e2e4193db5e"
    assert req.headers["Authorization"] == "Bearer gho_test123"
    assert req.headers["Accept"] == "application/vnd.github+json"

    assert commit["sha"] == "6dcb09b5b57875f334f61aebed695e2e4193db5e"
    assert commit["html_url"] == "https://github.com/octocat/Hello-World/commit/6dcb09b5b57875f334f61aebed695e2e4193db5e"
    assert commit["message"] == "Fix all the bugs"
    assert commit["author_name"] == "Monalisa Octocat"
    assert commit["author_email"] == "support@github.com"
    assert commit["author_date"] == "2011-04-14T16:00:49Z"
    assert commit["author_login"] == "octocat"
    assert commit["stats"] == {"total": 108, "additions": 108, "deletions": 0}
    assert len(commit["files"]) == 1
    assert commit["files"][0]["filename"] == "file1.txt"


@pytest.mark.anyio
async def test_get_commit_with_branch_ref(github_client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    mock_payload = {
        "sha": "abc1234",
        "commit": {
            "author": {"name": "Dev", "email": "dev@example.com", "date": "2026-01-01T00:00:00Z"},
            "message": "Commit on main",
        },
        "author": None,
        "stats": {"total": 5, "additions": 3, "deletions": 2},
    }

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/owner/repo/commits/main":
            return httpx.Response(200, json=mock_payload)
        return httpx.Response(404, json={"message": "Not Found"})

    transport = httpx.MockTransport(mock_handler)
    original_init = httpx.AsyncClient.__init__

    def mock_init(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", mock_init)

    commit = await github_client.get_commit(
        access_token="token_abc",
        owner="owner",
        repo="repo",
        ref="main",
    )

    assert commit["sha"] == "abc1234"
    assert commit["message"] == "Commit on main"
    assert commit["author_name"] == "Dev"
    assert commit["author_email"] == "dev@example.com"
    assert commit["author_login"] is None
    assert commit["stats"] == {"total": 5, "additions": 3, "deletions": 2}


@pytest.mark.anyio
async def test_get_commit_not_found_404(github_client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "No commit found for SHA: non-existent"})

    transport = httpx.MockTransport(mock_handler)
    original_init = httpx.AsyncClient.__init__

    def mock_init(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", mock_init)

    with pytest.raises(GitHubAPIError) as exc_info:
        await github_client.get_commit(
            access_token="test-token",
            owner="owner",
            repo="repo",
            ref="non-existent",
        )

    assert exc_info.value.status_code == 404
    assert "No commit found for SHA: non-existent" in exc_info.value.message


@pytest.mark.anyio
async def test_get_commit_api_error_401(github_client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Bad credentials"})

    transport = httpx.MockTransport(mock_handler)
    original_init = httpx.AsyncClient.__init__

    def mock_init(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", mock_init)

    with pytest.raises(GitHubAPIError) as exc_info:
        await github_client.get_commit(
            access_token="invalid-token",
            owner="owner",
            repo="repo",
            ref="main",
        )

    assert exc_info.value.status_code == 401
    assert "Bad credentials" in exc_info.value.message


@pytest.mark.anyio
async def test_get_commit_network_error(github_client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def mock_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    transport = httpx.MockTransport(mock_handler)
    original_init = httpx.AsyncClient.__init__

    def mock_init(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", mock_init)

    with pytest.raises(GitHubAPIError) as exc_info:
        await github_client.get_commit(
            access_token="token",
            owner="owner",
            repo="repo",
            ref="main",
        )

    assert exc_info.value.status_code == 502
    assert "GitHub request failed." in exc_info.value.message


def test_build_authorization_url(github_client: GitHubClient) -> None:
    url = github_client.build_authorization_url("random-state-123")
    assert "client_id=test-client-id" in url
    assert "state=random-state-123" in url
    assert "scope=repo" in url
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fauth%2Fcallback" in url


@pytest.mark.anyio
async def test_list_repositories(github_client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    mock_payload = [
        {
            "id": 123,
            "name": "repo1",
            "full_name": "octocat/repo1",
            "private": False,
            "html_url": "https://github.com/octocat/repo1",
            "description": "Test Repo",
            "default_branch": "main",
            "owner": {"login": "octocat"},
        }
    ]

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=mock_payload)

    transport = httpx.MockTransport(mock_handler)
    original_init = httpx.AsyncClient.__init__

    def mock_init(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", mock_init)

    repos = await github_client.list_repositories("token")
    assert len(repos) == 1
    assert repos[0]["name"] == "repo1"
    assert repos[0]["owner_login"] == "octocat"
