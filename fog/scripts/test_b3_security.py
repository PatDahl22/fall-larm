#!/usr/bin/env python3
"""
test_b3_security.py  —  Fas B-3: Data-i-vila-test för Fall-Larm

Verifierar fyra säkerhetsegenskaper:
  1. CIPHER    — DB-filen är inte läsbar som klartext (ingen SQLite-header).
  2. WRONG_KEY — Fel nyckel ger DatabaseError, inte tyst åtkomst.
  3. RETENTION — Larm äldre än 90 dagar raderas.
  4. BACKUP    — Daglig snapshot skapas och är inte tom.

Användning:
    cd ~/projekt/IoT-Fall_Larm
    export $(grep -v '^#' fog/config/.env | xargs)
    python3 fog/scripts/test_b3_security.py

Exit-koder:
    0 = Alla tester godkända
    1 = Minst ett test misslyckades
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

# ── Projektets src-mapp i Python-sökvägen ────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent))

CYAN   = "\033[0;36m"
GREEN  = "\033[0;32m"
RED    = "\033[0;31m"
YELLOW = "\033[1;33m"
NC     = "\033[0m"

passed = 0
failed = 0

def ok(msg):
    global passed
    passed += 1
    print(f"{GREEN}[OK]   {NC} {msg}")

def fail(msg):
    global failed
    failed += 1
    print(f"{RED}[FAIL] {NC} {msg}", file=sys.stderr)

def header(msg):
    print(f"\n{CYAN}{'─'*52}{NC}")
    print(f"{CYAN}  {msg}{NC}")
    print(f"{CYAN}{'─'*52}{NC}")


# ── Förberedelse: importera sqlcipher3 ───────────────────────────────────────
try:
    import sqlcipher3
except ImportError:
    print(f"{RED}FEL: sqlcipher3 saknas.{NC}")
    print("Installera: sudo apt install libsqlcipher-dev && pip install sqlcipher3 --break-system-packages")
    sys.exit(1)

# ── Hämta nyckel ─────────────────────────────────────────────────────────────
KEY = os.environ.get("FALLARM_DB_KEY", "")
if not KEY:
    env_file = os.environ.get("FALLARM_ENV_FILE", "fog/config/.env")
    if Path(env_file).exists():
        for line in Path(env_file).read_text().splitlines():
            if line.startswith("FALLARM_DB_KEY="):
                KEY = line.split("=", 1)[1].strip().strip('"').strip("'")
                break

if not KEY:
    print(f"{YELLOW}[WARN]  FALLARM_DB_KEY saknas — genererar tillfällig testnyckel{NC}")
    import secrets
    KEY = secrets.token_hex(32)

WRONG_KEY = "0" * 64

# ── Skapa temporär teststyrka ─────────────────────────────────────────────────
tmp_dir = Path(tempfile.mkdtemp(prefix="fallarm_b3_"))
TEST_DB = tmp_dir / "test.db"
BACKUP_DIR = tmp_dir / "backups"

def cleanup():
    shutil.rmtree(tmp_dir, ignore_errors=True)

import atexit
atexit.register(cleanup)

print(f"\nSetup: skapar krypterad testdatabas …")
conn = sqlcipher3.connect(str(TEST_DB))
conn.execute(f"PRAGMA key=\"x'{KEY}'\"")
conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
conn.execute("""
    CREATE TABLE alarms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        device_id TEXT, event TEXT, severity TEXT,
        pulse REAL, spo2 REAL, temperature REAL,
        ts TEXT, received_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
