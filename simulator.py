#!/usr/bin/env python3
"""Lokale webinterface en seriële verwerking voor de Stephanie-simulator."""

import argparse
import json
import logging
import signal
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from protocol import profile, response, Parser
from lung import DEFAULT_LUNG, simulate

VERSION = "1.8"
DEFAULT_PORT = "/dev/cu.usbserial-FTF8UHHF"
ROOT = Path(__file__).parent
SUPPORTED_BAUDRATES = (1200, 2400, 4800, 9600, 19200)
MAX_LOG_LINES = 150
MAX_REQUEST_BYTES = 50000
SERIAL_READ_TIMEOUT = 0.1
SERIAL_WRITE_TIMEOUT = 3
WORKER_JOIN_TIMEOUT = 4


class Simulator:
    """Beheer gevalideerde waarden en de seriële verbinding voor de web-API."""

    def __init__(self):
        self.lock = threading.RLock()
        self.port = None
        self.thread = None
        self.stop_event = threading.Event()
        self.logs = []
        self.rx = 0
        self.tx = 0
        self.error = ""
        self.p = profile(1)
        self.mode_catalogue = [
            {"number": number, "modes": definition["modes"], "vents": definition["enums"]}
            for number in range(1, 5)
            for definition in [profile(number)]
        ]
        self.values = {s["name"]: None for s in self.p["signals"]}
        self.values.update(
            PEEP=5,
            PIP=20,
            Pmean=9,
            Pplat=18,
            ExpTi=1.1,
            InsTi=0.4,
            TVin=15,
            TVex=14,
            MVin=0.6,
            MVexp=0.56,
            RRaw=40,
            FIO_2=30,
            SpO_2=97,
            PULSE=140,
            sPIP=20,
            sPEEP=5,
            sInsTi=0.4,
            sFIO_2=30,
            sTubeD=3,
            sRRaw=40,
            sExpTi=1.1,
        )
        self.status = dict(
            enabled=1, general=0, inop=0, alarm=0, mode=1, vent=1, supp=0
        )
        self.lung, measured, self.waveform = self.model(self.values, DEFAULT_LUNG, self.p, self.status)
        self.values.update(measured)

    @staticmethod
    def model(values, settings, definition, status):
        mode = next(c["label"] for c in definition["modes"] if c["value"] == status["mode"])
        vent = next(c["label"] for c in definition["enums"] if c["value"] == status["vent"])
        lung, measured, waveform = simulate(values, settings, mode, vent)
        for signal in definition["signals"]:
            name = signal["name"]
            if measured.get(name) is not None:
                measured[name] = round(round(measured[name] / signal["scale"]) * signal["scale"], 8)
        return lung, measured, waveform

    def log(self, message):
        """Registreer een bericht in het begrensde interfacelog en het sessielog."""
        line = time.strftime("%H:%M:%S") + " " + message
        with self.lock:
            self.logs.append(line)
            self.logs = self.logs[-MAX_LOG_LINES:]
        logging.info(line)

    def snapshot(self):
        """Geef de status als JSON terug, zonder het binaire specificatietelegram."""
        with self.lock:
            profile_data = {
                key: value for key, value in self.p.items() if key != "spec"
            }
            return dict(
                profile=profile_data,
                mode_catalogue=self.mode_catalogue,
                values=self.values,
                status=self.status,
                connected=self.port is not None,
                rx=self.rx,
                tx=self.tx,
                error=self.error,
                logs=self.logs,
                port=DEFAULT_PORT,
                version=VERSION,
                lung=self.lung, waveform=self.waveform,
            )

    def configure(self, data):
        """Valideer alle instellingen voordat de actieve configuratie wordt vervangen."""
        with self.lock:
            selected_profile = profile(int(data["profile"]))
            values = {
                signal["name"]: (
                    None
                    if data["values"].get(signal["name"]) in ("", None)
                    else float(data["values"][signal["name"]])
                )
                for signal in selected_profile["signals"]
            }
            status = {k: int(data["status"][k]) for k in self.status}
            for key, group in [
                ("mode", "modes"),
                ("vent", "enums"),
                ("supp", "enums"),
                ("alarm", "alarms"),
                ("general", "general"),
                ("inop", "inops"),
            ]:
                if status[key] not in [
                    choice["value"] for choice in selected_profile[group]
                ]:
                    raise ValueError("Ongeldige keuze: " + key)
            if status["enabled"] not in (0, 1):
                raise ValueError("Ongeldige alarmstatus")
            lung, measured, waveform = self.model(values, data.get("lung", self.lung), selected_profile, status)
            values.update(measured)
            response(
                selected_profile, values, status
            )  # Volledige validatie vóór vervanging van de configuratie als één geheel.
            self.p, self.values, self.status = (
                selected_profile,
                values,
                status,
            )
            self.lung, self.waveform = lung, waveform
            self.log("Waarden toegepast; profiel " + str(selected_profile["number"]))

    def start(self, name, baud):
        """Open de seriële poort en start de verzoekverwerking op de achtergrond."""
        self.stop()
        import serial

        if baud not in SUPPORTED_BAUDRATES:
            raise ValueError("Ongeldige baudrate")
        self.port = serial.Serial(
            name,
            baudrate=baud,
            bytesize=8,
            parity="N",
            stopbits=1,
            timeout=SERIAL_READ_TIMEOUT,
            write_timeout=SERIAL_WRITE_TIMEOUT,
            rtscts=False,
            dsrdtr=False,
            xonxoff=False,
            exclusive=True,
        )
        self.error = ""
        self.rx = self.tx = 0
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        self.log(f"Luistert op {name}, {baud} baud 8N1 — simulator versie {VERSION}")

    def stop(self):
        """Beëindig de achtergrondverwerking en sluit de seriële verbinding."""
        self.stop_event.set()
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=WORKER_JOIN_TIMEOUT)
        if self.port:
            self.port.close()
        self.port = None
        self.thread = None

    def run(self):
        """Beantwoord EC10-verzoeken met de laatst gevalideerde configuratie."""
        parser = Parser()
        connection = self.port
        try:
            while not self.stop_event.is_set():
                raw = connection.read(1)
                if raw and connection.in_waiting:
                    raw += connection.read(connection.in_waiting)
                if not raw:
                    continue
                self.log("RX " + raw.hex(" "))
                self.rx += len(raw)
                for kind, request in parser.feed(raw):
                    with self.lock:
                        reply = (
                            self.p["spec"]
                            if kind == "spec"
                            else response(self.p, self.values, self.status)
                        )
                        context = (
                            f"profiel={self.p['number']} "
                            f"mode={self.status['mode']} "
                            f"vent={self.status['vent']} "
                            f"supp={self.status['supp']}"
                        )
                    self.log("Aanvraag herkend " + kind + " " + request.hex(" "))
                    sent = connection.write(reply)
                    if sent != len(reply):
                        raise IOError("Onvolledig verzonden antwoord")
                    connection.flush()
                    self.tx += 1
                    self.log(
                        f"TX {kind}: {len(reply)} bytes "
                        + (
                            reply.hex(" ")
                            if kind == "data"
                            else reply[:24].hex(" ") + " …"
                        )
                        + " "
                        + context
                    )
        except Exception as e:
            self.error = str(e)
            self.log("FOUT " + str(e))
        finally:
            connection.close()
            self.port = None


