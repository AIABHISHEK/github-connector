from __future__ import annotations


class GitHubConnectorError(Exception):
    """Base exception for connector failures."""


class GitHubAPIError(GitHubConnectorError):
    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


class OAuthConfigurationError(GitHubConnectorError):
    def __init__(self, message: str = "OAuth is not configured.") -> None:
        self.message = message
        super().__init__(message)

