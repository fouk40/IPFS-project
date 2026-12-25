import os
import subprocess
import time
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
NODE1_URL = "http://localhost:8001"
NODE2_URL = "http://localhost:8002"


def compose(*args: str) -> str:
    res = subprocess.run(
        ["docker", "compose", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        err = res.stderr.strip() or res.stdout.strip()
        raise RuntimeError(f"docker compose {' '.join(args)} failed: {err}")
    return res.stdout.strip()


def ensure_containers() -> str:
    node1_id = compose("ps", "-q", "ipfs-node-1")
    node2_id = compose("ps", "-q", "ipfs-node-2")
    if not node1_id or not node2_id:
        compose("up", "--build", "-d", "--wait")
        node1_id = compose("ps", "-q", "ipfs-node-1")
        node2_id = compose("ps", "-q", "ipfs-node-2")
    if not node1_id or not node2_id:
        raise RuntimeError("Failed to start ipfs-node containers")
    return node1_id


def wait_ready(client: httpx.Client, url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if client.get(f"{url}/openapi.json", timeout=2.0).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Node {url} did not respond within {timeout}s")


def test_replication_after_node1_stop() -> None:
    node1_id = ensure_containers()
    payload = os.urandom(160 * 1024 + 137)

    with httpx.Client(trust_env=False, timeout=20.0) as client:
        wait_ready(client, NODE1_URL)
        wait_ready(client, NODE2_URL)

        upload_resp = client.put(
            f"{NODE1_URL}/files",
            files={"file": ("sample.bin", payload, "application/octet-stream")},
        )
        assert upload_resp.status_code == 201, upload_resp.text
        body = upload_resp.json()
        cid = body["cid"]
        assert body["size"] == len(payload)
        assert body["chunks"] == 6

        stopped = False
        try:
            subprocess.run(["docker", "stop", node1_id], check=True)
            stopped = True

            download_resp = client.get(f"{NODE2_URL}/files/{cid}")
            assert download_resp.status_code == 200, download_resp.text
            assert download_resp.content == payload
        finally:
            if stopped:
                res = subprocess.run(["docker", "start", node1_id], check=False)
                if res.returncode == 0:
                    wait_ready(client, NODE1_URL)


if __name__ == "__main__":
    test_replication_after_node1_stop()
    print("OK: replication test passed")
