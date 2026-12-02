"""Exercise the packaged backend against an isolated, loopback Reticulum peer."""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import LXMF
import RNS
from websockets.sync.client import connect


HOST = "127.0.0.1"
PEER_NAME = "Release Smoke Peer"


def write_reticulum_config(directory, instance_name, interface_config):
    directory.mkdir()
    (directory / "config").write_text(
        f"[reticulum]\n  share_instance = No\n  instance_name = {instance_name}\n\n"
        # Keep proof-of-work quick for the temporary loopback-only network.
        "[stamps]\n  destination_cost = 1\n  destination_value = 2\n\n"
        f"[interfaces]\n  [[{PEER_NAME}]]\n    enabled = yes\n{interface_config}\n",
        encoding="utf-8",
    )


def wait_for(description, check, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := check():
            return value
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {description}")


def read_json(origin, route):
    with urlopen(origin + "/api/v1/" + route, timeout=3) as response:
        return json.load(response)


def check_startup(origin, backend):
    if backend.poll() is not None:
        raise RuntimeError(f"Packaged Crosstalk exited with status {backend.returncode}")
    try:
        return read_json(origin, "status").get("status") == "ok"
    except URLError:
        return False


def check_frontend(origin):
    with urlopen(origin, timeout=3) as response:
        html = response.read().decode("utf-8")
    asset = re.search(r'<script type="module"[^>]+src="([^"]+)"', html)
    assert asset, "Packaged index did not include a frontend JavaScript entry point"
    with urlopen(origin + asset.group(1), timeout=3) as response:
        # Close early to exercise browsers abandoning an in-flight download.
        assert response.read(1), "Packaged frontend JavaScript was empty"


def check_profile(origin):
    config = read_json(origin, "config")["config"]
    assert config["lxmf_local_propagation_node_enabled"] is False
    for key in ("identity_hash", "lxmf_address_hash"):
        assert re.fullmatch(r"[0-9a-f]{32}", config[key]), f"Invalid {key} in packaged profile"
    with connect(origin.replace("http://", "ws://") + "/ws", open_timeout=5) as websocket:
        event = json.loads(websocket.recv(timeout=5))
        assert event["type"] == "config"
        assert event["config"]["identity_hash"] == config["identity_hash"]
        assert event["config"]["lxmf_address_hash"] == config["lxmf_address_hash"]
    assert read_json(origin, "announce")["message"] == "announcing"
    assert read_json(origin, "config")["config"]["last_announced_at"]
    wait_for(
        "the packaged app's LXMF announce at the loopback peer",
        lambda: RNS.Transport.has_path(bytes.fromhex(config["lxmf_address_hash"])),
        timeout=15,
    )


def check_peer(origin, server):
    wait_for("the packaged app's TCP connection", lambda: server.clients == 1)
    peer = RNS.Destination(RNS.Identity(), RNS.Destination.IN, RNS.Destination.SINGLE, "lxmf", "delivery")
    peer.announce(app_data=PEER_NAME.encode("utf-8"))

    def map_has_peer():
        paths = read_json(origin, "path-table")["path_table"]
        interface_stats = read_json(origin, "interface-stats")["interface_stats"]["interfaces"]
        announces = read_json(origin, "announces")["announces"]
        peer_status.update(
            received=any(row["short_name"] == PEER_NAME and row["status"] and row["rxb"] > 0
                         for row in interface_stats),
            routed=any(path["hash"] == peer.hexhash and path["hops"] is not None for path in paths),
            announced=any(row["destination_hash"] == peer.hexhash and row["aspect"] == "lxmf.delivery"
                          for row in announces),
        )
        return all(peer_status.values())

    peer_status = {}
    try:
        wait_for("RX bytes and a matching route and announce for the Map", map_has_peer, timeout=15)
    except RuntimeError:
        print(f"Loopback peer checks: {peer_status}")
        raise


def check_packaged_backend(project, temp, server):
    configdir = temp / "app-reticulum"
    server_port = server.server.server_address[1]
    write_reticulum_config(
        configdir, "release-smoke-app",
        f"    type = TCPClientInterface\n    target_host = {HOST}\n    target_port = {server_port}",
    )
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        http_port = sock.getsockname()[1]
    executable = project / "build" / "exe" / ("Crosstalk.exe" if os.name == "nt" else "Crosstalk")
    args = [str(executable), "--headless", "--host", HOST, "--port", str(http_port),
            "--reticulum-config-dir", str(configdir), "--storage-dir", str(temp / "app-storage")]
    origin = f"http://{HOST}:{http_port}"
    with tempfile.TemporaryFile(mode="w+b", dir=temp) as log:
        backend = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
        try:
            wait_for("packaged Crosstalk to start", lambda: check_startup(origin, backend))
            info = read_json(origin, "app/info")["app_info"]
            expected_version = json.loads((project / "package.json").read_text(encoding="utf-8"))["version"]
            assert info["version"] == expected_version, "Packaged app version does not match package.json"
            assert (info["rns_version"], info["lxmf_version"]) == (RNS.__version__, LXMF.__version__), (
                "Packaged dependency versions do not match the release test environment"
            )
            print(f'Checking Crosstalk {info["version"]} with RNS {info["rns_version"]} and LXMF {info["lxmf_version"]}')
            check_frontend(origin)
            check_profile(origin)
            check_peer(origin, server)
        except Exception:
            status = backend.poll()
            if status is not None:
                print(f"Packaged Crosstalk exited with status {status}")
            log.seek(0)
            print(log.read().decode("utf-8", errors="replace")[-5000:])
            raise
        finally:
            if backend.poll() is None:
                backend.terminate()
                try:
                    backend.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    backend.kill()
                    backend.wait()


def main():
    project = Path(__file__).resolve().parents[1]
    # Windows can keep files locked briefly after the backend stops. Leftover
    # temporary files must not fail a release whose checks have all passed.
    with tempfile.TemporaryDirectory(prefix="crosstalk-release-", ignore_cleanup_errors=True) as directory:
        temp = Path(directory)
        configdir = temp / "peer-reticulum"
        write_reticulum_config(
            configdir, "release-smoke-peer",
            f"    type = TCPServerInterface\n    listen_ip = {HOST}\n    listen_port = 0",
        )
        reticulum = RNS.Reticulum(configdir=str(configdir), loglevel=RNS.LOG_ERROR)
        try:
            server = next(interface for interface in RNS.Transport.interfaces if interface.name == PEER_NAME)
            check_packaged_backend(project, temp, server)
            print("Packaged frontend, profile, Announce Now, TCP RX, and Map routes passed.", flush=True)
        except Exception:
            traceback.print_exc()
            return 1
        finally:
            # Reticulum's exit handler points stdout and stderr at os.devnull,
            # which would hide any later error.
            stdout, stderr = sys.stdout, sys.stderr
            reticulum.exit_handler()
            sys.stdout, sys.stderr = stdout, stderr
    if os.path.exists(directory):
        print(f"Note: some temporary files could not be removed from {directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
