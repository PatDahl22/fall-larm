import logging
import os
import signal
import sys
import time
from threading import Event

from src.alarm_service import AlarmService
from src.backup import BackupManager
from src.config import get_settings, load_dotenv
from src.database import AlarmDatabase
from src.mqtt_client import MqttAlarmClient
from src.retention import RetentionManager


stop_event = Event()


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
    )


def handle_shutdown(signum, frame) -> None:
    logging.getLogger("main").info("Signal mottagen: %s. Startar clean shutdown...", signum)
    stop_event.set()


def main() -> int:
    configure_logging()
    logger = logging.getLogger("main")

    # Läs .env-filen för MQTT-credentials och andra inställningar
    dotenv_path = os.getenv("FALLARM_ENV_FILE", "config/.env")
    load_dotenv(dotenv_path)
    logger.info("Försökte läsa .env från '%s'", dotenv_path)

    settings = get_settings()

    logger.info("Startar %s", settings.app_name)
    logger.info("PID: %s", os.getpid())

    # ── Fas B-3: Krypterad databas ───────────────────────────────────────────
    db = AlarmDatabase(settings.db_path, cipher_key=settings.db_cipher_key)
    alarm_service = AlarmService(db, allowed_device_ids=settings.allowed_device_ids)

    # ── Fas B-3: Retention + Backup-managers ─────────────────────────────────
    retention_mgr = RetentionManager(db, retention_days=settings.retention_days)
    backup_mgr = BackupManager(
        db_path=settings.db_path,
        backup_dir=settings.backup_dir,
    )

    client = MqttAlarmClient(
        host=settings.mqtt_host,
        port=settings.mqtt_port,
        topic=settings.mqtt_topic,
        on_payload=alarm_service.handle_payload,
        username=settings.mqtt_username,
        password=settings.mqtt_password,
        crypto_key_hex=settings.crypto_key_hex,
        # Fas C-1/C-3: TLS / mTLS
        tls_cafile=settings.mqtt_tls_cafile,
        tls_certfile=settings.mqtt_tls_certfile,
        tls_keyfile=settings.mqtt_tls_keyfile,
    )

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    try:
        client.start()
        retention_mgr.start()
        backup_mgr.start()
        logger.info("Hubben kör. Väntar på MQTT-larm...")
        while not stop_event.is_set():
            time.sleep(1)
    except Exception as exc:
        logger.exception("Kritiskt fel i hubben: %s", exc)
        return 1
    finally:
        try:
            client.stop()
        except Exception:
            logger.exception("Kunde inte stoppa MQTT-klienten korrekt")
        retention_mgr.stop()
        backup_mgr.stop()
        db.close()
        logger.info("Hubben är stoppad")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
