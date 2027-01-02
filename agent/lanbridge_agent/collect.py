import asyncio
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from statistics import median

import psutil
from icmplib import ICMPLibError, ping
from pyasn1.error import PyAsn1Error
from pysnmp.error import PySnmpError
from pysnmp.hlapi.v3arch import asyncio as snmp

SNMP_PORT = 161


def host():
    return {
        "cpu_pct": psutil.cpu_percent(interval=0.1),
        "memory_pct": psutil.virtual_memory().percent,
        "disk_pct": psutil.disk_usage(os.path.abspath(os.sep)).percent,
    }


def reachability(device, allowed):
    address = device["address"]
    result = {
        "device_id": device["device_id"],
        "address": address,
        "sent": 0,
        "replies": 0,
        "loss_pct": None,
        "latency_ms": None,
    }
    if address not in allowed:
        return dict(result, error="not_allowed")
    try:
        reply = ping(address, count=3, interval=0.2, timeout=2, privileged=False)
    except (ICMPLibError, OSError):
        return dict(result, error="icmp_unavailable")
    if reply.packets_sent != 3:
        return dict(result, error="icmp_unavailable")
    return dict(
        result,
        sent=3,
        replies=reply.packets_received,
        loss_pct=round((3 - reply.packets_received) * 100 / 3, 2),
        latency_ms=median(reply.rtts) if reply.rtts else None,
    )


async def counters(engine, address, index, credentials):
    # IF-MIB 64-bit input/output octets and the discontinuity marker.
    objects = [
        snmp.ObjectType(snmp.ObjectIdentity(f"1.3.6.1.2.1.31.1.1.1.{column}.{index}"))
        for column in (6, 10, 19)
    ]
    target = await snmp.UdpTransportTarget.create(
        (address, SNMP_PORT), timeout=2, retries=0
    )
    user = snmp.UsmUserData(
        credentials["user"],
        credentials["auth"],
        credentials["privacy"],
        authProtocol=snmp.USM_AUTH_HMAC192_SHA256,
        privProtocol=snmp.USM_PRIV_CFB128_AES,
    )
    error, status, _, values = await snmp.get_cmd(
        engine, user, target, snmp.ContextData(), *objects, lookupMib=False
    )
    if error or status:
        raise ValueError("No valid SNMP response")
    return tuple(int(value) for _, value in values)


def rates(previous, current):
    if previous:
        t0, rx0, tx0, marker0 = previous
        t, rx, tx, marker = current
        if t > t0 and marker == marker0 and rx >= rx0 and tx >= tx0:
            return {
                "snmp": "ok",
                "in_bps": 8 * (rx - rx0) / (t - t0),
                "out_bps": 8 * (tx - tx0) / (t - t0),
            }
    return {"snmp": "baseline"}


async def interfaces(devices, results, credentials, baselines):
    engine = snmp.SnmpEngine()

    async def sample(device, result):
        address, index = device["address"], device["interface"]
        if index is None or result.get("error") == "not_allowed":
            return
        result["interface"] = index
        key = (address, index)
        try:
            raw = await asyncio.wait_for(
                counters(engine, address, index, credentials[address]), timeout=6
            )
            current = (time.monotonic(), *raw)
            result.update(rates(baselines.get(key), current))
            baselines[key] = current
        except (
            PySnmpError,
            PyAsn1Error,
            KeyError,
            ValueError,
            TypeError,
            OSError,
        ) as exc:
            # A failing third-party device must not suppress the other readings.
            logging.getLogger(__name__).warning(
                "Interface check failed (%s)", type(exc).__name__
            )
            result["snmp"] = "unavailable"
            baselines.pop(key, None)

    try:
        await asyncio.gather(
            *(sample(d, r) for d, r in zip(devices, results, strict=True))
        )
    finally:
        engine.close_dispatcher()


def collect(devices, local, baselines, read_interfaces):
    with ThreadPoolExecutor(max_workers=32) as pool:
        results = list(pool.map(lambda d: reachability(d, local["allow"]), devices))
    if read_interfaces and any(d["interface"] is not None for d in devices):
        asyncio.run(interfaces(devices, results, local.get("snmp", {}), baselines))
    return results
