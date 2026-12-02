import json
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import RNS
from aiohttp.test_utils import make_mocked_request

from crosstalk import Config, Crosstalk


class ProfileConfigTest(unittest.IsolatedAsyncioTestCase):
    async def test_profile_loads_without_an_active_propagation_destination(self):
        crosstalk = Crosstalk.__new__(Crosstalk)
        crosstalk.config = Config()
        crosstalk.identity = RNS.Identity()
        crosstalk.reticulum = SimpleNamespace(transport_enabled=lambda: False)
        crosstalk.message_router = SimpleNamespace(propagation_destination=None)
        crosstalk.local_lxmf_destination = SimpleNamespace(hexhash="delivery-address")
        crosstalk.audio_call_manager = SimpleNamespace(
            audio_call_receiver=SimpleNamespace(destination=SimpleNamespace(hexhash="call-address")),
        )
        crosstalk.websocket_broadcast = AsyncMock()

        with (
            TemporaryDirectory() as public_dir,
            patch("crosstalk.get_file_path", return_value=public_dir),
            patch("crosstalk.web.run_app") as run_app,
        ):
            crosstalk.run("127.0.0.1", 0, launch_browser=False)

        app = run_app.call_args.args[0]
        request = make_mocked_request("GET", "/api/v1/config", app=app)
        route = await app.router.resolve(request)
        with patch.object(Config, "get", return_value=None):
            response = await route.handler(request)
            await crosstalk.send_config_to_websocket_clients()

        self.assertEqual(response.status, 200)
        config = json.loads(response.text)["config"]
        self.assertEqual(config["identity_hash"], crosstalk.identity.hexhash)
        self.assertEqual(config["lxmf_address_hash"], "delivery-address")
        self.assertFalse(config["lxmf_local_propagation_node_enabled"])
        self.assertEqual(
            config["lxmf_local_propagation_node_address_hash"],
            RNS.Destination.hash(crosstalk.identity, "lxmf", "propagation").hex(),
        )
        self.assertEqual(
            json.loads(crosstalk.websocket_broadcast.await_args.args[0]),
            {"type": "config", "config": config},
        )
