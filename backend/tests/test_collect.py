import asyncio
import socket
from unittest.mock import patch

import pytest
from icmplib import Host, SocketPermissionError
from lanbridge_agent import collect
from lanbridge_agent.cli import load
from lanbridge_agent.store import Store
from pysnmp.carrier.asyncio.dgram import udp
from pysnmp.entity import config
from pysnmp.entity.rfc3413 import cmdrsp, context
from pysnmp.proto.rfc1902 import Counter64, TimeTicks

IP = "127.0.0.1"
DEVICE = {"address": IP, "device_id": "loopback", "interface": 1}


def test_probe_outcomes():
    with patch.object(collect, "ping") as ping:
        assert collect.reachability(DEVICE, [])["error"] == "not_allowed"
        ping.assert_not_called()
        ping.return_value = Host(IP, 3, [18, 12])
        check = collect.reachability(DEVICE, [IP])
        assert check["latency_ms"] == 15 and check["loss_pct"] == 33.33
        ping.return_value = Host(IP, 3, [])
        check = collect.reachability(DEVICE, [IP])
        assert check["latency_ms"] is None and check["loss_pct"] == 100
        ping.side_effect = SocketPermissionError(False)
        check = collect.reachability(DEVICE, [IP])
        assert check["error"] == "icmp_unavailable" and check["loss_pct"] is None


def test_snmpv3_loopback(monkeypatch):
    # A local, read-only responder with known interface counters.
    class Interface:
        def read_variables(self, *oids, **kwargs):
            data = {6: Counter64(800), 10: Counter64(200), 19: TimeTicks(11)}
            return [(oid, data[oid[-2]]) for oid, _ in oids]

    async def exchange():
        snmp = collect.snmp
        engine = snmp.SnmpEngine()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((IP, 0))
            monkeypatch.setattr(collect, "SNMP_PORT", sock.getsockname()[1])
            config.add_transport(
                engine, udp.DOMAIN_NAME, udp.UdpTransport().open_server_mode(sock=sock)
            )
            config.add_v3_user(
                engine,
                "test",
                snmp.USM_AUTH_HMAC192_SHA256,
                "fixture-auth",
                snmp.USM_PRIV_CFB128_AES,
                "fixture-privacy",
            )
            ctx = context.SnmpContext(engine)
            ctx.unregister_context_name(b"")
            ctx.register_context_name(b"", Interface())
            cmdrsp.GetCommandResponder(engine, ctx)
            try:
                result = {}
                baselines = {}
                creds = {
                    IP: {
                        "user": "test",
                        "auth": "fixture-auth",
                        "privacy": "fixture-privacy",
                    }
                }
                await collect.interfaces([DEVICE], [result], creds, baselines)
                assert result["snmp"] == "baseline"
                assert baselines[(IP, 1)][1:] == (800, 200, 11)
                await collect.interfaces([DEVICE], [result], creds, baselines)
                assert result["snmp"] == "ok" and result["in_bps"] == 0
            finally:
                engine.close_dispatcher()
                await asyncio.sleep(0)

    asyncio.run(exchange())


def test_bandwidth_resets():
    prior = (10, 100, 200, 11)
    assert collect.rates(prior, (12, 110, 240, 11)) == {
        "snmp": "ok",
        "in_bps": 40,
        "out_bps": 160,
    }
    for value in ((12, 110, 240, 12), (12, 50, 240, 11), (10, 110, 240, 11)):
        assert collect.rates(prior, value) == {"snmp": "baseline"}


@pytest.mark.parametrize(
    "server,address",
    [
        ("http://example.com", IP),
        ("https://example.com", "169.254.169.254"),
        ("https://example.com", "example.com"),
    ],
)
def test_unsafe_config(tmp_path, server, address):
    path = tmp_path / "agent.toml"
    path.write_text(f'server="{server}"\nallow=["{address}"]')
    with pytest.raises(ValueError):
        load(path)


def test_queue_expiry_and_replay_limit(tmp_path):
    store = Store(tmp_path / "queue")
    with patch("lanbridge_agent.store.time.time", return_value=1):
        store.add({"old": True})
    for i in range(9):
        store.add({"sequence": i})
    assert store.get("dropped") == 1 and store.pending() == 9
    batches = list(store.next_batches())
    assert (
        len(batches) == 6
        and batches[0][1] == b'{"sequence":8}'
        and batches[1][1] == b'{"sequence":0}'
    )
    store.db.close()


def test_queue_byte_limit_and_drop_count(tmp_path, monkeypatch):
    monkeypatch.setattr("lanbridge_agent.store.MAX_BYTES", 10)
    store = Store(tmp_path / "store")
    store.add({"n": 1})
    store.add({"n": 2})
    ((row, body),) = store.next_batches()
    assert body == b'{"n":2}' and store.get("dropped") == 1
    store.remove(row, True)
    assert store.get("dropped") == 2 and store.pending() == 0
    store.db.close()
