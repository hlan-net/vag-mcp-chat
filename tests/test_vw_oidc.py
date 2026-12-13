"""Tests for the VW OIDC helpers."""

import time
from urllib.parse import parse_qs, urlparse

from server.auth.vw_oidc import OIDCTokens, build_authorize_url
from server.settings import settings


class TestBuildAuthorizeUrl:
    def test_query_is_url_encoded(self):
        url = build_authorize_url("st&ate=1")
        parsed = urlparse(url)
        query = parse_qs(parsed.query, strict_parsing=True)

        assert " " not in url
        assert url.startswith(settings.vw_oidc_authorize_url + "?")
        assert query["state"] == ["st&ate=1"]
        assert query["scope"] == [settings.vw_oidc_scopes]
        assert query["redirect_uri"] == [settings.vw_callback_url]
        assert query["response_type"] == ["code"]
        assert "code_challenge" not in query

    def test_redirect_uri_override_and_pkce(self):
        url = build_authorize_url(
            "s", code_challenge="abc", redirect_uri="http://localhost:8001/setup/callback"
        )
        query = parse_qs(urlparse(url).query)

        assert query["redirect_uri"] == ["http://localhost:8001/setup/callback"]
        assert query["code_challenge"] == ["abc"]
        assert query["code_challenge_method"] == ["S256"]


class TestOIDCTokens:
    def test_is_expired_uses_60s_safety_margin(self):
        def tokens(expires_in: float) -> OIDCTokens:
            return OIDCTokens("a", "r", None, time.time() + expires_in)

        assert tokens(30).is_expired
        assert not tokens(3600).is_expired
