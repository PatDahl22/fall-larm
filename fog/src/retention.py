"""
retention.py  —  Fas B-3: GDPR art. 9 data-retention för Fall-Larm

Kör en bakgrundstråd som en gång per timme raderar larm äldre än
``retention_days`` dagar.  Standard är 90 dagar, konfigurerbart via
miljövariabeln RETENTION_DAYS.

GDPR-motivering
───────────────
Fall-Larm lagrar hälsorelaterade uppgifter (fall-events, puls, SpO₂,
temperatur) som klassificeras som "känsliga personuppgifter" enligt
GDPR artikel 9.  Sådana uppgifter kräver:
  • Lagringsbegränsning (art. 5.1 e): raderas när ändamålet är uppfyllt.
  • Minsta möjliga lagringstid: 90 dagar ger tid för utredning/uppföljning
    men håller exponeringsytan liten.
"""

import logging
import threading
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.database import AlarmDatabase

logger = logging.getLogger(__name__)

# Hur ofta retention-tråden vaknar och kontrollerar (sekunder).
# 3 600 s = 1 timme i produktion; kan överskridas via unit-test.
_DEFAULT_CHECK_INTERVAL = 3_600


class RetentionManager:
    """
    Hanterar automatisk radering av gamla larm i bakgrunden.

    Livscykel::

        mgr = RetentionManager(db, retention_days=90)
        mgr.start()          # startar daemon-tråd
        ...
        mgr.stop()           # signalerar stopp och väntar på tråden
        mgr.run_once()       # kör en omedelbar städning (t.ex. vid test)
    """

    def __init__(
        self,
        db: "AlarmDatabase",
        retention_days: int = 90,
        check_interval: int = _DEFAULT_CHECK_INTERVAL,
    ) -> None:
        self._db = db
        self._retention_days = retention_days
        self._check_interval = check_interval
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    # ── Publik API ────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Startar bakgrundstråden.  Anropas en gång från main()."""
        if self._thread and self._thread.is_alive():
            logger.warning("[B-3] RetentionManager redan igång — hoppar över start")
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name="retention-worker",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "[B-3] RetentionManager startad — raderar larm > %d dagar var %d:e sekund",
            self._retention_days,
            self._check_interval,
        )

    def stop(self, timeout: float = 5.0) -> None:
        """Signalerar stopp och väntar på att tråden avslutas."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=timeout)
        logger.info("[B-3] RetentionManager stoppad")

    def run_once(self) -> int:
        """
        Kör en omedelbar retention-rensning och returnerar antal raderade rader.
        Används av testskript och vid manuell körning.
        """
        logger.info(
            "[B-3] Kör retention-städning (larm äldre än %d dagar)...",
            self._retention_days,
        )
        deleted = self._db.delete_old_alarms(self._retention_days)
        remaining = self._db.row_count()
        logger.info(
            "[B-3] Retention klar — raderade: %d, kvar i DB: %d",
            deleted,
            remaining,
        )
        return deleted

    # ── Intern loop ───────────────────────────────────────────────────────────

    def _loop(self) -> None:
        """Tråd-loop: väntar på intervallet, kör sedan städning."""
        logger.info("[B-3] Retention-tråd igång (intervall %ds)", self._check_interval)
        # Kör en gång direkt vid start för att fånga upp gamla data.
        try:
            self.run_once()
        except Exception:
            logger.exception("[B-3] Fel vid initial retention-körning")

        while not self._stop_event.wait(timeout=self._check_interval):
            try:
                self.run_once()
            except Exception:
                logger.exception("[B-3] Fel vid retention-städning")

        logger.info("[B-3] Retention-tråd avslutas")
