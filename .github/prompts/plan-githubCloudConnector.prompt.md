## Plan: Build GitHub Cloud Connector

TL;DR: Build a REST API using Python/FastAPI that authenticates with GitHub via OAuth 2.0 and provides endpoints to fetch user repos, create issues, list issues, and fetch commits.

**Steps**
1. Set up Python project: Create virtual environment, install FastAPI, Uvicorn, httpx, python-dotenv, authlib.
2. Implement OAuth 2.0: Create /login endpoint for GitHub authorization redirect, /callback to exchange code for access token.
3. Secure token storage: Use FastAPI sessions to store access token after auth.
4. Implement GitHub API clients: Functions for fetching repos, creating issues, listing issues, fetching commits using httpx with Bearer token.
5. Build REST endpoints: GET /repos (fetch user repos), POST /create-issue (create issue in repo), GET /list-issues (list issues in repo), GET /commits (fetch commits in repo).
6. Add error handling: Handle API errors, invalid inputs, missing tokens with appropriate HTTP status codes and messages.
7. Write README.md: Include setup instructions, required environment variables (GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET), how to run, and API documentation.

**Relevant files**
- main.py: FastAPI application with routes
- auth.py: OAuth 2.0 implementation
- github_client.py: Wrapper for GitHub API calls
- requirements.txt: Python dependencies
- .env: Environment variables (not committed)
- README.md: Project documentation

**Verification**
1. Run `uvicorn main:app --reload`, visit /docs for Swagger UI.
2. Test auth: Go to /login, authorize on GitHub, check /callback handles token.
3. Test endpoints: Use Swagger or curl to call /repos, /create-issue, etc., verify responses and error cases.
4. Check security: Ensure token not exposed, env vars used.

**Decisions**
- Tech stack: Python/FastAPI for simplicity and REST API capabilities.
- Authentication: OAuth 2.0 as requested, with client ID/secret in env vars.
- API actions: All four (fetch repos, create issue, list issues, fetch commits) for comprehensive demo.
- Endpoints: As specified, with query params for repo owner/name where needed.
- Security: No hardcoding, use .env for secrets, sessions for tokens.

**Further Considerations**
- OAuth requires a redirect URI; set to http://localhost:8000/callback for local dev.
- For create-issue and list-issues, require repo owner and name in request.
- Commits endpoint needs repo owner, name, and optionally branch.
