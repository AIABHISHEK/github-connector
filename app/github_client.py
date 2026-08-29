from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import Settings
from app.errors import GitHubAPIError

logger = logging.getLogger(__name__)


class GitHubClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def build_authorization_url(self, state: str) -> str:
        query = urlencode(
            {
                "client_id": self._settings.github_client_id,
                "redirect_uri": self._settings.redirect_uri,
                "scope": self._settings.github_scope,
                "state": state,
            }
        )
        return f"{self._settings.github_authorize_url}?{query}"

    async def exchange_code_for_token(self, code: str) -> str:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    self._settings.github_token_url,
                    headers={
                        "Accept": "application/json",
                        "User-Agent": "github-cloud-connector",
                    },
                    data={
                        "client_id": self._settings.github_client_id,
                        "client_secret": self._settings.github_client_secret,
                        "code": code,
                        "redirect_uri": self._settings.redirect_uri,
                    },
                )
        except httpx.HTTPError as exc:
            logger.error("GitHub token exchange request failed: %s", exc)
            raise GitHubAPIError(502, "GitHub token exchange failed.") from exc

        data = self._parse_response_json(response)
        if response.status_code >= 400 or "access_token" not in data:
            error_desc = data.get("error_description") or "GitHub token exchange failed."
            logger.error("GitHub token exchange failed with status %d: %s", response.status_code, error_desc)
            raise GitHubAPIError(502, error_desc)

        return str(data["access_token"])

    async def list_repositories(self, access_token: str) -> list[dict[str, Any]]:
        payload = await self._request(
            "GET",
            "/user/repos",
            access_token,
            params={"sort": "updated", "per_page": 100},
        )
        return [
            {
                "id": repo["id"],
                "name": repo["name"],
                "full_name": repo["full_name"],
                "private": repo["private"],
                "html_url": repo["html_url"],
                "description": repo.get("description"),
                "default_branch": repo["default_branch"],
                "owner_login": repo["owner"]["login"],
            }
            for repo in payload
        ]

    async def list_issues(self, access_token: str, owner: str, repo: str, state: str) -> list[dict[str, Any]]:
        payload = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/issues",
            access_token,
            params={"state": state, "per_page": 100},
        )
        issues: list[dict[str, Any]] = []
        for issue in payload:
            if "pull_request" in issue:
                continue

            issues.append(self._normalize_issue(issue))

        return issues

    async def create_issue(
        self,
        access_token: str,
        owner: str,
        repo: str,
        title: str,
        body: str | None,
    ) -> dict[str, Any]:
        payload = await self._request(
            "POST",
            f"/repos/{owner}/{repo}/issues",
            access_token,
            json={"title": title, "body": body},
        )
        return self._normalize_issue(payload)

    async def list_commits(
        self,
        access_token: str,
        owner: str,
        repo: str,
        page: int | None = None,
        per_page: int | None = 100,
        sha: str | None = None,
        path: str | None = None,
        author: str | None = None,
        since: str | None = None,
        until: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        request_params: dict[str, Any] = {}
        if per_page is not None:
            request_params["per_page"] = per_page
        if page is not None:
            request_params["page"] = page
        if sha is not None:
            request_params["sha"] = sha
        if path is not None:
            request_params["path"] = path
        if author is not None:
            request_params["author"] = author
        if since is not None:
            request_params["since"] = since
        if until is not None:
            request_params["until"] = until
        if params:
            request_params.update(params)

        payload = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/commits",
            access_token,
            params=request_params,
        )
        if not isinstance(payload, list):
            return []

        return [self._normalize_commit(commit) for commit in payload]

    get_commits = list_commits
    get_all_commits = list_commits

    async def _request(
        self,
        method: str,
        path: str,
        access_token: str,
        **kwargs: Any,
    ) -> Any:
        try:
            async with httpx.AsyncClient(
                base_url=self._settings.github_api_url,
                timeout=15.0,
            ) as client:
                response = await client.request(
                    method,
                    path,
                    headers={
                        "Accept": "application/vnd.github+json",
                        "Authorization": f"Bearer {access_token}",
                        "User-Agent": "github-cloud-connector",
                        "X-GitHub-Api-Version": "2022-11-28",
                    },
                    **kwargs,
                )
        except httpx.HTTPError as exc:
            logger.error("GitHub request failed for %s %s: %s", method, path, exc)
            raise GitHubAPIError(502, "GitHub request failed.") from exc

        data = self._parse_response_json(response)
        if response.is_success:
            return data

        message = str(data.get("message") or "GitHub request failed.")
        logger.error(
            "GitHub API request returned error status %d for %s %s: %s",
            response.status_code,
            method,
            path,
            message,
        )
        if response.status_code in {401, 403, 404, 422}:
            raise GitHubAPIError(response.status_code, message)

        raise GitHubAPIError(502, message)

    @staticmethod
    def _parse_response_json(response: httpx.Response) -> dict[str, Any] | list[dict[str, Any]]:
        try:
            return response.json()
        except ValueError as exc:
            logger.error("Failed to parse JSON response from GitHub: %s", exc)
            raise GitHubAPIError(502, "GitHub returned an invalid response.") from exc

    @staticmethod
    def _normalize_issue(issue: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": issue["id"],
            "number": issue["number"],
            "title": issue["title"],
            "state": issue["state"],
            "html_url": issue["html_url"],
            "body": issue.get("body"),
            "created_at": issue["created_at"],
            "updated_at": issue["updated_at"],
            "user_login": issue["user"]["login"],
        }

    @staticmethod
    def _normalize_commit(commit: dict[str, Any]) -> dict[str, Any]:
        commit_data = commit.get("commit") if isinstance(commit.get("commit"), dict) else {}
        author_data = commit_data.get("author") if isinstance(commit_data.get("author"), dict) else {}
        committer_data = commit_data.get("committer") if isinstance(commit_data.get("committer"), dict) else {}
        user_author = commit.get("author") if isinstance(commit.get("author"), dict) else {}
        user_committer = commit.get("committer") if isinstance(commit.get("committer"), dict) else {}

        return {
            "sha": commit.get("sha", ""),
            "message": commit_data.get("message", ""),
            "author_name": author_data.get("name"),
            "author_email": author_data.get("email"),
            "author_date": author_data.get("date"),
            "author_login": user_author.get("login") if user_author else None,
            "committer_name": committer_data.get("name"),
            "committer_email": committer_data.get("email"),
            "committer_date": committer_data.get("date"),
            "committer_login": user_committer.get("login") if user_committer else None,
            "html_url": commit.get("html_url", ""),
        }

