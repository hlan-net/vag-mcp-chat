"""Tests for the encrypted VW token store."""

import time
from unittest.mock import AsyncMock, patch

import pytest

from server.auth.token_store import TokenStore
from server.auth.vw_oidc import OIDCTokens


@pytest.fixture
def store(tmp_path) -> TokenStore:
    token_store = TokenStore()
    token_store._path = tmp_path / "nested" / "vw_token.enc"
    return token_store


def _tokens(expires_in: float = 3600, refresh_token: str = "refresh") -> OIDCTokens:
    return OIDCTokens("access", refresh_token, "id", time.time() + expires_in)


class TestTokenStore:
    def test_round_trip(self, store):
        tokens = _tokens()
        assert not store.exists()

        store.save(tokens)

        assert store.exists()
        assert store.load_raw() == tokens

    def test_file_is_encrypted_and_leaves_no_temp_file(self, store):
        store.save(_tokens())

        assert b"access" not in store._path.read_bytes()
        assert [p.name for p in store._path.parent.iterdir()] == ["vw_token.enc"]

    def test_each_save_uses_its_own_temp_file(self, store):
        store._path.parent.mkdir(parents=True)
        other_writer = store._path.with_name(store._path.name + ".tmp")
        other_writer.write_bytes(b"in progress")

        store.save(_tokens())

        assert other_writer.read_bytes() == b"in progress"
        assert store.load_raw() is not None

    def test_failed_save_leaves_no_temp_file(self, store):
        store.save(_tokens())
        with patch("server.auth.token_store.os.replace", side_effect=OSError("disk")):
            with pytest.raises(OSError):
                store.save(_tokens(refresh_token="new"))

        assert [p.name for p in store._path.parent.iterdir()] == ["vw_token.enc"]
        assert store.load_raw().refresh_token == "refresh"

    def test_corrupt_file_loads_as_none(self, store):
        store._path.parent.mkdir(parents=True)
        store._path.write_bytes(b"garbage")
        assert store.load_raw() is None

    def test_delete(self, store):
        store.save(_tokens())
        store.delete()
        assert not store.exists()
        store.delete()  # deleting a missing store is a no-op

    async def test_load_refreshes_expired_tokens(self, store):
        store.save(_tokens(expires_in=-10))
        fresh = _tokens()

        with patch(
            "server.auth.token_store.refresh_access_token", AsyncMock(return_value=fresh)
        ) as refresh:
            assert await store.load() == fresh

        refresh.assert_awaited_once_with("refresh")
        assert store.load_raw() == fresh

    async def test_load_returns_none_when_refresh_fails(self, store):
        store.save(_tokens(expires_in=-10))

        with patch(
            "server.auth.token_store.refresh_access_token",
            AsyncMock(side_effect=RuntimeError("boom")),
        ):
            assert await store.load() is None