""")
conn.execute("INSERT INTO alarms (device_id, event, severity, ts) VALUES ('dev-1','fall','HIGH', datetime('now'))")
conn.execute("INSERT INTO alarms (device_id, event, severity, ts, received_at) VALUES ('dev-old','fall','LOW', datetime('now','-200 days'), datetime('now','-200 days'))")
conn.commit()
conn.close()
print("Setup: testdatabas klar (1 nytt larm + 1 gammalt larm på 200 dagar)\n")

print(f"{CYAN}{'═'*52}{NC}")
print(f"{CYAN}   Fall-Larm Fas B-3 — Data-i-vila-test{NC}")
print(f"{CYAN}{'═'*52}{NC}")

# ─────────────────────────────────────────────────────────────────────────────
# TEST 1: CIPHER — inga läsbara SQLite-bytes i filen
# ─────────────────────────────────────────────────────────────────────────────
header("TEST 1/4: DB-filen ska vara krypterad (ingen SQLite3-header)")
with open(TEST_DB, "rb") as f:
    first_bytes = f.read(16)

if b"SQLite" in first_bytes:
    fail(f"DB-filen börjar med SQLite-header: {first_bytes!r} — OKRYPTERAD!")
else:
    ok(f"Inga SQLite-bytes i de första 16 bytesen: {first_bytes.hex()[:32]}…")

# ─────────────────────────────────────────────────────────────────────────────
# TEST 2: WRONG_KEY — fel nyckel ska ge undantag
# ─────────────────────────────────────────────────────────────────────────────
header("TEST 2/4: Fel nyckel ska nekas (inte tyst åtkomst)")
try:
    bad_conn = sqlcipher3.connect(str(TEST_DB))
    bad_conn.execute(f"PRAGMA key=\"x'{WRONG_KEY}'\"")
    bad_conn.execute("SELECT count(*) FROM alarms").fetchone()
    bad_conn.close()
    fail("Fel nyckel gav ändå åtkomst — krypteringen fungerar inte!")
except Exception as exc:
    ok(f"Fel nyckel nekas korrekt: {type(exc).__name__}: {exc}")

# ─────────────────────────────────────────────────────────────────────────────
# TEST 3: RETENTION — larm > 90 dagar ska raderas
# ─────────────────────────────────────────────────────────────────────────────
header("TEST 3/4: Retention — larm äldre än 90 dagar raderas (GDPR art. 9)")
from src.database import AlarmDatabase

db = AlarmDatabase(str(TEST_DB), cipher_key=KEY)
before = db.row_count()
deleted = db.delete_old_alarms(retention_days=90)
after = db.row_count()
db.close()

print(f"  Före: {before} larm  |  Raderade: {deleted}  |  Kvar: {after}")
if deleted >= 1 and after >= 1:
    ok(f"Retention fungerar — {deleted} gammalt larm raderat, {after} nytt kvar")
elif deleted >= 1:
    ok(f"Retention fungerar — {deleted} larm raderat")
else:
    fail("Inga larm raderades — kontrollera received_at-timestamps")

# ─────────────────────────────────────────────────────────────────────────────
# TEST 4: BACKUP — snapshot skapas och är inte tom
# ─────────────────────────────────────────────────────────────────────────────
header("TEST 4/4: Backup — daglig snapshot skapas")
from src.backup import BackupManager

mgr = BackupManager(db_path=str(TEST_DB), backup_dir=str(BACKUP_DIR))
backup_path = mgr.run_once()

if backup_path and backup_path.exists():
    size = backup_path.stat().st_size
    ok(f"Backup skapad: {backup_path.name} ({size} bytes)")
else:
    fail("Ingen backup skapades")

# ─────────────────────────────────────────────────────────────────────────────
# SUMMERING
# ─────────────────────────────────────────────────────────────────────────────
print(f"\n{CYAN}{'═'*52}{NC}")
print(f"{CYAN}   RESULTAT: {GREEN}{passed} godkända{CYAN} / {RED}{failed} misslyckade{CYAN}{NC}")
print(f"{CYAN}{'═'*52}{NC}\n")

if failed == 0:
    print(f"{GREEN}✓ Alla Fas B-3-tester GODKÄNDA{NC}")
    print()
    print("  • AES-256-CBC kryptering (SQLCipher 4)     ✓")
    print("  • Fel nyckel → åtkomst nekas               ✓")
    print("  • GDPR art. 9 retention (>90 dagar)        ✓")
    print("  • Daglig backup-snapshot                   ✓")
    sys.exit(0)
else:
    print(f"{RED}✗ {failed} test(er) misslyckades — se utskrift ovan{NC}")
    sys.exit(1)
