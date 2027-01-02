import argparse
import logging
import os
import random
import sqlite3
import time
import tomllib
from datetime import UTC, datetime
from getpass import getpass
from importlib.metadata import version
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from uuid import UUID, uuid4

import httpx

from .collect import collect, host
from .store import Store


def load(path):
    local = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    server = httpx.URL(local["server"])
    if (
        not server.host
        or server.userinfo
        or server.path != "/"
        or server.query
        or server.fragment
        or (
            server.scheme != "https"
            and not (server.scheme == "http" and server.host == "127.0.0.1")
        )
    ):
        raise ValueError("Use HTTPS or local loopback")
    allowed = local["allow"]
    if not isinstance(allowed, list) or not all(
        any(
            IPv4Address(ip) in IPv4Network(net)
            for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.1/32")
        )
        for ip in allowed
    ):
        raise ValueError("Invalid local address")
    for address, keys in local.get("snmp", {}).items():
        if (
            address not in allowed
            or not keys["user"]
            or min(len(keys["auth"]), len(keys["privacy"])) < 8
        ):
            raise ValueError("Invalid SNMP settings")
    local["server"] = str(server).rstrip("/")
    return local


def now():
    return datetime.now(UTC).isoformat()


class Agent:
    def __init__(self, local, store, client):
        self.local, self.store, self.client = local, store, client
        self.config = store.get("config", {"revision": 0, "devices": []})
        self.baselines = {}
        self.retry_at = self.next_interface = self.failures = 0
        self.offset = None

    def pair(self, code):
        if self.store.get("identity"):
            raise ValueError("State already paired")
        result = (
            self.client.post("enroll", json={"code": code}).raise_for_status().json()
        )
        self.store.set("identity", {"server": self.local["server"], **result})
        print("Paired agent", result["agent_id"])

    def connect(self):
        identity = self.store.get("identity")
        if (
            not identity
            or "token" not in identity
            or identity["server"] != self.local["server"]
        ):
            raise SystemExit(
                "Pair this state directory with the configured server first."
            )
        self.client.headers["Authorization"] = "Bearer " + identity["token"]

    def sync(self):
        status = {
            "version": version("lanbridge-agent"),
            "revision": self.config["revision"],
            "queued": self.store.pending(),
            "dropped": self.store.get("dropped", 0),
            "last_poll": self.store.get("last_poll"),
            "last_upload": self.store.get("last_upload"),
            "clock_offset_s": self.offset,
        }
        info = self.client.post("heartbeat", json=status).raise_for_status().json()
        self.offset = round(
            datetime.fromisoformat(info["server_time"]).timestamp() - time.time(), 2
        )
        if info["revision"] != self.config["revision"]:
            data = self.client.get("config").raise_for_status().json()
            if data["revision"] < 1 or len(data["devices"]) > 64:
                raise ValueError("Invalid configuration")
            for device in data["devices"]:
                UUID(device["device_id"])
                IPv4Address(device["address"])
                if (
                    device["interface"] is not None
                    and not 1 <= device["interface"] <= 2147483647
                ):
                    raise ValueError("Invalid interface")
            self.store.set("config", data)
            self.config = data
            self.baselines.clear()
            self.next_interface = 0

    def sample(self):
        if not self.config["revision"]:
            return
        start = time.monotonic()
        observed = now()
        checks = collect(
            self.config["devices"],
            self.local,
            self.baselines,
            start >= self.next_interface,
        )
        if start >= self.next_interface:
            self.next_interface = start + 60
        self.store.add(
            {
                "batch_id": str(uuid4()),
                "observed_at": observed,
                "revision": self.config["revision"],
                "host": host(),
                "checks": checks,
            }
        )
        self.store.set("last_poll", observed)

    def flush(self):
        for row_id, raw in self.store.next_batches():
            response = self.client.post(
                "batches", content=raw, headers={"Content-Type": "application/json"}
            )
            rejected = response.status_code in (409, 413, 422)
            if rejected:
                logging.getLogger(__name__).error(
                    "Rejected sample (%s)", response.status_code
                )
            else:
                response.raise_for_status()
                if response.json().get("stored") is not True:
                    raise ValueError("Missing acknowledgement")
                self.store.set("last_upload", now())
            self.store.remove(row_id, rejected)

    def backoff(self, error):
        response = getattr(error, "response", None)
        if response is not None and response.status_code in (401, 403):
            self.store.set("identity", {"revoked": True})
            raise SystemExit("Credential rejected. Collection stopped.")
        self.failures += 1
        wait = min(300, 30 * 2 ** min(4, self.failures - 1) * random.uniform(0.8, 1.2))
        if response is not None and response.headers.get("retry-after", "").isdigit():
            wait = max(wait, int(response.headers["retry-after"]))
        self.retry_at = time.monotonic() + wait
        logging.getLogger(__name__).warning(
            "Server sync failed (%s), pending batches: %d",
            type(error).__name__,
            self.store.pending(),
        )

    def cycle(self):
        if time.monotonic() >= self.retry_at:
            try:
                self.sync()
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
                self.backoff(error)
        self.sample()
        if time.monotonic() >= self.retry_at:
            try:
                self.flush()
                self.failures = 0
                return True
            except (httpx.HTTPError, ValueError) as error:
                self.backoff(error)
        return False


def main():
    parser = argparse.ArgumentParser(description="LANBridge local monitor")
    parser.add_argument("action", choices=("pair", "once", "run"))
    parser.add_argument("--config", type=Path, default=Path("agent.toml"))
    args = parser.parse_args()
    if os.name == "posix":
        os.umask(0o077)
    try:
        local = load(args.config)
        store = Store(args.config.with_name("agent.sqlite3"))
        with httpx.Client(
            base_url=local["server"] + "/api/v1/agent/", timeout=5, trust_env=False
        ) as client:
            agent = Agent(local, store, client)
            if args.action == "pair":
                agent.pair(getpass("One-time pairing code: ").strip())
                return
            agent.connect()
            while True:
                start = time.monotonic()
                dropped = store.get("dropped", 0)
                ok = agent.cycle()
                if args.action == "once":
                    if store.get("dropped", 0) > dropped:
                        raise SystemExit("Samples dropped. Check the agent log.")
                    if not ok:
                        raise SystemExit("Sync pending. Run again when connected.")
                    print("Sync complete. Queued batches:", store.pending())
                    return
                time.sleep(max(0, 30 - (time.monotonic() - start)))
    except KeyboardInterrupt:
        return
    except (
        httpx.HTTPError,
        httpx.InvalidURL,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        sqlite3.Error,
    ) as error:
        raise SystemExit(
            f"Agent failed ({type(error).__name__}). Check configuration and pairing."
        ) from None
