"""
Affärslogik för Fall-Larm fog-hub.

Ansvarar för:
  - Device ID-validering mot whitelist
  - Fältvalidering (required fields)
  - Rätt loggnivå per händelsetyp (fall_detected/heartbeat/reset)
  - Lagring i databasen
"""

import json
import logging
from typing import Any, Dict, Optional, Set


class AlarmService:
    REQUIRED_FIELDS = {"device_id", "event", "severity", "ts"}
    KNOWN_EVENTS = {"fall_detected", "heartbeat", "reset"}

    def __init__(
        self,
        db,
        allowed_device_ids: Optional[Set[str]] = None,
    ) -> None:
        """
        allowed_device_ids: mängd av godkända device-ID:n.
        Tom mängd eller None = tillåt alla (demo-läge).
        """
        self.db = db
        self.allowed_device_ids = allowed_device_ids or set()
        self.logger = logging.getLogger(self.__class__.__name__)

        if self.allowed_device_ids:
            self.logger.info(
                "Device ID-whitelist aktiv: %s",
                ", ".join(sorted(self.allowed_device_ids)),
            )
        else:
            self.logger.warning(
                "ALLOWED_DEVICE_IDS är inte satt — alla device-ID:n accepteras. "
                "Sätt variabeln i .env för produktion."
            )

    def handle_payload(self, payload: Dict[str, Any]) -> None:
        # 1. Kontrollera obligatoriska fält
        missing = self.REQUIRED_FIELDS - payload.keys()
        if missing:
            raise ValueError(f"Payload saknar fält: {sorted(missing)}")

        device_id = payload["device_id"]
        event = payload["event"]

        # 2. Device ID-whitelist (om konfigurerad)
        if self.allowed_device_ids and device_id not in self.allowed_device_ids:
            self.logger.warning(
                "Ignorerar meddelande — okänt device_id '%s'. "
                "Lägg till i ALLOWED_DEVICE_IDS om det är en ny enhet.",
                device_id,
            )
            return

        # 3. Okänd händelsetyp — logga men spara ändå för spårbarhet
        if event not in self.KNOWN_EVENTS:
            self.logger.warning(
                "Okänd händelsetyp '%s' från %s — sparas men bör undersökas.",
                event,
                device_id,
            )

        # 4. Spara i databas
        self.db.insert_alarm(payload)

        # 5. Logga med rätt nivå per händelsetyp
        if event == "fall_detected":
            self.logger.warning(
                "FALL-LARM från %s | severity=%s | pulse=%s | spo2=%s | temp=%s",
                device_id,
                payload.get("severity"),
                payload.get("pulse"),
                payload.get("spo2"),
                payload.get("temperature"),
            )

        elif event == "heartbeat":
            self.logger.info(
                "Heartbeat från %s | pulse=%s | spo2=%s | temp=%s",
                device_id,
                payload.get("pulse"),
                payload.get("spo2"),
                payload.get("temperature"),
            )

        elif event == "reset":
            self.logger.info(
                "Enhet återställd: %s | severity=%s",
                device_id,
                payload.get("severity"),
            )

        else:
            pretty = json.dumps(payload, ensure_ascii=False)
            self.logger.info("Händelse sparad: %s", pretty)
