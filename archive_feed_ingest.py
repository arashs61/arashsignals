"""Store a live candle batch without building an archive coverage report.

Existing Forward protocols attest the legacy archive module's exact bytes.
Keep its reader, import and coverage API intact. The live feed shares the
archive's schema, validation and transaction context.
"""
import hashlib
import time

from trade_archive import canonical_json, source_context, validate_closed_bars


def ingest_closed_feed(archive, context, candles, *, now=None):
    context = source_context(context)
    encoded_context = canonical_json(context)
    identity = hashlib.sha256(encoded_context.encode()).hexdigest()
    recorded_at = time.time() if now is None else float(now)
    rows = validate_closed_bars(candles, context, now=recorded_at)
    changed = False
    with archive.connection() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('INSERT OR IGNORE INTO datasets VALUES(?,?,0,?)',
                    (identity, encoded_context, recorded_at))
        for row in rows:
            stamp = row['time']
            payload = canonical_json(row)
            prior = con.execute('SELECT payload FROM bars WHERE dataset_id=? AND time=?',
                                (identity, stamp)).fetchone()
            if prior and prior[0] == payload:
                continue
            if prior:
                con.execute(
                    'INSERT INTO corrections(dataset_id,time,old_hash,new_hash,recorded_at) VALUES(?,?,?,?,?)',
                    (identity, stamp, hashlib.sha256(prior[0].encode()).hexdigest(),
                     hashlib.sha256(payload.encode()).hexdigest(), recorded_at),
                )
            con.execute('INSERT INTO bars VALUES(?,?,?) ON CONFLICT(dataset_id,time) DO UPDATE SET payload=excluded.payload',
                        (identity, stamp, payload))
            changed = True
        if changed:
            con.execute('UPDATE datasets SET revision=revision+1,updated_at=? WHERE id=?',
                        (recorded_at, identity))
