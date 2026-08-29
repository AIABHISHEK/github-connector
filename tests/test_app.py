from __future__ import annotations

import logging

import httpx
import pytest

from app.config import Settings
from app.errors import GitHubAPIError
from app.github_client import GitHubClient


@pytest.fixture
def settings() -> Settings:
    return Settings(
        github_client_id="test_client_id",
        github_client_secret="test_client_secret",
        app_session_secret="test_session_secret",
        base_url="http://localhost:8000",
    )


@pytest.fixture
def client(settings: Settings) -> GitHubClient:
    return GitHubClient(settings)


@pytest.mark.anyio
async def test_list_commits_success(client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_commits_payload = [
        {
            "sha": "abc1234567890",
            "commit": {
                "author": {
                    "name": "Jane Doe",
                    "email": "jane@example.com",
                    "date": "2026-08-29T10:00:00Z",
                },
                "committer": {
                    "name": "Jane Doe",
                    "email": "jane@example.com",
                    "date": "2026-08-29T10:00:00Z",
                },
                "message": "feat: initial commit",
            },
            "author": {
                "login": "janedoe",
            },
            "committer": {
                "login": "janedoe",
            },
            "html_url": "https://github.com/octocat/Hello-World/commit/abc1234567890",
        }
    ]

    captured_request = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_request["method"] = request.method
        captured_request["url"] = str(request.url)
        captured_request["headers"] = dict(request.headers)
        return httpx.Response(200, json=fake_commits_payload)

    transport = httpx.MockTransport(handler)
    original_async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_async_client)

    commits = await client.list_commits(
        access_token="test_token",
        owner="octocat",
        repo="Hello-World",
        page=2,
        per_page=50,
        sha="main",
        path="src/",
        author="janedoe",
        since="2026-01-01T00:00:00Z",
        until="2026-08-01T00:00:00Z",
    )

    assert len(commits) == 1
    assert commits[0]["sha"] == "abc1234567890"
    assert commits[0]["message"] == "feat: initial commit"
    assert commits[0]["author_name"] == "Jane Doe"
    assert commits[0]["author_email"] == "jane@example.com"
    assert commits[0]["author_date"] == "2026-08-29T10:00:00Z"
    assert commits[0]["author_login"] == "janedoe"
    assert commits[0]["committer_name"] == "Jane Doe"
    assert commits[0]["committer_email"] == "jane@example.com"
    assert commits[0]["committer_date"] == "2026-08-29T10:00:00Z"
    assert commits[0]["committer_login"] == "janedoe"
    assert commits[0]["html_url"] == "https://github.com/octocat/Hello-World/commit/abc1234567890"

    assert "https://api.github.com/repos/octocat/Hello-World/commits" in captured_request["url"]
    assert "page=2" in captured_request["url"]
    assert "per_page=50" in captured_request["url"]
    assert "sha=main" in captured_request["url"]
    assert "path=src%2F" in captured_request["url"]
    assert "author=janedoe" in captured_request["url"]
    assert "authorization" in captured_request["headers"]
    assert captured_request["headers"]["authorization"] == "Bearer test_token"


@pytest.mark.anyio
async def test_list_commits_aliases_and_params_dict(client: GitHubClient, monkeypatch: pytest.MonkeyPatch) -> None:
    captured_urls = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        return httpx.Response(200, json=[])

    transport = httpx.MockTransport(handler)
    original_async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_async_client)

    res1 = await client.get_commits("token", "owner", "repo", params={"custom": "val"})
    res2 = await client.get_all_commits("token", "owner", "repo")
    assert res1 == []
    assert res2 == []
    assert "custom=val" in captured_urls[0]


@pytest.mark.anyio
async def test_normalize_commit_sparse(client: GitHubClient) -> None:
    commit_data = {"sha": "123"}
    normalized = client._normalize_commit(commit_data)
    assert normalized["sha"] == "123"
    assert normalized["message"] == ""
    assert normalized["author_name"] is None
    assert normalized["author_login"] is None
    assert normalized["html_url"] == ""


@pytest.mark.anyio
async def test_list_commits_error_handling(client: GitHubClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "Not Found"})

    transport = httpx.MockTransport(handler)
    original_async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_async_client)

    with caplog.at_level(logging.ERROR), pytest.raises(GitHubAPIError) as exc_info:
        await client.list_commits("test_token", "octocat", "nonexistent")

    assert exc_info.value.status_code == 404
    assert exc_info.value.message == "Not Found"
    assert "GitHub API request returned error status 404" in caplog.text


@pytest.mark.anyio
async def test_list_commits_network_error(client: GitHubClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection timed out", request=request)

    transport = httpx.MockTransport(handler)
    original_async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_async_client)

    with caplog.at_level(logging.ERROR), pytest.raises(GitHubAPIError) as exc_info:
        await client.list_commits("test_token", "octocat", "Hello-World")

    assert exc_info.value.status_code == 502
    assert exc_info.value.message == "GitHub request failed."
    assert "GitHub request failed" in caplog.text


@pytest.mark.anyio
async def test_invalid_json_response(client: GitHubClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"invalid json")

    transport = httpx.MockTransport(handler)
    original_async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_async_client)

    with caplog.at_level(logging.ERROR), pytest.raises(GitHubAPIError) as exc_info:
        await client.list_commits("test_token", "octocat", "Hello-World")

    assert exc_info.value.status_code == 502
    assert exc_info.value.message == "GitHub returned an invalid response."
    assert "Failed to parse JSON response" in caplog.text
