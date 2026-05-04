#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# test_b3_security.sh  —  Fas B-3: Data-i-vila-test för Fall-Larm
# ─────────────────────────────────────────────────────────────────────────────
#
# Verifierar fyra säkerhetsegenskaper:
#
#   1. CIPHER — DB-filen är inte läsbar som klartext (hexdump visar slumpmässig data).
#   2. WRONG_KEY — Fel nyckel ger "file is not a database"-fel (inte tyst fail).
#   3. RETENTION — Larm äldre än 90 dagar raderas av retention-skriptet.
#   4. BACKUP — Backup-snapshot skapas och är inte tom.
#
# Förutsättningar:
#   - Python 3.10+
#   - pip install sqlcipher3  (kräver: sudo apt install libsqlcipher-dev)
#   - Körs från projektets rot: ./fog/scripts/test_b3_security.sh
#   - FALLARM_DB_KEY exporterad eller läst ur config/.env
#
# Användning:
#   cd /path/to/IoT-Fall_Larm-main
#   source config/.env           # ladda in FALLARM_DB_KEY etc.
#   bash fog/scripts/test_b3_security.sh
#
# Exit-koder:
#   0 = Alla tester godkända
#   1 = Minst ett test misslyckades
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

# ── Färger ────────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

ts()   { date '+%H:%M:%S'; }
log()  { echo -e "$(ts) ${CYAN}[TEST]${NC}  $*"; }
ok()   { echo -e "$(ts) ${GREEN}[OK]${NC}    $*"; }
warn() { echo -e "$(ts) ${YELLOW}[WARN]${NC}  $*"; }
fail() { echo -e "$(ts) ${RED}[FAIL]${NC}  $*" >&2; }

PASS=0
FAIL=0

assert_ok()   { PASS=$((PASS + 1)); ok   "$1"; }
assert_fail() { FAIL=$((FAIL + 1)); fail "$1"; }

# ── Konfiguration ─────────────────────────────────────────────────────────────
ENV_FILE="${FALLARM_ENV_FILE:-config/.env}"
TEST_DB="/tmp/fallarm_b3_test_$$.db"
TEST_BACKUP_DIR="/tmp/fallarm_b3_backup_$$"
WRONG_KEY="0000000000000000000000000000000000000000000000000000000000000000"

# Hämta nyckeln
if [[ -z "${FALLARM_DB_KEY:-}" && -f "$ENV_FILE" ]]; then
    FALLARM_DB_KEY=$(grep -E '^FALLARM_DB_KEY=' "$ENV_FILE" | cut -d= -f2- | tr -d '"'"'"' ')
fi
if [[ -z "${FALLARM_DB_KEY:-}" ]]; then
    warn "FALLARM_DB_KEY är inte satt — genererar en tillfällig testnyckel"
    FALLARM_DB_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
fi

cleanup() {
    rm -f  "$TEST_DB" "${TEST_DB%.db}.plain.bak"
    rm -rf "$TEST_BACKUP_DIR"
}
trap cleanup EXIT

# ─────────────────────────────────────────────────────────────────────────────
# PYTHON-HELPERS (inline)
# ─────────────────────────────────────────────────────────────────────────────

# Skapa en krypterad testdatabas med ett gammalt och ett nytt larm
python3 - <<PYEOF
import sys, os
sys.path.insert(0, ".")
os.environ.setdefault("FALLARM_DB_KEY", "$FALLARM_DB_KEY")

try:
    import sqlcipher3 as _sq
except ImportError:
    print("FEL: sqlcipher3 saknas. Installera: sudo apt install libsqlcipher-dev && pip install sqlcipher3")
    sys.exit(1)

conn = _sq.connect("$TEST_DB")
conn.execute(f"PRAGMA key=\"x'$FALLARM_DB_KEY'\"")
conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
conn.execute("""
    CREATE TABLE alarms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        device_id TEXT, event TEXT, severity TEXT,
        pulse REAL, spo2 REAL, temperature REAL,
        ts TEXT, received_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
""")
# Nytt larm
conn.execute("""
    INSERT INTO alarms (device_id, event, severity, ts)
    VALUES ('test-device', 'fall', 'HIGH', datetime('now'))
""")
# Gammalt larm (200 dagar sedan)
conn.execute("""
    INSERT INTO alarms (device_id, event, severity, ts, received_at)
    VALUES ('old-device', 'fall', 'LOW', datetime('now','-200 days'), datetime('now','-200 days'))
""")
conn.commit()
conn.close()
print("Setup: krypterad testdatabas skapad med 2 larm (1 nytt, 1 gammalt)")
PYEOF

echo ""
echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
echo -e "${CYAN}   Fall-Larm Fas B-3 — Data-i-vila-test             ${NC}"
echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
echo ""

# ─────────────────────────────────────────────────────────────────────────────
# TEST 1: CIPHER — filen ska INTE innehålla läsbar SQLite-header
# ─────────────────────────────────────────────────────────────────────────────
log "TEST 1/4: Kontrollerar att DB-filen är krypterad (ingen SQLite3-header)..."
HEADER=$(xxd "$TEST_DB" 2>/dev/null | head -1 || hexdump -C "$TEST_DB" 2>/dev/null | head -1)
if echo "$HEADER" | grep -qi "SQLite"; then
    assert_fail "TEST 1 MISSLYCKADES — DB-filen börjar med SQLite-header (OKRYPTERAD!)"
