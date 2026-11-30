"""Tests for application entrypoint modes (polling vs webhook)."""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import tests  # noqa: F401
from app import main as main_mod


class MainEntrypointTests(unittest.IsolatedAsyncioTestCase):
    async def test_webhook_mode_does_not_require_telegram_token(self):
        mock_server = MagicMock()
        mock_server.serve = AsyncMock()
        with (
            patch.object(main_mod, "TELEGRAM_BOT_TOKEN", ""),
            patch.dict("os.environ", {"WEBHOOK_URL": "https://example.com", "PORT": "8080"}),
            patch("uvicorn.Server", return_value=mock_server) as server_cls,
            patch("uvicorn.Config") as config_cls,
        ):
            await main_mod.main()

        config_cls.assert_called_once()
        server_cls.assert_called_once()
        mock_server.serve.assert_awaited_once()

    async def test_saas_mode_starts_server_without_webhook_url_or_token(self):
        mock_server = MagicMock()
        mock_server.serve = AsyncMock()
        with (
            patch.object(main_mod, "TELEGRAM_BOT_TOKEN", ""),
            patch.dict("os.environ", {"WEBHOOK_URL": "", "SAAS_MODE": "1", "PORT": "8000"}),
            patch("uvicorn.Server", return_value=mock_server) as server_cls,
            patch("uvicorn.Config") as config_cls,
        ):
            await main_mod.main()

        config_cls.assert_called_once()
        server_cls.assert_called_once()
        mock_server.serve.assert_awaited_once()

    async def test_polling_mode_requires_telegram_token(self):
        with (
            patch.object(main_mod, "TELEGRAM_BOT_TOKEN", ""),
            patch.dict("os.environ", {"WEBHOOK_URL": "", "SAAS_MODE": ""}),
        ):
            with self.assertRaises(RuntimeError):
                await main_mod.main()
