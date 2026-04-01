from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass


@dataclass(slots=True)
class SessionData:
    access_token: str
    created_at: float


class SessionStore:
    def __init__(self, secret_key: str, oauth_state_ttl_seconds: int = 600) -> None:
        if not secret_key:
            raise ValueError("APP_SESSION_SECRET is required.")

        self._secret_key = secret_key.encode("utf-8")
        self._oauth_state_ttl_seconds = oauth_state_ttl_seconds
        self._sessions: dict[str, SessionData] = {}
        self._oauth_states: dict[str, float] = {}

    def _sign(self, value: str) -> str:
        return hmac.new(self._secret_key, value.encode("utf-8"), hashlib.sha256).hexdigest()

    def _pack(self, value: str) -> str:
        return f"{value}.{self._sign(value)}"

    def _unpack(self, signed_value: str | None) -> str | None:
        if not signed_value or "." not in signed_value:
            return None

        value, provided_signature = signed_value.rsplit(".", 1)
        expected_signature = self._sign(value)
        if not hmac.compare_digest(provided_signature, expected_signature):
            return None

        return value

    def create_oauth_state(self) -> str:
        nonce = secrets.token_urlsafe(24)
        self._oauth_states[nonce] = time.time() + self._oauth_state_ttl_seconds
        return self._pack(nonce)

    def consume_oauth_state(self, signed_state: str | None) -> bool:
        nonce = self._unpack(signed_state)
        if nonce is None:
            return False

        expires_at = self._oauth_states.pop(nonce, None)
        if expires_at is None:
            return False

        return expires_at >= time.time()

    def create_session_token(self, access_token: str) -> str:
        session_id = secrets.token_urlsafe(32)
        self._sessions[session_id] = SessionData(
            access_token=access_token,
            created_at=time.time(),
        )
        return self._pack(session_id)

    def get_access_token(self, signed_session_id: str | None) -> str | None:
        session_id = self._unpack(signed_session_id)
        if session_id is None:
            return None

        session = self._sessions.get(session_id)
        return session.access_token if session else None

