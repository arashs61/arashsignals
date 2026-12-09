"""User-scoped policy storage and personal risk evidence, without broker access.

The application supplies the authenticated user id. No client field selects an
owner, and no policy or report changes a signal or an executed-trade record.
The caller owns commit/rollback and must enforce its usual authentication/CSRF.
"""
from __future__ import annotations

import json
import sqlite3
import time

from portfolio_risk import assess_portfolio, validate_policy, _number


class PortfolioRiskService:
    def __init__(self, connection):
        if not isinstance(connection, sqlite3.Connection):
            raise TypeError('sqlite_connection_required')
        self.connection = connection

    @staticmethod
    def ensure_schema(connection):
        # execute(), rather than executescript(), preserves the caller transaction.
        connection.execute('''CREATE TABLE IF NOT EXISTS personal_risk_policies(
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL CHECK(revision>0),
            policy_json TEXT NOT NULL,
            updated_at REAL NOT NULL)''')

    def _user(self, user_id):
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ValueError('invalid_user_id')
        if not self.connection.execute('SELECT 1 FROM users WHERE id=?', (user_id,)).fetchone():
            raise ValueError('unknown_user')
        return user_id

    @staticmethod
    def _now(now):
        moment = _number(time.time() if now is None else now)
        if moment <= 0:
            raise ValueError('invalid_now')
        return moment

    def load_policy(self, user_id, *, now=None):
        owner, moment = self._user(user_id), self._now(now)
        row = self.connection.execute(
            'SELECT revision,policy_json,updated_at FROM personal_risk_policies WHERE user_id=?',
            (owner,)).fetchone()
        if row is None:
            return {'revision': 0, 'policy': validate_policy({}, now=moment),
                    'status': 'default', 'updated_at': None}
        revision, raw, updated_at = row
        try:
            policy = validate_policy(json.loads(raw), now=moment)
        except (TypeError, ValueError, json.JSONDecodeError):
            return {'revision': revision, 'policy': None,
                    'status': 'invalid', 'updated_at': updated_at}
        return {'revision': revision, 'policy': policy,
                'status': 'saved', 'updated_at': updated_at}

    def save_policy(self, user_id, policy, *, now=None, expected_revision=None):
        owner, moment = self._user(user_id), self._now(now)
        normalized = validate_policy(policy, now=moment)
        if (expected_revision is not None and
                (isinstance(expected_revision, bool) or not isinstance(expected_revision, int)
                 or expected_revision < 0)):
            raise ValueError('invalid_expected_revision')
        raw = json.dumps(normalized, sort_keys=True, separators=(',', ':'), allow_nan=False)
        row = self.connection.execute(
            'SELECT revision,policy_json FROM personal_risk_policies WHERE user_id=?',
            (owner,)).fetchone()
        current_revision = row[0] if row else 0
        if expected_revision is not None and current_revision != expected_revision:
            raise ValueError('risk_policy_revision_conflict')
        if row and row[1] == raw:
            return self.load_policy(owner, now=moment)
        next_revision = current_revision + 1
        if row:
            changed = self.connection.execute(
                '''UPDATE personal_risk_policies SET revision=?,policy_json=?,updated_at=?
                   WHERE user_id=? AND revision=?''',
                (next_revision, raw, moment, owner, current_revision)).rowcount
            if changed != 1:
                raise ValueError('risk_policy_revision_conflict')
        else:
            try:
                self.connection.execute(
                    'INSERT INTO personal_risk_policies(user_id,revision,policy_json,updated_at) VALUES(?,?,?,?)',
                    (owner, next_revision, raw, moment))
            except sqlite3.IntegrityError:
                raise ValueError('risk_policy_revision_conflict') from None
        return self.load_policy(owner, now=moment)

    def _recorded_activity(self, owner):
        # These are site records, not an inventory declaration. Signal targets,
        # calculator snapshots and site PNL lack verified broker execution units.
        rows = self.connection.execute(
            '''SELECT id,signal_id,status,opened_at,closed_at FROM tracked_trades
               WHERE user_id=? ORDER BY id DESC LIMIT 100''', (owner,)).fetchall()
        counts = self.connection.execute(
            '''SELECT COUNT(*),SUM(CASE WHEN status='OPEN' THEN 1 ELSE 0 END)
               FROM tracked_trades WHERE user_id=?''', (owner,)).fetchone()
        results = self.connection.execute(
            '''SELECT id,symbol,timeframe,outcome,pnl,created_at FROM trade_memory
               WHERE user_id=? ORDER BY id DESC LIMIT 100''', (owner,)).fetchall()
        def dictionaries(values, keys):
            return [dict(zip(keys, row)) for row in values]
        return {'source': 'user_recorded_site_activity',
            'broker_connected': False, 'inventory_complete': False,
            'total_recorded_trades': counts[0], 'site_open_records': counts[1] or 0,
            'trades': dictionaries(rows, ('id', 'signal_id', 'status', 'opened_at', 'closed_at')),
            'results': dictionaries(results, ('id', 'symbol', 'timeframe', 'outcome', 'pnl', 'created_at')),
            'pnl_account_currency_verified': False,
            'reason': 'Site records do not establish all broker positions, remaining quantities or net-PNL currency.'}

    def report(self, user_id, proposal, *, now=None, positions=None, daily=None):
        owner, moment = self._user(user_id), self._now(now)
        stored = self.load_policy(owner, now=moment)
        # Invalid stored data must yield UNKNOWN, not a permissive replacement.
        report = assess_portfolio(proposal, positions, stored['policy'], moment, daily=daily)
        report.update(policy_revision=stored['revision'], policy_status=stored['status'],
                      recorded_activity=self._recorded_activity(owner))
        return report
