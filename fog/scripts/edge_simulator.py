"""
edge_simulator.py
-----------------
Simulerar en ESP32-H2 / ESP32-C6 edge-enhet (armband) som:
  1. Genererar accelerometerdata (normal rörelse eller fall-sekvens)
  2. Kör samma 3-fas falldetekteringsalgoritm som edge/src/accelerometer.c
  3. Publicerar ett MQTT-larm till fallarm/events när fall bekräftats

Syftet är att kunna dema hela fog-pipeline (MQTT -> AlarmService -> SQLite)
utan att den fysiska ESP32-enheten är inkopplad.

Användning:
    # Manuellt läge (tryck ENTER för att trigga ett fall)
    python edge_simulator.py --mode manual

    # Automatiskt läge (slumpar ett fall var 10-30 sekund)
    python edge_simulator.py --mode auto

    # Båda lägena samtidigt (manuell trigger + slumpade fall i bakgrunden)
    python edge_simulator.py --mode both

    # Anslut till en annan broker
    python edge_simulator.py --host 192.168.1.50 --port 1883

    # TLS (Fas C-1) — anslut på port 8883 med CA-verifiering
    python edge_simulator.py --port 8883 --tls-cafile fog/config/certs/ca.crt

    # mTLS (Fas C-3) — klientcertifikat för per-enhet-identitet
    python edge_simulator.py --port 8883 --tls-cafile fog/config/certs/ca.crt \
        --tls-certfile fog/config/certs/devices/esp32-sim.crt \
        --tls-keyfile  fog/config/certs/devices/esp32-sim.key

    # Ändra device-ID eller hur ofta auto-läget triggar
    python edge_simulator.py --mode auto --device-id armband-01 --auto-min 5 --auto-max 15
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import random
import signal
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

import paho.mqtt.client as mqtt


# Konstanter - MÅSTE matcha edge/src/accelerometer.h
ACCEL_FALL_THRESHOLD = 0.8      # under 0.8g => fritt fall
ACCEL_IMPACT_THRESHOLD = 2.0    # över 2.0g => impact
ACCEL_STILL_THRESHOLD = 1.2     # under 1.2g => stilla
ACCEL_STILL_DURATION_MS = 2000  # stillhet måste pågå minst 2 sek
SAMPLE_INTERVAL_MS = 150        # samma som vTaskDelay i accelerometer_task

MQTT_TOPIC = "fallarm/events"


class FallState(Enum):
    NONE = 0
    PHASE1 = 1       # fritt fall
    PHASE2 = 2       # impact, väntar på stillhet
    CONFIRMED = 3    # fall bekräftat


@dataclass
class AccelData:
    x: float
    y: float
    z: float

    @property
    def total(self) -> float:
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)


# Sensorgenerator - producerar normal rörelse eller fall-sekvens
class AccelerometerSimulator:
    """Genererar realistiska accelerometerdata. Tråd-säker."""

    def __init__(self) -> None:
        self._fall_sequence: list[AccelData] = []
        self._fall_index = 0
        self._lock = threading.Lock()
        self._accept_injects = True  # False under reset-perioden efter ett fall

    def inject_fall(self) -> bool:
        """Lägg in en fullständig fall-sekvens. Returnerar False om injects blockerade just nu."""
        with self._lock:
            if not self._accept_injects:
                return False

            seq: list[AccelData] = []

            # Fas 1: fritt fall i ~450 ms (3 samples @ 150 ms), total ~0.3-0.6g
            for _ in range(3):
                seq.append(AccelData(
                    x=random.uniform(-0.2, 0.2),
                    y=random.uniform(-0.2, 0.2),
                    z=random.uniform(0.2, 0.6),
                ))

            # Fas 2: impact i 1 sample, total > 2.0g (garanterat över tröskeln)
            seq.append(AccelData(
                x=random.uniform(-1.0, 1.0),
                y=random.uniform(-1.0, 1.0),
                z=random.uniform(2.2, 3.0),
            ))

            # Fas 3: stilla i ~2.5 sek (17 samples @ 150 ms), total ~1.0g
            still_samples = int((ACCEL_STILL_DURATION_MS + 500) / SAMPLE_INTERVAL_MS)
            for _ in range(still_samples):
                seq.append(AccelData(
                    x=random.uniform(-0.1, 0.1),
                    y=random.uniform(-0.1, 0.1),
                    z=random.uniform(0.95, 1.05),
                ))

            self._fall_sequence.extend(seq)
            return True

    def read(self) -> AccelData:
        """Returnerar nästa sample. Om en fall-sekvens är köad tas den, annars normal rörelse."""
        with self._lock:
            if self._fall_index < len(self._fall_sequence):
                data = self._fall_sequence[self._fall_index]
                self._fall_index += 1
                return data

        # Ingen fall-sekvens aktiv - slumpa normal rörelse runt 1g
        return AccelData(
            x=random.uniform(-0.15, 0.15),
            y=random.uniform(-0.15, 0.15),
            z=random.uniform(0.9, 1.1),
        )

    def begin_reset(self) -> None:
        """Kallas av main efter ett bekräftat fall för att blockera nya injects under återställning."""
        with self._lock:
            self._accept_injects = False
            self._fall_sequence.clear()
            self._fall_index = 0

    def end_reset(self) -> None:
        """Kallas av main när systemet är redo att ta emot nya fall igen."""
        with self._lock:
            self._accept_injects = True


# Falldetektering - EXAKT samma logik som accelerometer.c
class FallDetector:
    def __init__(self, logger: logging.Logger) -> None:
        self.state = FallState.NONE
        self._still_start_ms: Optional[float] = None
        self.logger = logger

    def reset(self) -> None:
        self.state = FallState.NONE
        self._still_start_ms = None

    def feed(self, data: AccelData) -> bool:
        """Matar in en sample. Returnerar True om ett fall bekräftas."""
        now_ms = time.monotonic() * 1000

        if self.state == FallState.NONE:
            if data.total < ACCEL_FALL_THRESHOLD:
                self.state = FallState.PHASE1
                self.logger.info("Fas 1: fritt fall detekterat (total=%.2fg)", data.total)

        elif self.state == FallState.PHASE1:
            if data.total > ACCEL_IMPACT_THRESHOLD:
                self.state = FallState.PHASE2
                self._still_start_ms = now_ms
                self.logger.info("Fas 2: impact detekterat (total=%.2fg)", data.total)

        elif self.state == FallState.PHASE2:
            if data.total < ACCEL_STILL_THRESHOLD:
                assert self._still_start_ms is not None, "still_start_ms måste vara satt i PHASE2"
                elapsed = now_ms - self._still_start_ms
                if elapsed > ACCEL_STILL_DURATION_MS:
                    self.state = FallState.CONFIRMED
                    self.logger.warning("FALL BEKRÄFTAT (stilla i %.0f ms)", elapsed)
                    return True
            else:
                # Rörelse igen -> troligen inte ett fall, nollställ
                self.logger.info("Rörelse återupptagen - återställer")
                self.reset()

        return False


# MQTT-publisher - bygger payload i det format alarm_service.py förväntar sig
class AlarmPublisher:
    def __init__(
        self,
        host: str,
        port: int,
        device_id: str,
        topic: str = MQTT_TOPIC,
        username: Optional[str] = None,
        password: Optional[str] = None,
        # Fas C-1: TLS
        tls_cafile: Optional[str] = None,
        # Fas C-3: mTLS
        tls_certfile: Optional[str] = None,
        tls_keyfile: Optional[str] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.device_id = device_id
        self.topic = topic
        self.logger = logging.getLogger("AlarmPublisher")
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2) # type: ignore
        if username:
            self.client.username_pw_set(username, password)
            self.logger.info("Autentiserar som '%s'", username)
        else:
            self.logger.warning("Ansluter ANONYMT (ingen --username angiven)")

        # Fas C-1/C-3: TLS / mTLS
        if tls_cafile:
            import ssl as _ssl
            self.client.tls_set(
                ca_certs=tls_cafile,
                certfile=tls_certfile,
                keyfile=tls_keyfile,
                tls_version=_ssl.PROTOCOL_TLS_CLIENT,
            )
            if tls_certfile and tls_keyfile:
                self.logger.info("mTLS aktiverad (CA=%s, cert=%s)", tls_cafile, tls_certfile)
            else:
                self.logger.info("TLS aktiverad (CA=%s)", tls_cafile)
        else:
            self.logger.warning("Ansluter OKRYPTERAT (ingen --tls-cafile angiven)")

    def connect(self) -> None:
        self.logger.info("Ansluter till MQTT-broker %s:%s", self.host, self.port)
        self.client.connect(self.host, self.port, keepalive=60)
        self.client.loop_start()

    def disconnect(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()

    def publish_fall(self) -> bool:
        """Publicerar ett larm. Returnerar True om brokern bekräftade, annars False."""
        payload = {
            "device_id": self.device_id,
            "event": "fall_detected",
            "severity": "high",
            "pulse": round(random.uniform(70, 110), 1),
            "spo2": round(random.uniform(94, 99), 1),
            "temperature": round(random.uniform(36.2, 37.4), 1),
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        msg = json.dumps(payload, ensure_ascii=False)
        info = self.client.publish(self.topic, msg, qos=1)
        info.wait_for_publish(timeout=5)
        if not info.is_published():
            self.logger.error("Timeout: broker bekräftade inte publicering inom 5s: %s", msg)
            return False
        self.logger.info("Publicerat till %s: %s", self.topic, msg)
        return True


# Huvudloop och input-trådar
stop_event = threading.Event()


def manual_trigger_thread(sim: AccelerometerSimulator, logger: logging.Logger) -> None:
    """Lyssnar på ENTER i stdin och injicerar ett fall i sensorströmmen."""
    logger.info("Manuellt läge: tryck ENTER för att trigga ett fall (Ctrl+C för att avsluta)")
    while not stop_event.is_set():
        try:
            line = sys.stdin.readline()
            if not line:
                break
            if sim.inject_fall():
                logger.info("=== MANUELL TRIGGER === (injicerar fall-sekvens)")
            else:
                logger.info("Manuell trigger ignorerad - systemet återställs efter föregående fall")
        except (EOFError, KeyboardInterrupt):
            break


def auto_trigger_thread(
    sim: AccelerometerSimulator,
    min_s: int,
    max_s: int,
    logger: logging.Logger,
) -> None:
    """Triggar slumpmässiga fall var min_s till max_s sekund."""
    logger.info("Auto-läge: triggar fall slumpvis mellan var %s:e och %s:e sekund", min_s, max_s)
    while not stop_event.is_set():
        wait = random.uniform(min_s, max_s)
        if stop_event.wait(wait):
            return
        if sim.inject_fall():
            logger.info("=== AUTO-TRIGGER === (injicerar fall-sekvens)")
        else:
            logger.info("Auto-trigger ignorerad - systemet återställs")


def handle_shutdown(signum, frame) -> None:
    logging.getLogger("main").info("Signal %s mottagen - stoppar simulator", signum)
    stop_event.set()


def configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)-20s | %(message)s",
        stream=sys.stdout,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ESP32 edge-simulator för Fall-Larm-projektet")
    parser.add_argument("--mode", choices=["manual", "auto", "both"], default="manual",
                        help="Trigg-läge: manuell (ENTER), auto (slumpmässigt), eller både och")
    parser.add_argument("--host", default="127.0.0.1", help="MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument("--topic", default=MQTT_TOPIC, help="MQTT topic")
    parser.add_argument("--device-id", default="esp32-sim", help="device_id i payload")
    parser.add_argument("--auto-min", type=int, default=10, help="Minsta antal sek mellan auto-fall")
    parser.add_argument("--auto-max", type=int, default=30, help="Största antal sek mellan auto-fall")
    parser.add_argument("--verbose", action="store_true", help="Logga varje accelerometersample")
    parser.add_argument("--username", default=None,
                        help="MQTT-användarnamn (alt. sätt via MQTT_USERNAME)")
    parser.add_argument("--password", default=None,
                        help="MQTT-lösenord (alt. sätt via MQTT_PASSWORD)")
    # Fas C-1/C-3: TLS
    parser.add_argument("--tls-cafile", default=None,
                        help="Sökväg till CA-certifikat för TLS-verifiering av brokern "
                             "(alt. sätt via MQTT_TLS_CAFILE)")
    parser.add_argument("--tls-certfile", default=None,
                        help="Klientcertifikat för mTLS (alt. sätt via MQTT_TLS_CERTFILE)")
    parser.add_argument("--tls-keyfile", default=None,
                        help="Klientnyckel för mTLS (alt. sätt via MQTT_TLS_KEYFILE)")
    args = parser.parse_args()

    # Fall tillbaka på miljövariabler om flagga inte gavs
    if args.username is None:
        args.username = os.getenv("MQTT_USERNAME") or None
    if args.password is None:
        args.password = os.getenv("MQTT_PASSWORD") or None
    if args.tls_cafile is None:
        args.tls_cafile = os.getenv("MQTT_TLS_CAFILE") or None
    if args.tls_certfile is None:
        args.tls_certfile = os.getenv("MQTT_TLS_CERTFILE") or None
    if args.tls_keyfile is None:
        args.tls_keyfile = os.getenv("MQTT_TLS_KEYFILE") or None
    return args


def main() -> int:
    args = parse_args()
    configure_logging(args.verbose)
    logger = logging.getLogger("main")

    logger.info("=" * 60)
    logger.info("EDGE-SIMULATOR startar | mode=%s | device=%s", args.mode, args.device_id)
    logger.info("MQTT: %s:%s topic=%s", args.host, args.port, args.topic)
    logger.info("=" * 60)

    sim = AccelerometerSimulator()
    detector = FallDetector(logging.getLogger("FallDetector"))
    publisher = AlarmPublisher(
        args.host, args.port, args.device_id, args.topic,
        username=args.username, password=args.password,
        tls_cafile=args.tls_cafile,
        tls_certfile=args.tls_certfile,
        tls_keyfile=args.tls_keyfile,
    )

    try:
        publisher.connect()
    except Exception as exc:
        logger.exception("Kunde inte ansluta till MQTT: %s", exc)
        return 1

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    # Starta trigger-trådar enligt valt läge
    threads: list[threading.Thread] = []
    if args.mode in ("manual", "both"):
        t = threading.Thread(
            target=manual_trigger_thread, args=(sim, logging.getLogger("ManualTrigger")), daemon=True
        )
        t.start()
        threads.append(t)
    if args.mode in ("auto", "both"):
        t = threading.Thread(
            target=auto_trigger_thread,
            args=(sim, args.auto_min, args.auto_max, logging.getLogger("AutoTrigger")),
            daemon=True,
        )
        t.start()
        threads.append(t)

    accel_logger = logging.getLogger("Accelerometer")

    try:
        while not stop_event.is_set():
            data = sim.read()
            if args.verbose:
                accel_logger.debug("X:%.2f Y:%.2f Z:%.2f Total:%.2fg",
                                   data.x, data.y, data.z, data.total)

            if detector.feed(data):
                try:
                    publisher.publish_fall()
                except Exception:
                    logger.exception("Publicering av larm misslyckades")
                # Simulera knapptryck-återställning efter 3 sek (som button.c)
                sim.begin_reset()
                if stop_event.wait(3):
                    break
                detector.reset()
                sim.end_reset()
                logger.info("System återställt - redo för nästa fall")

            time.sleep(SAMPLE_INTERVAL_MS / 1000)
    finally:
        publisher.disconnect()
        logger.info("Simulator stoppad")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
