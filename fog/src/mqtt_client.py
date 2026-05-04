"""
MQTT-klient för Fall-Larm fog-hub.

Stöder tre konfigurationslägen:
  1. Lokal demo    — port 1883, ingen auth, ingen kryptering
  2. Auth          — port 1883, username/password, ingen TLS
  3. Produktion    — port 8883, TLS (CA-cert), username/password, krypterade payloads

Krypteringsläge:
  När crypto=FallarmCrypto-instans skickas in tolkas MQTT-payloaden som
  binär secretbox-data. Annars tolkas den som ren JSON-text (demo-läge).
"""

import json
import logging
from typing import Callable, Optional

import paho.mqtt.client as mqtt

from src.crypto import FallarmCrypto
import nacl.exceptions


class MqttAlarmClient:
    def __init__(
        self,
        host: str,
        port: int,
        topic: str,
        on_payload: Callable[[dict], None],
        username: Optional[str] = None,
        password: Optional[str] = None,
        tls_ca_path: Optional[str] = None,
        crypto: Optional[FallarmCrypto] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.topic = topic
        self.on_payload = on_payload
        self.crypto = crypto
        self.logger = logging.getLogger(self.__class__.__name__)

        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect

        # Autentisering
        if username and password:
            self.client.username_pw_set(username, password)
            self.logger.info("MQTT-auth konfigurerad för användare '%s'", username)

        # TLS — aktiveras om CA-certifikat-sökväg är angiven
        if tls_ca_path:
            self.client.tls_set(ca_certs=tls_ca_path)
            self.logger.info("MQTT TLS aktiverat med CA: %s", tls_ca_path)

        if crypto:
            self.logger.info("Payload-dekryptering aktiverad (Libsodium secretbox)")

    def start(self) -> None:
        self.logger.info(
            "Ansluter till MQTT-broker %s:%s, topic '%s'",
            self.host,
            self.port,
            self.topic,
        )
        self.client.connect(self.host, self.port, keepalive=60)
        self.client.loop_start()

    def stop(self) -> None:
        self.logger.info("Stoppar MQTT-klient")
        self.client.loop_stop()
        self.client.disconnect()

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        self.logger.info("MQTT ansluten, reason_code=%s", reason_code)
        client.subscribe(self.topic)
        self.logger.info("Prenumererar på topic '%s'", self.topic)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties) -> None:
        self.logger.info("MQTT frånkopplad, reason_code=%s", reason_code)

    def _on_message(self, client, userdata, msg) -> None:
        raw = msg.payload

        # Steg 1: Dekryptera om kryptering är aktiverad
        if self.crypto:
            try:
                json_str = self.crypto.decrypt(raw)
            except (ValueError, nacl.exceptions.CryptoError) as exc:
                self.logger.warning(
                    "Ignorerar meddelande från %s — dekryptering misslyckades: %s",
                    msg.topic,
                    exc,
                )
                return
        else:
            # Demo-läge: payload är ren JSON-text
            try:
                json_str = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                self.logger.warning(
                    "Ignorerar meddelande — payload är inte giltig UTF-8 "
                    "(kryptering aktiverad på edge men inte i fog?): %s", exc
                )
                return

        self.logger.info("Meddelande mottaget på %s: %s", msg.topic, json_str)

        # Steg 2: Parsa JSON
        try:
            payload = json.loads(json_str)
        except json.JSONDecodeError as exc:
            self.logger.warning("Ignorerar meddelande — ogiltig JSON: %s", exc)
            return

        # Steg 3: Skicka vidare till alarm_service
        try:
            self.on_payload(payload)
        except ValueError as exc:
            self.logger.warning("Ignorerar meddelande — validering misslyckades: %s", exc)
