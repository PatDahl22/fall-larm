import logging
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── SQLCipher-import (valfri dependency) ─────────────────────────────────────
# Kräver: sudo apt install libsqlcipher-dev && pip install sqlcipher3
# Om biblioteket saknas faller vi tillbaka till okrypterat sqlite3 men
# loggar en tydlig varning så att operatören vet att data-i-vila INTE är
# skyddad.
try:
    import sqlcipher3 as _sqlite_mod  # type: ignore[import]

    _CIPHER_AVAILABLE = True
except ImportError:
    import sqlite3 as _sqlite_mod  # type: ignore[no-redef,import]

    _CIPHER_AVAILABLE = False


class AlarmDatabase:
    """
    SQLite/SQLCipher-wrapper för Fall-Larm larmdatabas.

    Fas B-3: Om ``cipher_key`` är satt (64 hex-tecken = 32 raw bytes) och
    ``sqlcipher3``-biblioteket finns installerat, öppnas databasen krypterad
    med AES-256-CBC (SQLCipher 4).  Annars används vanlig sqlite3 och en
    varning loggas.
    """

    def __init__(self, db_path: str, cipher_key: Optional[str] = None) -> None:
        self.db_path = db_path
        self._cipher_key = cipher_key
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = _sqlite_mod.connect(db_path, check_same_thread=False)
        self.lock = threading.Lock()

        # ── Aktivera kryptering ──────────────────────────────────────────────
        if cipher_key:
            if _CIPHER_AVAILABLE:
                # RAW hex-nyckel (undviker PBKDF2-iteration) – PRAGMA key måste
                # sättas innan alla andra operationer på anslutningen.
                self.conn.execute(f"PRAGMA key=\"x'{cipher_key}'\"")
                # Verifiera att nyckeln är korrekt – sqlite_master är alltid
                # tillgänglig; kastar DatabaseError om fel nyckel.
                self.conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
                logger.info(
                    "[B-3] SQLCipher aktiverat — databasen är krypterad (AES-256-CBC)"
                )
            else:
                logger.warning(
                    "[B-3] DB_CIPHER_KEY är satt men sqlcipher3 saknas! "
                    "Installera: sudo apt install libsqlcipher-dev && pip install sqlcipher3. "
                    "Databasen körs OKRYPTERAD tills biblioteket är installerat."
                )
        else:
            logger.warning(
                "[B-3] DB_CIPHER_KEY är INTE satt — databasen lagras i klartext. "
                "Sätt FALLARM_DB_KEY i config/.env för kryptering."
            )

        self._create_tables()

    def _create_tables(self) -> None:
        with self.lock:
            cursor = self.conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS alarms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    event TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    pulse REAL,
                    spo2 REAL,
                    temperature REAL,
                    ts TEXT NOT NULL,
                    received_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            self.conn.commit()

    def insert_alarm(self, payload: Dict[str, Any]) -> None:
        with self.lock:
            cursor = self.conn.cursor()
            cursor.execute(
                """
                INSERT INTO alarms (
                    device_id, event, severity, pulse, spo2, temperature, ts
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.get("device_id"),
                    payload.get("event"),
                    payload.get("severity"),
                    payload.get("pulse"),
                    payload.get("spo2"),
                    payload.get("temperature"),
                    payload.get("ts"),
                ),
            )
            self.conn.commit()

    def get_latest(self, limit: int = 10) -> List[Tuple[Any, ...]]:
        with self.lock:
            cursor = self.conn.cursor()
            cursor.execute(
                """
                SELECT id, device_id, event, severity, pulse, spo2, temperature, ts, received_at
                FROM alarms
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            return cursor.fetchall()

    # ── Fas B-3: Retention policy ────────────────────────────────────────────

    def delete_old_alarms(self, retention_days: int = 90) -> int:
        """
        Tar bort larm äldre än ``retention_days`` dagar.

        Returnerar antal raderade rader.
        GDPR art. 9: hälsorelaterade uppgifter (fall, puls, SpO₂) får inte
        lagras längre än nödvändigt.
        """
        with self.lock:
            cursor = self.conn.cursor()
            cursor.execute(
                """
                DELETE FROM alarms
                WHERE received_at < datetime('now', ? || ' days')
                """,
                (f"-{retention_days}",),
            )
            self.conn.commit()
            deleted = cursor.rowcount
        if deleted > 0:
            logger.info(
                "[B-3] Retention: raderade %d larm äldre än %d dagar (GDPR art. 9)",
                deleted,
                retention_days,
            )
        return deleted

    def row_count(self) -> int:
        """Returnerar totalt antal rader i alarms-tabellen."""
        with self.lock:
            cursor = self.conn.cursor()
            cursor.execute("SELECT count(*) FROM alarms")
            return cursor.fetchone()[0]

    def close(self) -> None:
        with self.lock:
            self.conn.close()
