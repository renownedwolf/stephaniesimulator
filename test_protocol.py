"""Regression tests for Stephanie profiles, telegrams and live serial updates."""

import os
import pty
import time
import unittest

from protocol import Parser, crc, profile, response
from simulator import Simulator

SPEC_REQUEST = bytes.fromhex("010c48502d5675654c696e6b2d316189")
DATA_REQUEST = bytes.fromhex("02006662")
DATA_RESPONSE_BYTES = 103
EXCHANGE_TIMEOUT = 3
READ_CHUNK_BYTES = 8192


def alarm_status():
    """Return an independent status fixture for each test."""
    return dict(enabled=1, general=0, inop=0, alarm=0, mode=0, vent=0, supp=0)


def exchange(master, request, expected_bytes):
    """Send a request through a pseudo-terminal and collect its response."""
    os.write(master, request)
    received = bytearray()
    deadline = time.monotonic() + EXCHANGE_TIMEOUT
    while len(received) < expected_bytes and time.monotonic() < deadline:
        try:
            received.extend(os.read(master, READ_CHUNK_BYTES))
        except BlockingIOError:
            time.sleep(0.01)
    return bytes(received)


class ProtocolTests(unittest.TestCase):
    """Check protocol behavior against known requests and expected wire bytes."""

    def test_tables_crc_and_fields(self):
        for number in range(1, 5):
            with self.subTest(profile=number):
                definition = profile(number)
                specification = definition["spec"]
                self.assertEqual(len(definition["signals"]), 44)
                self.assertEqual(
                    len(specification),
                    int.from_bytes(specification[2:4], "big") + 6,
                )

    def test_crc_known(self):
        self.assertEqual(crc(b"123456789"), 0x31C3)

    def test_stream(self):
        parser = Parser()
        self.assertEqual(parser.feed(b"noise" + DATA_REQUEST[:2]), [])
        requests = parser.feed(DATA_REQUEST[2:] + DATA_REQUEST)
        self.assertEqual([kind for kind, _ in requests], ["data", "data"])

    def test_observed_ec10_recognition(self):
        for split in range(1, len(SPEC_REQUEST)):
            with self.subTest(split=split):
                parser = Parser()
                self.assertEqual(parser.feed(SPEC_REQUEST[:split]), [])
                self.assertEqual(
                    parser.feed(SPEC_REQUEST[split:]), [("spec", SPEC_REQUEST)]
                )

        parser = Parser()
        self.assertEqual(
            parser.feed(SPEC_REQUEST + SPEC_REQUEST),
            [("spec", SPEC_REQUEST), ("spec", SPEC_REQUEST)],
        )

        for trailing_byte in (0, 1):
            with self.subTest(trailing_byte=trailing_byte):
                parser = Parser()
                requests = parser.feed(
                    SPEC_REQUEST + bytes([trailing_byte]) + DATA_REQUEST
                )
                self.assertEqual([kind for kind, _ in requests], ["spec", "data"])

        parser = Parser()
        self.assertEqual(parser.feed(SPEC_REQUEST[:-1] + b"\x88"), [])

    def test_data(self):
        for number in range(1, 5):
            with self.subTest(profile=number):
                definition = profile(number)
                status = alarm_status()
                telegram = response(definition, {"PEEP": 5, "FIO_2": 30}, status)

                self.assertEqual(len(telegram), DATA_RESPONSE_BYTES)
                self.assertEqual(telegram[:2], b"\x82\x63")
                self.assertEqual(telegram[6:10], bytes.fromhex(definition["identity"]))
                # First numeric: PEEP 5 / scale 0.1 = 50.
                self.assertEqual(telegram[10:12], b"\x00\x32")
                # PIP was omitted and must be encoded as unavailable.
                self.assertEqual(telegram[12:14], b"\x7f\xff")
                self.assertEqual(
                    crc(telegram[:-2]), int.from_bytes(telegram[-2:], "big")
                )
                with self.assertRaises(ValueError):
                    response(definition, {"PIP": 200}, status)

    def test_serial_roundtrip(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, slave)
        self.addCleanup(os.close, master)
        os.set_blocking(master, False)

        simulator = Simulator()
        # Cleanups run in reverse order: stop before closing terminal handles.
        self.addCleanup(simulator.stop)
        simulator.start(os.ttyname(slave), 19200)

        specification = simulator.p["spec"]
        self.assertEqual(
            exchange(master, SPEC_REQUEST, len(specification)), specification
        )
        telegram = exchange(master, DATA_REQUEST, DATA_RESPONSE_BYTES)
        self.assertEqual(
            telegram, response(simulator.p, simulator.values, simulator.status)
        )
        self.assertEqual(simulator.tx, 2)

        connection, worker = simulator.port, simulator.thread
        simulator.configure(
            {
                "profile": 1,
                "values": dict(simulator.values, PIP=27, PEEP=7, FIO_2=45),
                "status": dict(simulator.status, alarm=1),
            }
        )
        self.assertIs(simulator.port, connection)
        self.assertIs(simulator.thread, worker)

        changed = exchange(master, DATA_REQUEST, DATA_RESPONSE_BYTES)
        self.assertEqual(changed[5], 1)  # Active device alarm.
        self.assertEqual(changed[10:14], bytes.fromhex("0046010e"))  # PEEP / PIP.
        self.assertEqual(changed[38:40], bytes.fromhex("002d"))  # FiO2 45%.
        self.assertEqual(simulator.tx, 3)


if __name__ == "__main__":
    unittest.main()
