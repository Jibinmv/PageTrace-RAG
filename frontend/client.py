"""Loopback HTTP only. No model, database or retrieval code runs in this client."""

import os
from contextlib import contextmanager

import httpx


class ApiError(Exception):
    def __init__(self, detail, code="request"):
        super().__init__(detail)
        self.code = code


class API:
    def __init__(self, client):
        self.client = client

    def call(self, path, method="GET", **kwargs):
        resource = path if path == "/health" else "/api/v1/" + path
        try:
            r = self.client.request(method, resource, **kwargs)
        except httpx.TimeoutException as exc:
            raise ApiError(
                "The request timed out. Refresh the library or chat before retrying."
            ) from exc
        except httpx.RequestError as exc:
            raise ApiError(
                "Cannot connect to FastAPI. Start scripts/start-backend.ps1, then retry."
            ) from exc
        if r.is_error:
            try:
                error = r.json()["error"]
                raise ApiError(error["message"], error["code"])
            except (ValueError, KeyError, TypeError) as exc:
                raise ApiError(
                    f"FastAPI returned HTTP {r.status_code}. Check the backend log."
                ) from exc
        if r.status_code == 204:
            return None
        if path.endswith("/file"):
            return r.content
        try:
            return r.json()
        except ValueError as exc:
            raise ApiError("The API returned an unreadable response.") from exc

    def post(self, path, **data):
        return self.call(path, "POST", json=data)

    def pages(self, path):
        rows = []
        while True:
            batch = self.call(path, params={"limit": 100, "offset": len(rows)})
            rows.extend(batch)
            if len(batch) < 100:
                return rows


@contextmanager
def connect():
    port = int(os.getenv("FOLIO_API_PORT", "8000"))
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=httpx.Timeout(300, connect=3)
    ) as client:
        yield API(client)
