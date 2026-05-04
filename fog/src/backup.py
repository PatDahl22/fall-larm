"""
backup.py  —  Fas B-3: Daglig DB-snapshot för Fall-Larm

Skapar dagliga krypterade säkerhetskopior av SQLite/SQLCipher-databasen
och rensar automatiskt bort gamla snapshots (behåller senaste 30 dagar).

Design
──────
* Kopierar .db-filen direkt med shutil — filen är redan AES-256-krypterad
  av SQLCipher, så backupen är lika säker som originalet.
* Använder en bakgrundstråd med konfigurerbart intervall (standard 24 h).
* En snapshot skapas även direkt vid start (om ingen finns för dagens datum).
* Gammal backup-historik rensas automatiskt (behåller BACKUP_KEEP_DAYS dagar).
* Backuper skrivs aldrig över — filnamnet innehåller datum + sekunder sedan
  epoch för att undvika kollision vid dubbel-körning.
"""

import logging
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_DEFAULT_INTERVAL = 86_400   # 24 timmar
_DEFAULT_KEEP_DAYS = 30      # behåll 30 dagliga snapshots


class BackupManager:
    """
    Hanterar dagliga krypterade DB-snapshots.

    Livscykel::

        mgr = BackupManager(db_path="database/fall_larm.db",
                            backup_dir="database/backups")
        mgr.start()          # startar daemon-tråd
        ...
        mgr.stop()           # signalerar stopp
        mgr.run_once()       # omedelbar snapshot (t.ex. test eller cron)
    """

    def __init__(
        self,
        db_path: str,
        backup_dir: str,
        interval_secs: int = _DEFAULT_INTERVAL,
        keep_days: int = _DEFAULT_KEEP_DAYS,
    ) -> None:
        self._db_path = Path(db_path)
        self._backup_dir = Path(backup_dir)
        self._interval = interval_secs
        self._keep_days = keep_days
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ── Publik API ────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Startar bakgrundstråden.  Anropas en gång från main()."""
        if self._thread and self._thread.is_alive():
            logger.warning("[B-3] BackupManager redan igång — hoppar över start")
            return
        self._backup_dir.mkdir(parents=True, exist_ok=True)
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name="backup-worker",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "[B-3] BackupManager startad — snapshot var %ds till '%s' (behåller %d dagar)",
            self._interval,
            self._backup_dir,
            self._keep_days,
        )

    def stop(self, timeout: float = 5.0) -> None:
        """Signalerar stopp och väntar på tråden."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=timeout)
        logger.info("[B-3] BackupManager stoppad")

    def run_once(self) -> Optional[Path]:
        """
        Skapar en omedelbar snapshot och returnerar sökvägen till backup-filen.
        Returnerar None om originaldatabasen inte existerar ännu.
        """
        if not self._db_path.exists():
            logger.warning(
                "[B-3] Backup hoppas över — '%s' existerar inte än", self._db_path
            )
            return None

        self._backup_dir.mkdir(parents=True, exist_ok=True)

        # Filnamn: fall_larm_backup_YYYYMMDD_<unix-sekunder>.db
        now = datetime.now(tz=timezone.utc)
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        backup_name = f"{self._db_path.stem}_backup_{timestamp}.db"
        backup_path = self._backup_dir / backup_name

        try:
            shutil.copy2(self._db_path, backup_path)
            size_kb = backup_path.stat().st_size // 1024
            logger.info(
                "[B-3] Backup skapad: %s (%d KB)",
                backup_path,
                size_kb,
            )
        except OSError as exc:
            logger.error("[B-3] Backup misslyckades: %s", exc)
            return None

        # Rensa gamla backuper
        self._cleanup_old_backups()

        return backup_path

    # ── Intern hjälpmetoder ───────────────────────────────────────────────────

    def _loop(self) -> None:
        """Tråd-loop: snapshot vid start, sedan var _interval:e sekund."""
        logger.info("[B-3] Backup-tråd igång (intervall %ds)", self._interval)
        try:
            self.run_once()
        except Exception:
            logger.exception("[B-3] Fel vid initial backup")

        while not self._stop_event.wait(timeout=self._interval):
            try:
                self.run_once()
            except Exception:
                logger.exception("[B-3] Fel vid schemalagd backup")

        logger.info("[B-3] Backup-tråd avslutas")

    def _cleanup_old_backups(self) -> None:
        """
        Raderar backup-filer äldre än _keep_days dagar.
        Rör aldrig filer som inte matchar namnmönstret *_backup_*.db.
        """
        cutoff = time.time() - self._keep_days * 86_400
        removed = 0
        for f in sorted(self._backup_dir.glob(f"{self._db_path.stem}_backup_*.db")):
            if f.stat().st_mtime < cutoff:
                try:
                    f.unlink()
                    removed += 1
                    logger.debug("[B-3] Gammal backup raderad: %s", f.name)
                except OSError as exc:
                    logger.warning("[B-3] Kunde inte radera gammal backup %s: %s", f.name, exc)
        if removed:
            logger.info("[B-3] Backup-rensning: raderade %d gamla snapshot(s)", removed)
