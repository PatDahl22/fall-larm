#!/usr/bin/env python3
"""
migrate_db.py  —  Fas B-3: Migrera okrypterad SQLite → SQLCipher

Engångsskript som konverterar en befintlig okrypterad Fall-Larm-databas
till en SQLCipher-krypterad databas.  Originalet tas bort INTE —
det döps om till *.plain.bak så att du kan verifiera resultatet innan
du raderar manuellt.

Förutsättningar:
    sudo apt install libsqlcipher-dev
    pip install sqlcipher3

Användning:
    python fog/scripts/migrate_db.py \\
        --source database/fall_larm_demo.db \\
        --key   <64-tecken-hex-nyckel>

    # eller läs nyckeln ur .env automatiskt:
    python fog/scripts/migrate_db.py --source database/fall_larm_demo.db --env config/.env

Exit-koder:
    0 = Migration lyckades
    1 = Fel (se utskrift)
"""

import argparse
import os
import shutil
import sqlite3
import sys
from pathlib import Path


def load_key_from_env(env_path: str) -> str | None:
    """Läser FALLARM_DB_KEY ur en enkel KEY=VALUE-.env-fil."""
    p = Path(env_path)
    if not p.exists():
        return None
    with p.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("FALLARM_DB_KEY="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                return value or None
    return None


def migrate(source: Path, key: str) -> Path:
    """
    Skapar en ny krypterad DB bredvid originalet och kopierar all data.
    Returnerar sökvägen till den krypterade filen.
    """
    try:
        import sqlcipher3  # type: ignore[import]
    except ImportError:
        print(
            "FEL: sqlcipher3 saknas.\n"
            "Installera med: sudo apt install libsqlcipher-dev && pip install sqlcipher3",
            file=sys.stderr,
        )
        sys.exit(1)

    encrypted_path = source.with_suffix(".db.enc_tmp")

    print(f"  Källdatabas  : {source}")
    print(f"  Temporär enc : {encrypted_path}")

    # ── Steg 1: Öppna gamla (okrypterade) DB ─────────────────────────────────
    old_conn = sqlite3.connect(str(source))
    old_conn.row_factory = sqlite3.Row

    # ── Steg 2: Öppna ny (krypterad) DB ──────────────────────────────────────
    new_conn = sqlcipher3.connect(str(encrypted_path))
    new_conn.execute(f"PRAGMA key=\"x'{key}'\"")
    # Verifiera att krypteringen är aktiv
    new_conn.execute("SELECT count(*) FROM sqlite_master").fetchone()

    # ── Steg 3: Kopiera schema ────────────────────────────────────────────────
    # Filtrera bort SQLites interna tabeller (sqlite_sequence, sqlite_stat*).
    # Dessa skapas automatiskt av SQLite och kraschar om man försöker
    # skapa dem manuellt ("object name reserved for internal use").
    schema_rows = old_conn.execute(
        """
        SELECT sql FROM sqlite_master
        WHERE sql IS NOT NULL
          AND name NOT LIKE 'sqlite_%'
        ORDER BY rootpage
        """
    ).fetchall()
    for row in schema_rows:
        new_conn.execute(row[0])

    # ── Steg 4: Kopiera data rad-för-rad ─────────────────────────────────────
    tables = [
        r[0]
        for r in old_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    ]
    total_rows = 0
    for table in tables:
        rows = old_conn.execute(f"SELECT * FROM {table}").fetchall()
        if rows:
            placeholders = ", ".join("?" * len(rows[0]))
            new_conn.executemany(
                f"INSERT INTO {table} VALUES ({placeholders})",
                [tuple(r) for r in rows],
            )
        total_rows += len(rows)
        print(f"  Kopierade {len(rows):>6} rader från tabell '{table}'")

    new_conn.commit()
    old_conn.close()
    new_conn.close()

    # ── Steg 5: Byt namn ──────────────────────────────────────────────────────
    backup_path = source.with_suffix(".plain.bak")
    shutil.move(str(source), str(backup_path))
    shutil.move(str(encrypted_path), str(source))

    print(f"\n  Original sparad som : {backup_path}")
    print(f"  Krypterad DB nu på  : {source}")
    print(f"  Totalt kopierade    : {total_rows} rader")
    return source


def verify(db_path: Path, key: str) -> None:
    """Öppnar den krypterade DB och räknar rader som ett snabbtest."""
    try:
        import sqlcipher3  # type: ignore[import]
    except ImportError:
        print("Hoppar över verifiering — sqlcipher3 saknas", file=sys.stderr)
        return

    conn = sqlcipher3.connect(str(db_path))
    conn.execute(f"PRAGMA key=\"x'{key}'\"")
    count = conn.execute("SELECT count(*) FROM alarms").fetchone()[0]
    conn.close()
    print(f"\n  Verifiering OK — {count} larm kan läsas med angiven nyckel")


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrera Fall-Larm SQLite-databas till SQLCipher-krypterad format"
    )
    parser.add_argument(
        "--source",
        required=True,
        help="Sökväg till befintlig (okrypterad) .db-fil",
    )
    parser.add_argument(
        "--key",
        default=None,
        help="64-tecken hex-nyckel (32 bytes).  Alternativt: använd --env.",
    )
    parser.add_argument(
        "--env",
        default=None,
        help="Sökväg till .env-fil varifrån FALLARM_DB_KEY läses",
    )
    args = parser.parse_args()

    # ── Hämta nyckel ─────────────────────────────────────────────────────────
    key: str | None = args.key
    if not key and args.env:
        key = load_key_from_env(args.env)
    if not key:
        key = os.getenv("FALLARM_DB_KEY")
    if not key:
        print(
            "FEL: Ingen nyckel angiven.\n"
            "Ange --key <hex>, --env <sökväg>, eller sätt miljövariabeln FALLARM_DB_KEY.",
            file=sys.stderr,
        )
        return 1
    if len(key) != 64 or not all(c in "0123456789abcdefABCDEF" for c in key):
        print(
            "FEL: Nyckeln måste vara exakt 64 hexadecimala tecken (32 bytes).",
            file=sys.stderr,
        )
        return 1

    source = Path(args.source)
    if not source.exists():
        print(f"FEL: Källfilen '{source}' hittades inte.", file=sys.stderr)
        return 1

    print("\n════════════════════════════════════════════════")
    print("  Fall-Larm Fas B-3 — DB-migrering till SQLCipher")
    print("════════════════════════════════════════════════\n")

    try:
        migrate(source, key)
        verify(source, key)
    except Exception as exc:
        print(f"\nFEL under migrering: {exc}", file=sys.stderr)
        return 1

    print("\n✓ Migrering klar — databasen är nu krypterad med AES-256-CBC (SQLCipher 4)")
    print("  Du kan nu radera *.plain.bak-filen när du verifierat att allt fungerar.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
