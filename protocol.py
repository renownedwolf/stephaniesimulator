"""Profielen, telegramcodering en verzoekverwerking voor de Stephanie Open Interface.

De profieldefinities zijn afkomstig uit de aangeleverde .rpt- en .bin-bestanden
van Stephanie 1.1.0. Protocolgrenzen beschrijven overdraagbare waarden.
De simulator begrenst daarnaast percentages en niet-negatieve grootheden.
"""

import binascii
import math
import re
import struct
from pathlib import Path

ROOT = Path(__file__).parent
SIGNAL_COUNT = 44
IDENTITY_LENGTH = 4
DATA_PAYLOAD_LENGTH = 99
DATA_RESPONSE_ID = 0x82
UNAVAILABLE_VALUE = 0x7FFF

UNIT_LABELS = {
    "_C": "°C",
    "rpm": "/min",
    "mbar/_l/s": "mbar/(l/s)",
    "ml_^2/sec": "ml²/s",
}
NONNEGATIVE_SIGNALS = {
    "ExpTi", "InsTi", "TVin", "TVex", "SpTVex", "MVin", "MVexp",
    "SpMVe", "RRaw", "SpAWRR", "MRR", "Rstat", "Cdyn", "COMP",
    "DCO_2", "TC", "PULSE", "SpHb", "SpOC", "ETCO_2", "HFVAmp",
    "sPIP", "sPEEP", "sInsTi", "sIE 1:", "sRRaw", "sExpTi", "sTubeD",
}


def crc(data):
    """Bereken de CRC-16 voor de Open Interface met nul als beginwaarde."""
    return binascii.crc_hqx(data, 0)


def frame(data):
    """Voeg de CRC toe met de meest significante byte als eerste."""
    return data + struct.pack(">H", crc(data))


# Exacte verzoekpatronen aangetroffen in IntellibridgeLibProcessMessage op 0x25ba58.
# Geef voorrang aan het waargenomen patroon van 15 bytes. Een herhaald verzoek
# mag niet als de ontbrekende laatste CRC-byte van het voorgaande verzoek gelden.
REQUESTS = {
    bytes.fromhex("010c48502d5675654c696e6b2d316189"): "spec",
    bytes.fromhex("010c48502d5675654c696e6b2d31618901"): "spec",
    frame(b"\x01\x0cHP-VueLink-1a"): "spec",
    bytes.fromhex("010953494d554c41544f526189"): "spec",
    frame(b"\x01\x09SIMULATOR"): "spec",
    bytes.fromhex("02006662"): "data",
}


def _signal_units(text):
    """Lees de eenheden uit de signaalindex, inclusief signaalnamen met spaties."""
    units = {}
    for line in text.splitlines():
        columns = line.split("|")
        if len(columns) < 3 or columns[0].strip() not in {
            "MEASUREMENT NUMERIC", "SETTING NUMERIC"
        }:
            continue
        name = re.split(r"\s{2,}", columns[1].strip())[0]
        unit_column = columns[2].strip()
        unit = unit_column.split()[0] if unit_column else ""
        units[name] = UNIT_LABELS.get(unit, unit)
    return units


def _input_limits(name, unit, protocol_minimum, protocol_maximum):
    """Bepaal de invoergrenzen van de simulator en de grondslag daarvan."""
    if unit == "%":
        return max(0, protocol_minimum), min(100, protocol_maximum), "percentage"
    if name in NONNEGATIVE_SIGNALS:
        return max(0, protocol_minimum), protocol_maximum, "nonnegative"
    return protocol_minimum, protocol_maximum, "protocol"


