from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import Settings
from app.errors import GitHubAPIError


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
            raise GitHubAPIError(502, "GitHub token exchange failed.") from exc

        data = self._parse_response_json(response)
        if response.status_code >= 400 or "access_token" not in data:
            raise GitHubAPIError(502, data.get("error_description") or "GitHub token exchange failed.")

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

    async def get_commit(
        self,
        access_token: str,
        owner: str,
        repo: str,
        ref: str,
    ) -> dict[str, Any]:
        payload = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/commits/{ref}",
            access_token,
        )
        return self._normalize_commit(payload)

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
            raise GitHubAPIError(502, "GitHub request failed.") from exc

        data = self._parse_response_json(response)
        if response.is_success:
            return data

        message = str(data.get("message") or "GitHub request failed.")
        if response.status_code in {401, 403, 404, 422}:
            raise GitHubAPIError(response.status_code, message)

        raise GitHubAPIError(502, message)

    @staticmethod
    def _parse_response_json(response: httpx.Response) -> dict[str, Any] | list[dict[str, Any]]:
        try:
            return response.json()
        except ValueError as exc:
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
        commit_info = commit.get("commit") or {}
        author_info = commit_info.get("author") or {}
        github_author = commit.get("author") or {}
        stats = commit.get("stats") or {}

        return {
            "sha": commit["sha"],
            "html_url": commit.get("html_url"),
            "message": commit_info.get("message"),
            "author_name": author_info.get("name"),
            "author_email": author_info.get("email"),
            "author_date": author_info.get("date"),
            "author_login": github_author.get("login") if isinstance(github_author, dict) else None,
            "author": {
                "name": author_info.get("name"),
                "email": author_info.get("email"),
                "date": author_info.get("date"),
                "login": github_author.get("login") if isinstance(github_author, dict) else None,
            },
            "stats": {
                "total": stats.get("total", 0),
                "additions": stats.get("additions", 0),
                "deletions": stats.get("deletions", 0),
            } if isinstance(stats, dict) else stats,
            "files": [
                {
                    "filename": f.get("filename"),
                    "status": f.get("status"),
                    "additions": f.get("additions"),
                    "deletions": f.get("deletions"),
                    "changes": f.get("changes"),
                    "patch": f.get("patch"),
                }
                for f in commit.get("files", [])
            ] if isinstance(commit.get("files"), list) else [],
        }

