from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()


@dataclass(slots=True)
class Settings:
    github_client_id: str
    github_client_secret: str
    app_session_secret: str
    base_url: str
    github_scope: str = "repo"
    github_api_url: str = "https://api.github.com"
    github_authorize_url: str = "https://github.com/login/oauth/authorize"
    github_token_url: str = "https://github.com/login/oauth/access_token"
    session_cookie_name: str = "github_connector_session"
    oauth_state_ttl_seconds: int = 600

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            github_client_id=os.getenv("GITHUB_CLIENT_ID", ""),
            github_client_secret=os.getenv("GITHUB_CLIENT_SECRET", ""),
            app_session_secret=os.getenv("APP_SESSION_SECRET", ""),
            base_url=os.getenv("BASE_URL", "http://localhost:8000"),
        )

    @property
    def redirect_uri(self) -> str:
        return f"{self.base_url.rstrip('/')}/auth/callback"

    @property
    def cookie_secure(self) -> bool:
        return urlparse(self.base_url).scheme == "https"

    @property
    def oauth_ready(self) -> bool:
        return all(
            [
                self.github_client_id,
                self.github_client_secret,
                self.app_session_secret,
                self.base_url,
            ]
        )

