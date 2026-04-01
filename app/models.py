from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator


class HealthResponse(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    detail: str


class RepoResponse(BaseModel):
    id: int
    name: str
    full_name: str
    private: bool
    html_url: str
    description: str | None = None
    default_branch: str
    owner_login: str


class IssueResponse(BaseModel):
    id: int
    number: int
    title: str
    state: str
    html_url: str
    body: str | None = None
    created_at: str
    updated_at: str
    user_login: str


class IssueCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str
    body: str | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        if not value:
            raise ValueError("Title must not be blank.")
        return value

