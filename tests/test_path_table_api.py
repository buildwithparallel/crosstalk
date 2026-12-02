import json
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp.test_utils import make_mocked_request

from crosstalk import Crosstalk


class PathTableApiTest(unittest.IsolatedAsyncioTestCase):
    async def test_path_table_includes_reticulum_interface_hash(self):
        path = {
            "hash": b"\x12\x34",
            "via": b"\x56\x78",
            "interface_hash": b"\x9a\xbc",
            "interface": "TCPInterface[RMAP World/rmap.world:4242]",
            "hops": 2,
        }
        crosstalk = Crosstalk.__new__(Crosstalk)
        crosstalk.reticulum = SimpleNamespace(get_path_table=lambda: [path])

        with (
            TemporaryDirectory() as public_dir,
            patch("crosstalk.get_file_path", return_value=public_dir),
            patch("crosstalk.web.run_app") as run_app,
        ):
            crosstalk.run("127.0.0.1", 0, launch_browser=False)

        app = run_app.call_args.args[0]
        request = make_mocked_request("GET", "/api/v1/path-table", app=app)
        route = await app.router.resolve(request)
        response = await route.handler(request)

        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.text)["path_table"], [{
            **path,
            "hash": "1234",
            "via": "5678",
            "interface_hash": "9abc",
        }])
        self.assertIsInstance(path["hash"], bytes)
