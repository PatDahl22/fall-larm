import json
import logging
from typing import Callable, Optional

import paho.mqtt.client as mqtt

# Fas B-1: Libsodium-dekryptering. pynacl är Pythons binding mot libsodium.
# Importeras lazy så att fog-servicen kan starta även om paketet saknas
# (med en tydlig logg, så vi inte tappar bakåtkompatibilitet med icke-
# krypterade publishers under övergångsperiod).
try:
    from nacl.secret import SecretBox # type: ignore
    from nacl.exceptions import CryptoError # type: ignore
    _NACL_AVAILABLE = True
except ImportError:
    _NACL_AVAILABLE = False


class MqttAlarmClient:
    def __init__(
        self,
        host: str,
        port: int,
        topic: str,
        on_payload: Callable[[dict], None],
        username: Optional[str] = None,
        password: Optional[str] = None,
        crypto_key_hex: Optional[str] = None,
        # Fas C-1: TLS — sökväg till CA-certifikat.
        # Lämnas None → TLS inaktiverat (klartext, bakåtkompatibelt).
        tls_cafile: Optional[str] = None,
        # Fas C-3: mTLS — klientcertifikat och nyckel.
        # Båda måste sättas för att mTLS ska aktiveras.
        tls_certfile: Optional[str] = None,
        tls_keyfile: Optional[str] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.topic = topic
        self.on_payload = on_payload
        self.username = username
        self.logger = logging.getLogger(self.__class__.__name__)

        # Fas B-1: sätt upp dekryptering om en nyckel finns konfigurerad.
        # Wire-format från edge: [24-byte nonce][ciphertext + 16-byte MAC].
        # SecretBox.decrypt(payload) extraherar nonce själv från första 24 bytes.
        self._secret_box: Optional[SecretBox] = None
        if crypto_key_hex:
            if not _NACL_AVAILABLE:
                self.logger.error(
                    "FALLARM_CRYPTO_KEY satt men pynacl saknas — installera "
                    "med: pip install pynacl"
                )
            else:
                try:
                    key = bytes.fromhex(crypto_key_hex)
                except ValueError:
                    self.logger.error(
                        "FALLARM_CRYPTO_KEY är inte giltig hex — "
                        "kryptering inaktiverad"
                    )
                    key = None
                if key is not None:
                    if len(key) != SecretBox.KEY_SIZE:
                        self.logger.error(
                            "FALLARM_CRYPTO_KEY har fel längd: %d bytes "
                            "(förväntat %d)", len(key), SecretBox.KEY_SIZE
                        )
                    else:
                        self._secret_box = SecretBox(key)
                        self.logger.info(
                            "Libsodium-dekryptering aktiverad (nyckellängd %d bytes)",
                            len(key),
                        )
        else:
            self.logger.warning(
                "FALLARM_CRYPTO_KEY ej satt — accepterar OKRYPTERAD payload "
                "(OK för felsökning, ej för produktion)"
            )

        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2) # type: ignore
        if username:
            self.client.username_pw_set(username, password)
            self.logger.info("MQTT-klient konfigurerad med användare '%s'", username)
        else:
            self.logger.warning(
                "MQTT-klient körs ANONYMT - sätt MQTT_USERNAME/MQTT_PASSWORD för auth"
            )

        # Fas C-1: TLS — aktiveras om cafile är satt.
        # Fas C-3: mTLS — aktiveras om certfile+keyfile också är satta.
        if tls_cafile:
            import ssl as _ssl
            self.client.tls_set(
                ca_certs=tls_cafile,
                certfile=tls_certfile,   # None → server-TLS utan klientcert
                keyfile=tls_keyfile,     # None → server-TLS utan klientcert
                tls_version=_ssl.PROTOCOL_TLS_CLIENT,
            )
            if tls_certfile and tls_keyfile:
                self.logger.info(
                    "mTLS aktiverad (CA=%s, cert=%s)", tls_cafile, tls_certfile
                )
            else:
                self.logger.info("TLS aktiverad (CA=%s, enbart server-verifiering)", tls_cafile)
        else:
            self.logger.warning(
                "MQTT_TLS_CAFILE ej satt — ansluter OKRYPTERAT på port %d "
                "(OK för felsökning, ej för produktion)",
                port,
            )

        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect

    def start(self) -> None:
        self.logger.info(
            "Ansluter till MQTT-broker %s:%s och topic '%s'",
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

    def _decrypt_payload(self, raw: bytes) -> Optional[bytes]:
        """
        Försöker dekryptera. Returnerar plaintext-bytes eller None vid fel.

        Strategi:
        - Om SecretBox är konfigurerad: kräv lyckad dekryptering. Misslyckas
          (fel nyckel, manipulerad payload, gammalt klartext-meddelande) →
          logga + släng. Det är säkrare än att tyst falla tillbaka till
          klartext, för att förhindra "downgrade attacks".
        - Om SecretBox INTE är konfigurerad: returnera raw oförändrat (för
          felsökning eller bakåtkompatibilitet under utveckling).
        """
        if self._secret_box is None:
            return raw

        try:
            return self._secret_box.decrypt(raw)
        except CryptoError as exc:
            self.logger.error(
                "Dekryptering misslyckades (%s). "
                "Möjliga orsaker: fel nyckel, manipulerad payload, "
                "eller okrypterad publisher. Släpper meddelandet.",
                exc,
            )
            return None

    def _on_message(self, client, userdata, msg) -> None:
        plaintext = self._decrypt_payload(msg.payload)
        if plaintext is None:
            return

        try:
            text = plaintext.decode("utf-8")
        except UnicodeDecodeError:
            self.logger.error(
                "Payload är inte giltig UTF-8 efter dekryptering — släpper"
            )
            return

        self.logger.info("Meddelande mottaget på %s: %s", msg.topic, text)

        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            self.logger.error("JSON-parsning failade: %s — släpper", exc)
            return

        self.on_payload(payload)
