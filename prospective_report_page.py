"""Bounded read-only pages of the existing prospective evaluation reports."""

import re

from prospective_evaluation import _stamp


def prospective_report_page(service, before_id=None, limit=20, now=None):
    """Include all active cohorts on the first page and page through history."""
    now = _stamp(now)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError('invalid_prospective_page_size')
    if before_id is not None and (
        not isinstance(before_id, str) or re.fullmatch(r'[0-9a-f]{32}', before_id) is None
    ):
        raise ValueError('invalid_prospective_cursor')

    page = {
        'cohorts': [], 'next_before_id': None, 'paper_only': True,
        'entry_authority': False, 'profitability_verified': False,
    }
    with service.db() as con:
        # All rows and counts on this page refer to one SQLite read snapshot.
        con.execute('BEGIN')
        schema_ready = con.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='prospective_cohorts'"
        ).fetchone()
        if not schema_ready:
            if before_id is not None:
                raise ValueError('invalid_prospective_cursor')
            return page

        query = "SELECT * FROM prospective_cohorts WHERE status!='ACTIVE'"
        args = ()
        active = []
        if before_id is None:
            active = service._rows(con, "SELECT * FROM prospective_cohorts WHERE status='ACTIVE'")
        else:
            cursor = service._row(con, 'SELECT activated_at FROM prospective_cohorts WHERE id=?', (before_id,))
            if cursor is None:
                raise ValueError('invalid_prospective_cursor')
            stamp = cursor['activated_at']
            query += ' AND (activated_at < ? OR (activated_at = ? AND id > ?))'
            args = (stamp, stamp, before_id)

        history = service._rows(con, query + ' ORDER BY activated_at DESC,id LIMIT ?', (*args, limit + 1))
        if len(history) > limit:
            page['next_before_id'] = history[limit - 1]['id']
        cohorts = sorted(active + history[:limit], key=lambda row: (-row['activated_at'], row['id']))
        page['cohorts'] = [service._report(con, row, now) for row in cohorts]
    return page
