# GitHub Cloud Connector

FastAPI-based GitHub connector that authenticates users with GitHub OAuth 2.0 and exposes REST endpoints to list repositories, list issues, and create issues.

## Features

- OAuth 2.0 login with GitHub
- Signed, HTTP-only session cookie with in-memory token storage
- Real GitHub API integration via `httpx`
- REST endpoints for repositories and issues
- Input validation and normalized error responses
- Pytest coverage for the main auth and API flows

## Tech Stack

- Python 3.11+
- FastAPI
- httpx
- Uvicorn
- uv

## Project Structure

```text
app/
  config.py
  github_client.py
  main.py
  models.py
  session_store.py
tests/
  test_app.py
```

## Setup

1. Create a GitHub OAuth App.
2. Set the authorization callback URL to `http://localhost:8000/auth/callback`.
3. Copy `.env.example` to `.env` and fill in the values.

Example `.env`:

```env
GITHUB_CLIENT_ID=your_client_id
GITHUB_CLIENT_SECRET=your_client_secret
APP_SESSION_SECRET=use_a_long_random_secret_here
BASE_URL=http://localhost:8000
```

## Run With uv

Install dependencies:

```bash
uv sync
```

Start the API:

```bash
uv run uvicorn app.main:app --reload
```

Swagger UI is available at `http://localhost:8000/docs`.

## Authentication Flow

1. Open `GET /auth/login` in a browser.
2. Sign in to GitHub and approve the OAuth app.
3. GitHub redirects to `GET /auth/callback`.
4. The callback sets an HTTP-only session cookie.
5. Use the same browser session or API client cookie jar for authenticated endpoints.

## API Endpoints

### `GET /health`

Simple health check.

Example response:

```json
{
  "status": "ok"
}
```

### `GET /auth/login`

Redirects the user to GitHub OAuth.

### `GET /auth/callback`

Handles the OAuth callback, exchanges the code for a token, and sets the session cookie.

Example response:

```json
{
  "message": "Authentication successful."
}
```

### `GET /repos`

Lists repositories available to the authenticated user.

Example response:

```json
[
  {
    "id": 1,
    "name": "connector",
    "full_name": "octocat/connector",
    "private": false,
    "html_url": "https://github.com/octocat/connector",
    "description": "Demo repo",
    "default_branch": "main",
    "owner_login": "octocat"
  }
]
```

### `GET /repos/{owner}/{repo}/issues`

Lists issues for a repository.

Query parameters:

- `state`: `open`, `closed`, or `all` (default: `open`)

Example response:

```json
[
  {
    "id": 11,
    "number": 7,
    "title": "Broken endpoint",
    "state": "open",
    "html_url": "https://github.com/octocat/connector/issues/7",
    "body": "Please fix it",
    "created_at": "2026-03-27T00:00:00Z",
    "updated_at": "2026-03-27T00:00:00Z",
    "user_login": "octocat"
  }
]
```

### `POST /repos/{owner}/{repo}/issues`

Creates an issue in the target repository.

Request body:

```json
{
  "title": "Broken endpoint",
  "body": "Please fix it"
}
```

## Error Handling

- `400` for invalid request payloads, bad callback parameters, or expired OAuth state
- `401` for missing authentication
- `403`, `404`, and `422` when GitHub rejects the request
- `500` if OAuth environment variables are missing
- `502` for token exchange or other upstream GitHub failures

## Notes

- Session data is stored in memory, which is acceptable for a local demo but not for production scaling.
- The connector acts on behalf of the authenticated GitHub user.

