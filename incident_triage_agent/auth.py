"""ID-token auth for calling private Cloud Run services.

Cloud Run (--no-allow-unauthenticated) requires 'Authorization: Bearer <ID token>' where the
token audience is the target service URL. One httpx auth hook serves every remote agent:
the audience is taken from each request's URL, and tokens are cached until shortly before expiry.

- On Cloud Run as sa-triage: the token comes from the metadata server automatically.
- Locally: set IMPERSONATE_SERVICE_ACCOUNT=sa-...@project.iam.gserviceaccount.com
  (needs roles/iam.serviceAccountTokenCreator on it for your user).
"""
import asyncio
import os
import time

import google.auth
import google.auth.transport.requests
import google.oauth2.id_token
import httpx
from google.auth import impersonated_credentials

_TOKEN_TTL_SECONDS = 50 * 60  # ID tokens last ~1 hour; refresh early.


def _fetch_id_token(audience: str) -> str:
    request = google.auth.transport.requests.Request()
    target = os.getenv("IMPERSONATE_SERVICE_ACCOUNT")
    if target:
        source, _ = google.auth.default()
        creds = impersonated_credentials.Credentials(
            source_credentials=source,
            target_principal=target,
            target_scopes=["https://www.googleapis.com/auth/cloud-platform"],
        )
        id_creds = impersonated_credentials.IDTokenCredentials(
            creds, target_audience=audience, include_email=True
        )
        id_creds.refresh(request)
        return id_creds.token
    return google.oauth2.id_token.fetch_id_token(request, audience)


class CloudRunIdTokenAuth(httpx.Auth):
    """Attaches a fresh ID token (audience = request origin) to every request."""

    def __init__(self) -> None:
        self._cache: dict[str, tuple[str, float]] = {}

    async def async_auth_flow(self, request: httpx.Request):
        audience = f"{request.url.scheme}://{request.url.host}"
        token, expires = self._cache.get(audience, ("", 0.0))
        if time.time() >= expires:
            token = await asyncio.to_thread(_fetch_id_token, audience)
            self._cache[audience] = (token, time.time() + _TOKEN_TTL_SECONDS)
        request.headers["Authorization"] = f"Bearer {token}"
        yield request


def authed_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(auth=CloudRunIdTokenAuth(), timeout=httpx.Timeout(120.0))
