import json
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp.test_utils import make_mocked_request

from crosstalk import Crosstalk


class InterfaceStatsTest(unittest.IsolatedAsyncioTestCase):
    async def test_connected_tcp_interface_with_binary_reticulum_ids(self):
        stats = {
            "network_id": None,
            "interfaces": [{
                "short_name": "Parallel Hub",
                "type": "TCPClientInterface",
                "status": True,
                "rxb": 256,
                "hash": b"\x12\x34",
                "tunnel_id": b"\xab\xcd",
                "remote_transport_id": b"\x56\x78",
            }],
        }
        crosstalk = Crosstalk.__new__(Crosstalk)
        crosstalk.reticulum = SimpleNamespace(
            config={},
            get_interface_stats=lambda: stats,
        )

        with (
            TemporaryDirectory() as public_dir,
            patch("crosstalk.get_file_path", return_value=public_dir),
            patch("crosstalk.web.run_app") as run_app,
        ):
            crosstalk.run("127.0.0.1", 0, launch_browser=False)

        app = run_app.call_args.args[0]
        request = make_mocked_request("GET", "/api/v1/interface-stats", app=app)
        route = await app.router.resolve(request)
        response = await route.handler(request)
        self.assertEqual(response.status, 200)
        payload = json.loads(response.text)["interface_stats"]
        self.assertIsNone(payload["network_id"])
        self.assertEqual(payload["interfaces"], [{
            "interface_name": "Parallel Hub",
            "short_name": "Parallel Hub",
            "type": "TCPClientInterface",
            "status": True,
            "rxb": 256,
            "hash": "1234",
            "tunnel_id": "abcd",
            "remote_transport_id": "5678",
        }])
