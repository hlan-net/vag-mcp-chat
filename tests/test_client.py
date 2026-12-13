"""Tests for the VW EU Data Act portal client (HTTP mocked by pytest-httpx)."""

import pytest

from server.settings import settings
from server.vw.client import VWDataActClient

_BASE = settings.vw_oidc_issuer.rstrip("/")
_PACKAGES = f"{_BASE}/api/v1/data-packages"


class TestRequestDataPackage:
    async def test_returns_package_id(self, httpx_mock):
        httpx_mock.add_response(method="POST", url=_PACKAGES, json={"packageId": 42})
        assert await VWDataActClient("tok").request_data_package("WVW1") == "42"

    async def test_missing_id_raises_descriptive_error(self, httpx_mock):
        httpx_mock.add_response(method="POST", url=_PACKAGES, json={"status": "queued"})
        with pytest.raises(RuntimeError, match="no id"):
            await VWDataActClient("tok").request_data_package("WVW1")


class TestPollForPackage:
    async def test_returns_download_url_when_ready(self, httpx_mock):
        httpx_mock.add_response(
            url=f"{_PACKAGES}/p1", json={"status": "READY", "url": "https://x.test/z"}
        )
        assert await VWDataActClient("tok").poll_for_package("p1") == "https://x.test/z"

    async def test_failed_package_raises(self, httpx_mock):
        httpx_mock.add_response(url=f"{_PACKAGES}/p1", json={"status": "failed"})
        with pytest.raises(RuntimeError, match="failed"):
            await VWDataActClient("tok").poll_for_package("p1")

    async def test_times_out(self):
        with pytest.raises(TimeoutError):
            await VWDataActClient("tok").poll_for_package("p1", timeout_s=0)


class TestDownloadZip:
    async def test_sends_token_to_portal_host(self, httpx_mock):
        httpx_mock.add_response(url=f"{_BASE}/files/p1.zip", content=b"zip")

        assert await VWDataActClient("tok").download_zip("/files/p1.zip") == b"zip"

        request = httpx_mock.get_request()
        assert request.headers["Authorization"] == "Bearer tok"

    async def test_does_not_send_token_to_other_hosts(self, httpx_mock):
        httpx_mock.add_response(url="https://storage.example.test/p1.zip", content=b"zip")

        data = await VWDataActClient("tok").download_zip(
            "https://storage.example.test/p1.zip"
        )

        assert data == b"zip"
        assert "Authorization" not in httpx_mock.get_request().headers