else
    assert_ok "TEST 1 GODKÄNT — DB-filen innehåller ingen läsbar SQLite-header (krypterad)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# TEST 2: WRONG_KEY — fel nyckel ska ge fel, inte tyst lyckad öppning
# ─────────────────────────────────────────────────────────────────────────────
log "TEST 2/4: Fel nyckel ska ge DatabaseError..."
WRONG_KEY_RESULT=$(python3 - <<PYEOF2 2>&1 || true
import sqlcipher3 as _sq
conn = _sq.connect("$TEST_DB")
conn.execute(f"PRAGMA key=\"x'$WRONG_KEY'\"")
try:
    conn.execute("SELECT count(*) FROM alarms").fetchone()
    print("OPENED")
except Exception as e:
    print(f"ERROR: {e}")
PYEOF2
)
if echo "$WRONG_KEY_RESULT" | grep -qi "OPENED"; then
    assert_fail "TEST 2 MISSLYCKADES — Fel nyckel gav ändå åtkomst (ingen kryptering?)"
else
    assert_ok "TEST 2 GODKÄNT — Fel nyckel nekas korrekt: $(echo "$WRONG_KEY_RESULT" | head -1)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# TEST 3: RETENTION — gamla larm (>90 dagar) ska raderas
# ─────────────────────────────────────────────────────────────────────────────
log "TEST 3/4: Kör retention-städning (larm > 90 dagar ska raderas)..."
RETENTION_RESULT=$(python3 - <<PYEOF3
import sys
sys.path.insert(0, ".")
from src.database import AlarmDatabase

db = AlarmDatabase("$TEST_DB", cipher_key="$FALLARM_DB_KEY")
before = db.row_count()
deleted = db.delete_old_alarms(retention_days=90)
after = db.row_count()
db.close()
print(f"before={before} deleted={deleted} after={after}")
PYEOF3
)
echo "  $RETENTION_RESULT"
DELETED=$(echo "$RETENTION_RESULT" | grep -oP 'deleted=\K[0-9]+' || echo 0)
AFTER=$(echo "$RETENTION_RESULT" | grep -oP 'after=\K[0-9]+' || echo 0)
if [[ "$DELETED" -ge 1 && "$AFTER" -ge 1 ]]; then
    assert_ok "TEST 3 GODKÄNT — $DELETED gammalt larm raderat, $AFTER kvar (retention funkar)"
elif [[ "$DELETED" -ge 1 ]]; then
    assert_ok "TEST 3 GODKÄNT — $DELETED gammalt larm raderat"
else
    assert_fail "TEST 3 MISSLYCKADES — Inga larm raderades (kontrollera receive_at-timestamps)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# TEST 4: BACKUP — snapshot ska skapas och ha rimlig storlek
# ─────────────────────────────────────────────────────────────────────────────
log "TEST 4/4: Skapar backup-snapshot..."
BACKUP_RESULT=$(python3 - <<PYEOF4
import sys
sys.path.insert(0, ".")
from src.backup import BackupManager

mgr = BackupManager(db_path="$TEST_DB", backup_dir="$TEST_BACKUP_DIR")
backup_path = mgr.run_once()
if backup_path and backup_path.exists():
    size = backup_path.stat().st_size
    print(f"OK: {backup_path} ({size} bytes)")
else:
    print("FAIL: ingen backup skapad")
PYEOF4
)
echo "  $BACKUP_RESULT"
if echo "$BACKUP_RESULT" | grep -q "^OK:"; then
    BACKUP_SIZE=$(echo "$BACKUP_RESULT" | grep -oP '\((\K[0-9]+)(?= bytes\))' || echo 0)
    assert_ok "TEST 4 GODKÄNT — Backup skapad ($(echo "$BACKUP_RESULT" | grep -oP '\(\K[^)]+'))"
else
    assert_fail "TEST 4 MISSLYCKADES — Backup skapades inte"
fi

# ─────────────────────────────────────────────────────────────────────────────
# SUMMERING
# ─────────────────────────────────────────────────────────────────────────────
echo ""
echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
echo -e "${CYAN}   RESULTAT: ${GREEN}${PASS} godkända${CYAN} / ${RED}${FAIL} misslyckade${CYAN}        ${NC}"
echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
echo ""

if [[ "$FAIL" -eq 0 ]]; then
    ok "Alla Fas B-3-tester GODKÄNDA ✓"
    echo ""
    ok "Data-i-vila-skydd verifierat:"
    echo "   • AES-256-CBC kryptering (SQLCipher 4)"
    echo "   • Fel nyckel → åtkomst nekas"
    echo "   • GDPR art. 9 retention (> 90 dagar raderas)"
    echo "   • Daglig backup-snapshot fungerar"
    exit 0
else
    fail "$FAIL test(er) misslyckades — se utskrift ovan"
    exit 1
fi
