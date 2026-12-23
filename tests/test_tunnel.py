"""Exercise XKNX's UDP tunnel against a loopback peer using wire packets."""

import asyncio
import contextlib
import struct

from opendali.sim import Gear, SimBus
from test_knx import gateway
from xknx.io import ConnectionConfig, ConnectionType


class Peer(asyncio.DatagramProtocol):
    def __init__(self):
        self.connected = asyncio.Event()
        self.confirmed = asyncio.Event()
        self.replies = asyncio.Queue()
        self.acks = asyncio.Queue()

    def connection_made(self, transport):
        self.transport = transport
        self.port = transport.get_extra_info("sockname")[1]

    def send(self, service, body):
        packet = struct.pack(">HHH", 0x0610, service, 6 + len(body)) + body
        self.transport.sendto(packet, self.remote)

    def datagram_received(self, packet, remote):
        self.remote = remote
        service = int.from_bytes(packet[2:4], "big")
        body = packet[6:]
        if service == 0x0205:
            self.send(
                0x0206,
                bytes.fromhex("0100 0801 7F000001")
                + self.port.to_bytes(2, "big")
                + bytes.fromhex("0404 1101"),
            )
            self.connected.set()
        elif service == 0x0207:
            self.send(0x0208, b"\x01\x00")
        elif service == 0x0209:
            self.send(0x020A, b"\x01\x00")
        elif service == 0x0420:
            self.send(0x0421, body[:4])
            self.replies.put_nowait(body[4:])
            # L_Data.con confirms the outgoing GroupValueResponse.
            self.send(0x0420, bytes.fromhex("04 01 02 00 2E") + body[5:])
        elif service == 0x0421:
            self.acks.put_nowait(body)
            if body == bytes.fromhex("04 01 02 00"):
                self.confirmed.set()

    def telegram(self, sequence, apdu):
        # L_Data.ind, source 1.1.2, destination 1/1/2.
        self.send(
            0x0420,
            bytes([4, 1, sequence, 0])
            + bytes.fromhex("29 00 BC E0 1102 0902")
            + bytes([len(apdu) - 1])
            + apdu,
        )


async def tunnel():
    loop = asyncio.get_running_loop()
    transport, peer = await loop.create_datagram_endpoint(
        Peer, local_addr=("127.0.0.1", 0)
    )
    bus = SimBus(Gear(0))
    bridge = gateway(bus)
    cfg = ConnectionConfig(
        connection_type=ConnectionType.TUNNELING,
        local_ip="127.0.0.1",
        gateway_ip="127.0.0.1",
        gateway_port=peer.port,
        auto_reconnect=False,
    )
    worker = asyncio.create_task(bridge.run(cfg))
    try:
        await peer.connected.wait()
        peer.telegram(0, bytes.fromhex("00 80 40"))
        assert await peer.acks.get() == bytes.fromhex("04 01 00 00")
        peer.telegram(1, bytes.fromhex("00 00"))
        assert await peer.acks.get() == bytes.fromhex("04 01 01 00")
        reply = await peer.replies.get()
        assert reply[0] == 0x11
        assert reply[6:] == bytes.fromhex("0902 02 00 40 40")
        await peer.confirmed.wait()
        assert bus.requests == [b"W0040\n", b"Q01A0\n"]
    finally:
        worker.cancel()
        try:
            with contextlib.suppress(asyncio.CancelledError):
                await worker
        finally:
            transport.close()


def test_tunnel():
    asyncio.run(asyncio.wait_for(tunnel(), 5))
