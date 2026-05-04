"""
Libsodium secretbox-dekryptering för Fall-Larm fog-hub.

Edge-enheten (ESP32-C6) krypterar varje MQTT-payload med
XChaCha20-Poly1305 via Libsodium crypto_secretbox_easy.

Wireformat på krypterad payload:
    [ 24 bytes nonce ][ N bytes ciphertext + 16 bytes MAC ]

Total overhead per meddelande: 40 bytes.
Dekrypterat resultat: UTF-8 JSON-sträng (alarm_schema.json).
"""

import logging
from nacl.secret import SecretBox
import nacl.exceptions

NONCE_LEN = 24
MAC_LEN = 16
MIN_MSG_LEN = NONCE_LEN + MAC_LEN + 1


class FallarmCrypto:
    """Dekrypterar secretbox-meddelanden från edge med delad symmetrisk nyckel."""

    def __init__(self, key_hex: str) -> None:
        """
        Initierar med en 32-byte nyckel i hex-format (64 tecken).
        Samma nyckel som CRYPTO_KEY_HEX i edge/src/crypto_config.h.
        """
        key_bytes = bytes.fromhex(key_hex)
        if len(key_bytes) != SecretBox.KEY_SIZE:
            raise ValueError(
                f"Nyckeln måste vara {SecretBox.KEY_SIZE} bytes "
                f"({SecretBox.KEY_SIZE * 2} hex-tecken), fick {len(key_bytes)}"
            )
        self._box = SecretBox(key_bytes)
        self._logger = logging.getLogger(self.__class__.__name__)

    def decrypt(self, data: bytes) -> str:
        """
        Dekrypterar en krypterad payload och returnerar JSON-strängen.

        Kastar ValueError om data är för kort.
        Kastar nacl.exceptions.CryptoError om MAC-verifieringen misslyckas
        (manipulerat eller replay-försök).
        """
        if len(data) < MIN_MSG_LEN:
            raise ValueError(
                f"Payload för kort för att vara giltig secretbox: "
                f"{len(data)} bytes (minimum {MIN_MSG_LEN})"
            )

        nonce = data[:NONCE_LEN]
        mac_and_cipher = data[NONCE_LEN:]

        try:
            plaintext = self._box.decrypt(mac_and_cipher, nonce)
        except nacl.exceptions.CryptoError as exc:
            self._logger.warning(
                "Dekryptering misslyckades — manipulerat meddelande eller fel nyckel: %s", exc
            )
            raise

        self._logger.debug("Dekryptering OK — %d bytes → %d bytes", len(data), len(plaintext))
        return plaintext.decode("utf-8")
