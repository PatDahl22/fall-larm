import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class Settings:
    app_name: str
    mqtt_host: str
    mqtt_port: int
    mqtt_topic: str
    mqtt_username: Optional[str]
    mqtt_password: Optional[str]
    db_path: str
    # Fas B-1: Libsodium secretbox-nyckel (32 bytes som hex-sträng = 64 tecken).
    # När satt, dekrypteras MQTT-payloads innan JSON-parsing. Ej satt = klartext-läge
    # (för felsökning eller bakåtkompatibilitet med icke-krypterade publishers).
    crypto_key_hex: Optional[str]
    # Fas B-3: SQLCipher-nyckel (32 bytes = 64 hex-tecken).
    # Kräver: sudo apt install libsqlcipher-dev && pip install sqlcipher3.
    # Generera med: python -c "import secrets; print(secrets.token_hex(32))"
    db_cipher_key: Optional[str]
    # Fas B-3: Mapp för dagliga DB-säkerhetskopior.
    backup_dir: str
    # Fas B-3: Antal dagar larm bevaras (GDPR art. 9 — standard 90 dagar).
    retention_days: int
    # Fas C-1: TLS — sökväg till CA-certifikat för att verifiera broker-certifikatet.
    # Sätt MQTT_TLS_CAFILE till fog/config/certs/ca.crt (eller absolut sökväg).
    # Lämnas None → TLS inaktiverat (klartext port 1883, bakåtkompatibelt).
    mqtt_tls_cafile: Optional[str]
    # Fas C-3: mTLS — klientcertifikat och nyckel för fog-hubben.
    # Båda måste sättas för att mTLS ska aktiveras.
    mqtt_tls_certfile: Optional[str]
    mqtt_tls_keyfile: Optional[str]


def load_dotenv(path: str) -> None:
    """Läser in en enkel KEY=VALUE-fil som miljövariabler (utan extern dependency)."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def get_settings() -> Settings:
    username = os.getenv("MQTT_USERNAME") or None
    password = os.getenv("MQTT_PASSWORD") or None
    crypto_key_hex = os.getenv("FALLARM_CRYPTO_KEY") or None
    db_cipher_key = os.getenv("FALLARM_DB_KEY") or None
    mqtt_tls_cafile = os.getenv("MQTT_TLS_CAFILE") or None
    mqtt_tls_certfile = os.getenv("MQTT_TLS_CERTFILE") or None
    mqtt_tls_keyfile = os.getenv("MQTT_TLS_KEYFILE") or None
    return Settings(
        app_name=os.getenv("APP_NAME", "fallarm-fog-hub"),
        mqtt_host=os.getenv("MQTT_HOST", "127.0.0.1"),
        mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
        mqtt_topic=os.getenv("MQTT_TOPIC", "fallarm/events"),
        mqtt_username=username,
        mqtt_password=password,
        db_path=os.getenv("DB_PATH", "database/fall_larm_demo.db"),
        crypto_key_hex=crypto_key_hex,
        db_cipher_key=db_cipher_key,
        backup_dir=os.getenv("BACKUP_DIR", "database/backups"),
        retention_days=int(os.getenv("RETENTION_DAYS", "90")),
        mqtt_tls_cafile=mqtt_tls_cafile,
        mqtt_tls_certfile=mqtt_tls_certfile,
        mqtt_tls_keyfile=mqtt_tls_keyfile,
    )
