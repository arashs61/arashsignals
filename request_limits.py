"""Atomic quotas and short-lived reservations shared by all server threads."""
import hashlib
import math
import time


def init_tables(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS request_limits(
      scope TEXT NOT NULL,identity TEXT NOT NULL,bucket INTEGER NOT NULL,
      count INTEGER NOT NULL,expires_at REAL NOT NULL,PRIMARY KEY(scope,identity,bucket));
    CREATE INDEX IF NOT EXISTS idx_limits_expiry ON request_limits(expires_at);
    CREATE TABLE IF NOT EXISTS request_leases(identity TEXT PRIMARY KEY,expires_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS request_limit_bonuses(
      grant_id TEXT PRIMARY KEY,scope TEXT NOT NULL,identity TEXT NOT NULL,
      bucket INTEGER NOT NULL,seconds INTEGER NOT NULL,amount INTEGER NOT NULL,
      expires_at REAL NOT NULL,created_at REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_limit_bonuses_window
      ON request_limit_bonuses(scope,identity,bucket,seconds,expires_at);
    """)


def effective_limit(con, scope, identity, base, seconds, now, *, already_hashed=False):
    """Read this window's active account grants without altering any counters.

    Callers holding an accounting transaction use this helper so the headroom
    check and charge see the same grant ledger. Expiry and bucket are checked
    independently; a stale ledger row cannot extend a grant into another day.
    A disabled base quota remains disabled even if an old grant exists.
    """
    if base <= 0:
        return base
    # A read-only status request against a pre-upgrade database keeps its
    # existing cap. Schema creation belongs to initialization, not reporting.
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='request_limit_bonuses'").fetchone():
        return base
    key = str(identity) if already_hashed else RequestLimits.identity(identity)
    bucket = int(now // seconds)
    row = con.execute(
        'SELECT COALESCE(SUM(amount),0) AS bonus FROM request_limit_bonuses '
        'WHERE scope=? AND identity=? AND bucket=? AND seconds=? '
        'AND amount>0 AND created_at<=? AND expires_at>? AND expires_at<=?',
        (scope, key, bucket, seconds, now, now, (bucket + 1) * seconds)).fetchone()
    return base + (row['bonus'] if row else 0)


class RequestLimits:
    def __init__(self, db, clock=time.time):
        self.db, self.clock = db, clock

    @staticmethod
    def identity(value):
        return hashlib.sha256(str(value).encode()).hexdigest()

    def effective_limit(self, scope, identity, base, seconds):
        with self.db() as con:
            return effective_limit(con, scope, identity, base, seconds, self.clock())

    def grant_bonus(self, grant_id, scope, identity, amount, seconds=86400, *, expires_at=None):
        """Record one operator-authorized account/day grant, idempotently.

        This is a server-side operation, deliberately not an HTTP endpoint.
        Global and agent budgets cannot be increased through an account grant.
        Grant identifiers are immutable: reuse never adds quota or extends time.
        Returns True only when a new grant was recorded.
        """
        if (not isinstance(grant_id, str) or not grant_id.strip() or len(grant_id) > 200
                or scope != 'ai_user_day' or seconds != 86400
                or not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0):
            raise ValueError('invalid account bonus grant')
        now = self.clock()
        bucket = int(now // seconds)
        end = (bucket + 1) * seconds
        expiry = end if expires_at is None else expires_at
        if (not isinstance(expiry, (int, float)) or isinstance(expiry, bool)
                or not math.isfinite(expiry) or not now < expiry <= end):
            raise ValueError('bonus must expire in the current daily window')
        key = self.identity(identity)
        expected = (scope, key, bucket, seconds, amount, expiry)
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT scope,identity,bucket,seconds,amount,expires_at '
                              'FROM request_limit_bonuses WHERE grant_id=?', (grant_id,)).fetchone()
            if row:
                if tuple(row) != expected:
                    raise ValueError('bonus grant identifier already exists')
                return False
            con.execute('INSERT INTO request_limit_bonuses('
                        'grant_id,scope,identity,bucket,seconds,amount,expires_at,created_at) '
                        'VALUES(?,?,?,?,?,?,?,?)', (grant_id, *expected, now))
        return True

    def allow(self, scope, identity, limit, seconds, *, consume=True):
        now, key = self.clock(), self.identity(identity)
        bucket = int(now // seconds)
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('DELETE FROM request_limits WHERE expires_at<=?',(now,))
            limit = effective_limit(con, scope, key, limit, seconds, now, already_hashed=True)
            row = con.execute('SELECT count FROM request_limits WHERE scope=? AND identity=? AND bucket=?',(scope,key,bucket)).fetchone()
            if limit <= 0 or (row and row['count'] >= limit): return False
            if consume:
                con.execute('INSERT INTO request_limits(scope,identity,bucket,count,expires_at) VALUES(?,?,?,?,?) ON CONFLICT(scope,identity,bucket) DO UPDATE SET count=count+1',
                            (scope,key,bucket,1,(bucket+1)*seconds))
        return True

    def clear(self, scope, identity):
        with self.db() as con:
            con.execute('DELETE FROM request_limits WHERE scope=? AND identity=?',(scope,self.identity(identity)))

    def consume_many(self, identity, policies):
        """Consume one request in every window, or return the blocking scope.

        A local rejection must not consume any allowance. One transaction also
        prevents concurrent threads from checking and spending separate windows.
        Existing counters from allow() use the same keys and remain in force.
        """
        now, key = self.clock(), self.identity(identity)
        windows = [(scope, limit, seconds, int(now // seconds))
                   for scope, limit, seconds in policies]
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('DELETE FROM request_limits WHERE expires_at<=?', (now,))
            for scope, limit, seconds, bucket in windows:
                limit = effective_limit(con, scope, key, limit, seconds, now, already_hashed=True)
                row = con.execute('SELECT count FROM request_limits WHERE scope=? AND identity=? AND bucket=?',
                                  (scope, key, bucket)).fetchone()
                if limit <= 0 or (row and row['count'] >= limit):
                    return scope
            for scope, limit, seconds, bucket in windows:
                con.execute('INSERT INTO request_limits(scope,identity,bucket,count,expires_at) VALUES(?,?,?,?,?) '
                            'ON CONFLICT(scope,identity,bucket) DO UPDATE SET count=count+1',
                            (scope, key, bucket, 1, (bucket + 1) * seconds))
        return None

    def reserve(self, identity, seconds=180):
        now, key = self.clock(), self.identity(identity)
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('DELETE FROM request_leases WHERE expires_at<=?',(now,))
            return bool(con.execute('INSERT OR IGNORE INTO request_leases(identity,expires_at) VALUES(?,?)',(key,now+seconds)).rowcount)

    def release(self, identity):
        with self.db() as con:
            con.execute('DELETE FROM request_leases WHERE identity=?',(self.identity(identity),))
