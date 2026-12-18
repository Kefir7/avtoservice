"""Run from go/ with the project's Python environment."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))
from lab4.registry_client import RegistryClient


def wait_for(predicate):
    deadline = time.monotonic() + 8
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError("registry update timed out")
        time.sleep(0.05)


with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "registry"
    path = Path(directory) / "registry.json"
    path.write_text('{"version":1,"heartbeat_interval":0.5}')
    subprocess.run(["go", "build", "-o", binary, "./cmd/registry"], check=True)
    ctl = Path(directory) / "registryctl"
    subprocess.run(["go", "build", "-o", ctl, "./cmd/registryctl"], check=True)
    server = subprocess.Popen(
        [binary, "--port", "0", "--config", path], stderr=subprocess.PIPE, text=True
    )
    try:
        address = server.stderr.readline().strip().split()[-1]
        host, port = address.rsplit(":", 1)
        os.environ.update(LAB4_REGISTRY_HOST=host, LAB4_REGISTRY_PORT=port)
        with RegistryClient("ingest-1", "ingest", host=host, port=50051) as ingest:
            wait_for(lambda: ingest.config.version == 1)
            with RegistryClient("client-1", "client") as client:
                wait_for(lambda: len(client.ingest_nodes) == 1)
                assert client.ingest_nodes[0].address == "127.0.0.1:50051"
                subprocess.run([ctl, "-config", path, "report_interval", "15"], check=True)
                for version, enabled in [(3, False), (4, True)]:
                    subprocess.run([ctl, "-config", path, "ingest", "ingest-1",
                                    "on" if enabled else "off"], check=True)
                    wait_for(lambda: ingest.config.version == version
                             and ingest.config.enabled == enabled
                             and bool(client.ingest_nodes) == enabled)
                    assert ingest.config.report_interval == 15
    finally:
        server.terminate()
        server.wait(timeout=5)