def _signals(text):
    units = _signal_units(text)
    blocks = re.findall(
        r'data part for "([^"]+)" \((MEASUREMENT NUMERIC|SETTING NUMERIC)\):'
        r"(.*?)(?=  data part for|==== LIST)",
        text,
        re.S,
    )
    signals = []
    for name, kind, body in blocks:
        raw_minimum, raw_maximum = map(
            int,
            re.search(r"allowed range: (-?\d+) \.\. (-?\d+)", body).groups(),
        )
        represented_minimum, represented_maximum = map(
            float,
            re.search(
                r"represented range: (-?[\d.]+) \.\. ([\d.]+)", body
            ).groups(),
        )
        scale = (
            abs(represented_minimum / raw_minimum)
            if raw_minimum
            else represented_maximum / raw_maximum
        )
        protocol_minimum = round(raw_minimum * scale, 8)
        protocol_maximum = round(raw_maximum * scale, 8)
        unit = units[name]
        minimum, maximum, basis = _input_limits(
            name, unit, protocol_minimum, protocol_maximum
        )
        signals.append({
            "name": name,
            "kind": kind,
            "scale": scale,
            "minimum": minimum,
            "maximum": maximum,
            "unit": unit,
            "range_basis": basis,
            "protocol_minimum": protocol_minimum,
            "protocol_maximum": protocol_maximum,
        })
    return signals


def _choices(text, heading):
    section = text.split("==== " + heading + " ====")[1].split("====")[0]
    return [{"value": 0, "label": "Geen / leeg"}] + [
        {"value": int(index), "label": label}
        for index, label in re.findall(r'^\s*(\d+)\s+"([^"]+)"', section, re.M)
    ]


def profile(number):
    """Laad een profiel zonder het oorspronkelijke specificatietelegram te wijzigen."""
    profile_path = ROOT / "profiles" / f"spectabl_{number}_EN"
    text = profile_path.with_suffix(".rpt").read_text(encoding="latin-1")
    signals = _signals(text)
    identity = bytes(
        int(value, 16)
        for value in re.findall(
            r"<< 0x([0-9A-Fa-f]{2})\s+device identification", text
        )
    )
    specification = profile_path.with_suffix(".bin").read_bytes()
    assert crc(specification[:-2]) == int.from_bytes(specification[-2:], "big")
    assert len(signals) == SIGNAL_COUNT and len(identity) == IDENTITY_LENGTH

    return {
        "number": number,
        "signals": signals,
        "identity": identity.hex(),
        "spec": specification,
        "modes": _choices(text, "LIST of MODE STRINGS"),
        "enums": _choices(text, "LIST of ENUMERATION STRINGS"),
        "alarms": _choices(text, "LIST of ALARM STRINGS"),
        "inops": _choices(text, "LIST of INOP STRINGS"),
        "general": _choices(text, "LIST of GENERAL INOP STRINGS"),
    }


def _encode_value(signal, value):
    """Valideer een waarde en codeer deze als geschaald 16-bits getal met teken."""
    if value is None:
        raw_value = UNAVAILABLE_VALUE
    else:
        value = float(value)
        minimum, maximum = signal["minimum"], signal["maximum"]
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(
                f"Buiten invoerbereik: {signal['name']} "
                f"({minimum:g}–{maximum:g} {signal.get('unit', '')})"
            )
        scale = signal["scale"]
        raw_value = round(value / scale)
        if not round(minimum / scale) <= raw_value <= round(maximum / scale):
            raise ValueError("Buiten bereik: " + signal["name"])
    return struct.pack(">H", raw_value & 0xFFFF)


def response(p, values, status):
    """Stel het data-antwoord samen in de signaalvolgorde van het rapport."""
    payload = bytes(
        status[key] for key in ("enabled", "general", "inop", "alarm")
    )
    payload += bytes.fromhex(p["identity"])
    for signal in p["signals"]:
        payload += _encode_value(signal, values.get(signal["name"]))
    payload += bytes(status[key] for key in ("mode", "vent", "supp"))
    assert len(payload) == DATA_PAYLOAD_LENGTH
    return frame(bytes([DATA_RESPONSE_ID, DATA_PAYLOAD_LENGTH]) + payload)


class Parser:
    """Verwerk gefragmenteerde verzoeken en verwijder niet-herkende bytes."""

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer.extend(data)
        requests = []
        while self.buffer:
            buffered = bytes(self.buffer)
            match = next(
                (
                    (request, kind)
                    for request, kind in REQUESTS.items()
                    if buffered.startswith(request)
                ),
                None,
            )
            if match:
                request, kind = match
                del self.buffer[:len(request)]
                requests.append((kind, request))
                continue
            if any(request.startswith(buffered) for request in REQUESTS):
                break
            del self.buffer[0]
        return requests