SIM = Simulator()


class Handler(BaseHTTPRequestHandler):
    """Bied de lokale interface en de JSON-API met oorsprongscontrole aan."""

    def log_message(self, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/state":
            return self.send_json(SIM.snapshot())
        if self.path == "/api/ports":
            from serial.tools import list_ports

            ports = (
                [str(path) for path in Path("/dev").glob("cu*")]
                if sys.platform == "darwin"
                else [p.device for p in list_ports.comports()]
            )
            return self.send_json(sorted(set(ports)))
        if self.path in ("/", "/index.html"):
            body = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        # Accepteer uitsluitend lokale interfaceverzoeken met een toegestane oorsprong.
        if self.headers.get("Origin") not in (
            None,
            "http://127.0.0.1:" + str(self.server.server_port),
            "http://localhost:" + str(self.server.server_port),
        ):
            return self.send_json({"error": "Ongeldige oorsprong"}, 403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_REQUEST_BYTES:
                raise ValueError("Aanvraag te groot")
            data = json.loads(self.rfile.read(length))
            if self.path == "/api/config":
                SIM.configure(data)
            elif self.path == "/api/start":
                SIM.start(data["port"], int(data["baud"]))
            elif self.path == "/api/stop":
                SIM.stop()
            else:
                raise ValueError("Onbekende actie")
            self.send_json({"ok": True})
        except Exception as e:
            self.send_json({"error": str(e)}, 400)


def _request_shutdown(signum, frame):
    """Onderbreek de hoofdthread zodat verbindingen ordelijk worden gesloten."""
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--web-port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(
        filename=ROOT / "session.log",
        level=logging.INFO,
        format="%(asctime)s %(message)s",
    )
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.web_port), Handler)
    except OSError as error:
        print(
            f"Webserver kan niet starten op poort {args.web_port}: {error}.\n"
            "Controleer of een eerdere simulator nog actief of gepauzeerd is.\n"
            "Beëindig deze met Ctrl+C; Ctrl+Z pauzeert het programma.",
            file=sys.stderr,
        )
        return 1
    signal.signal(signal.SIGTERM, _request_shutdown)
    print("Stephanie SIMULATIE — alleen testopstelling zonder patiënt.")
    print(f"Open http://127.0.0.1:{args.web_port}")
    if not args.no_browser:
        webbrowser.open(f"http://127.0.0.1:{args.web_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            SIM.stop()
        finally:
            server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
