"""Append-only future price comparison. No trading or model promotion authority.

Decision origins are six-bar UTC boundaries strictly after activation. Control
is frozen at first receipt; a delayed challenger must arrive before the first
future candle closes. Missing forecasts remain missing and use unchanged-price
fallback only in the explicitly labelled all-opportunity descriptive series.
"""
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import statistics
import time
import uuid

REVISION = 'locked_price_forward_base6_v47'
CONTEXT_BARS, HORIZON_BARS, SAMPLE_COUNT = 256, 6, 4
SEEDS = [4600256, 4600257, 4600258, 4600259]
CRITERIA = {'minimum_mature_pairs': 50, 'minimum_challenger_coverage': .90,
            'maximum_mae_ratio_control': .95, 'maximum_mae_ratio_unchanged': .95,
            'minimum_direction_hit_rate': .55, 'minimum_active_proxy_samples': 20,
            'minimum_mean_opportunity_net_bps': 0., 'chronological_blocks': 5}
MAX_ORIGINS, MAX_BARS, MAX_RECEIPTS_PER_ORIGIN = 10000, 65000, 8
CONTEXT_FIELDS = ('symbol', 'timeframe', 'provider', 'source_id')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('invalid_number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('invalid_number')
    return value


def _now(value):
    value = _number(time.time() if value is None else value)
    if value <= 0:
        raise ValueError('invalid_timestamp')
    return value


def _context(value):
    if not isinstance(value, dict):
        raise ValueError('invalid_context')
    result = {key: str(value.get(key, '')).strip() for key in CONTEXT_FIELDS}
    result.update(symbol=result['symbol'].upper(), provider=result['provider'].upper())
    if (not re.fullmatch(r'[A-Z0-9_]+:ETHUSDT', result['symbol'])
            or result['timeframe'] not in {'30', '60'}
            or not re.fullmatch(r'[A-Z][A-Z0-9_]{1,31}', result['provider'])
            or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', result['source_id'])):
        raise ValueError('invalid_context')
    return result


def _protocol(value):
    result = _context(value)
    for key in ('control_revision', 'challenger_revision', 'model_revision',
                'tokenizer_revision', 'recipe_id'):
        item = value.get(key)
        if not isinstance(item, str) or not item.strip() or len(item) > 256:
            raise ValueError('missing_' + key)
        result[key] = item
    for key in ('model_sha256', 'tokenizer_sha256', 'challenger_config_digest', 'cost_profile_digest'):
        item = value.get(key)
        if not isinstance(item, str) or not re.fullmatch(r'[a-fA-F0-9]{64}', item):
            raise ValueError('missing_' + key)
        result[key] = item.lower()
    result['cost_bps'] = _number(value.get('cost_bps'))
    if not 0 <= result['cost_bps'] <= 600:
        raise ValueError('invalid_cost')
    fixed = {'revision': REVISION, 'context_bars': CONTEXT_BARS, 'horizon_bars': HORIZON_BARS,
             'sample_count': SAMPLE_COUNT, 'seeds': SEEDS, 'criteria': CRITERIA}
    if any(key in value and value[key] != expected for key, expected in fixed.items()):
        raise ValueError('changed_predeclared_protocol')
    result.update(json.loads(_json(fixed)))
    return result


def _bars(candles, context, now):
    seconds = int(context['timeframe']) * 60
    if not isinstance(candles, (list, tuple)) or len(candles) > 5000:
        raise ValueError('invalid_candles')
    rows = []
    for raw in candles:
        if not isinstance(raw, dict):
            raise ValueError('invalid_candles')
        for key in CONTEXT_FIELDS:
            normalize = str.upper if key in {'symbol','provider'} else lambda text:text
            if key in raw and normalize(str(raw[key])) != normalize(str(context[key])):
                raise ValueError('mixed_source')
        stamp = _number(raw.get('time'))
        row = {key: _number(raw.get(key, 0) if key == 'volume' else raw.get(key))
               for key in ('open', 'high', 'low', 'close', 'volume')}
        if (stamp <= 0 or int(stamp) != stamp or stamp % seconds or stamp + seconds > now
                or min(row[k] for k in ('open', 'high', 'low', 'close')) <= 0
                or row['volume'] < 0 or row['low'] > min(row['open'], row['close'])
                or row['high'] < max(row['open'], row['close'])):
            raise ValueError('invalid_candles')
        row['time'] = int(stamp)
        rows.append(row)
    if any(b['time'] <= a['time'] for a, b in zip(rows, rows[1:])):
        raise ValueError('unordered_candles')
    return rows


def _forecast(value, role, protocol, origin, reference):
    if not isinstance(value, dict) or value.get('available') is not True:
        return {'available': False, 'reason': str((value or {}).get('reason', 'forecast_missing'))[:100] if isinstance(value, dict) else 'forecast_missing'}
    seconds = int(protocol['timeframe'])*60
    try:
        if (str(value.get('symbol', '')).upper() != protocol['symbol']
                or str(value.get('timeframe')) != protocol['timeframe']
                or value.get('as_of_bar') != origin-seconds):
            raise ValueError()
        if role == 'control':
            if value.get('version') != protocol['control_revision']:
                raise ValueError()
        else:
            if (value.get('entry_authority') is not False
                    or value.get('validated_for_entry') is not False
                    or str(value.get('provider', '')).upper() != protocol['provider']
                    or value.get('source_id') != protocol['source_id']):
                raise ValueError()
            for key, report_key in (('challenger_revision', 'revision'), ('model_revision', 'model_revision'),
                    ('tokenizer_revision', 'tokenizer_revision'), ('model_sha256', 'model_sha256'),
                    ('tokenizer_sha256', 'tokenizer_sha256'), ('challenger_config_digest', 'config_digest')):
                if value.get(report_key) != protocol[key]:
                    raise ValueError()
        candidates = [row for row in value.get('horizons', []) if isinstance(row, dict) and row.get('horizon_bars') == HORIZON_BARS]
        if len(candidates) != 1 or candidates[0].get('available') is False:
            raise ValueError()
        raw = candidates[0]
        point = _number(raw.get('point_price'))
        if point <= 0:
            raise ValueError()
        result = {'available': True, 'point_price': point,
                  'return_pct': 100*(point/reference-1), 'source_report_digest': fingerprint(value)}
        if raw.get('low') is not None and raw.get('high') is not None:
            low, high = _number(raw['low']), _number(raw['high'])
            if not 0 < low <= high:
                raise ValueError()
            result.update(low=low, high=high)
        if role == 'challenger':
            result.update(range_kind='uncalibrated_sample_range')
        return result
    except (KeyError, TypeError, ValueError, OverflowError):
        return {'available': False, 'reason': 'forecast_identity_or_numbers_invalid'}


def _series(rows, role, costs, *, fallback=False):
    errors, hits, active, nets, ranges = [], [], [], [], []
    for row in rows:
        forecast = row.get(role) or {}
        if not forecast.get('available') and not fallback:
            continue
        reference, target = row['reference'], row['target']
        point = forecast.get('point_price', reference) if forecast.get('available') else reference
        predicted, actual = math.log(point/reference), math.log(target/reference)
        errors.append(abs(predicted-actual)*10000)
        if abs(predicted) > 1e-12:
            hits.append(int(predicted*actual > 0))
        trade = abs(predicted)*10000 > costs
        active.append(trade)
        nets.append((1 if predicted > 0 else -1)*(target/reference-1)*10000-costs if trade else 0.)
        if forecast.get('available') and 'low' in forecast and 'high' in forecast:
            ranges.append(int(forecast['low'] <= target <= forecast['high']))
    return {'samples': len(errors), 'mae_bps': statistics.mean(errors) if errors else None,
            'direction_samples': len(hits), 'direction_hits': sum(hits),
            'direction_hit_rate': statistics.mean(hits) if hits else None,
            'active_proxy_samples': sum(active),
            'mean_opportunity_net_bps': statistics.mean(nets) if nets else None,
            'total_proxy_net_bps': sum(nets) if nets else None,
            'sample_range_observations': len(ranges),
            'observed_range_hit_rate': statistics.mean(ranges) if ranges else None,
            'range_coverage_is_calibration': False,
            'proxy_is_tp_sl_trade_or_net_r': False}


class ForwardComparison:
    def __init__(self, data_dir):
        self.path = Path(data_dir)/'forward_price_comparison.db'

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=.5)
        con.row_factory = sqlite3.Row
        try:
            con.executescript('''
              CREATE TABLE IF NOT EXISTS fc_protocols(id TEXT PRIMARY KEY,market TEXT NOT NULL,digest TEXT NOT NULL,activated_at REAL NOT NULL,scheduled_start INTEGER NOT NULL,protocol_json TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS fc_market ON fc_protocols(market,activated_at);
              CREATE TABLE IF NOT EXISTS fc_origins(id TEXT PRIMARY KEY,cohort_id TEXT NOT NULL,origin INTEGER NOT NULL,observed_at REAL NOT NULL,input_digest TEXT NOT NULL,reference_json TEXT NOT NULL,control_json TEXT NOT NULL,initial_reason TEXT NOT NULL,UNIQUE(cohort_id,origin));
              CREATE TABLE IF NOT EXISTS fc_predictions(origin_id TEXT PRIMARY KEY,recorded_at REAL NOT NULL,payload_json TEXT NOT NULL,digest TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS fc_outcomes(origin_id TEXT PRIMARY KEY,recorded_at REAL NOT NULL,target_json TEXT NOT NULL,input_digest TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS fc_bars(cohort_id TEXT NOT NULL,time INTEGER NOT NULL,payload_json TEXT NOT NULL,digest TEXT NOT NULL,first_seen REAL NOT NULL,PRIMARY KEY(cohort_id,time));
              CREATE TABLE IF NOT EXISTS fc_conflicts(cohort_id TEXT NOT NULL,time INTEGER NOT NULL,old_digest TEXT NOT NULL,new_digest TEXT NOT NULL,observed_at REAL NOT NULL,UNIQUE(cohort_id,time,new_digest));
              CREATE TABLE IF NOT EXISTS fc_receipts(cohort_id TEXT NOT NULL,origin INTEGER NOT NULL,kind TEXT NOT NULL,detail_json TEXT NOT NULL,digest TEXT NOT NULL,observed_at REAL NOT NULL,UNIQUE(cohort_id,origin,kind,digest));
            ''')
            con.execute('BEGIN IMMEDIATE')
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    @staticmethod
    def _latest(con, market):
        return con.execute('SELECT rowid,* FROM fc_protocols WHERE market=? ORDER BY rowid DESC LIMIT 1', (market,)).fetchone()

    @staticmethod
    def _public_protocol(row):
        return {'cohort_id': row['id'], 'activated_at': row['activated_at'],
                'scheduled_start': row['scheduled_start'], 'protocol': json.loads(row['protocol_json']),
                'entry_authority': False, 'automatic_promotion': False}

    def ensure_protocol(self, protocol, now=None):
        protocol, now = _protocol(protocol), _now(now)
        market = protocol['symbol']+'|'+protocol['timeframe']
        digest = fingerprint(protocol)
        with self._db() as con:
            latest = self._latest(con, market)
            if latest and latest['digest'] == digest:
                return self._public_protocol(latest)
            if latest and now < latest['activated_at']:
                raise ValueError('protocol_activation_before_current')
            stride = int(protocol['timeframe'])*60*HORIZON_BARS
            scheduled = (int(now)//stride+1)*stride
            key = fingerprint([digest, now, uuid.uuid4().hex])
            con.execute('INSERT INTO fc_protocols VALUES(?,?,?,?,?,?)',
                (key, market, digest, now, scheduled, _json(protocol)))
            return self._public_protocol(con.execute('SELECT * FROM fc_protocols WHERE id=?', (key,)).fetchone())

    @staticmethod
    def _receipt(con, cohort, origin, kind, detail, now):
        digest = fingerprint(detail)
        count = con.execute('SELECT COUNT(*) FROM fc_receipts WHERE cohort_id=? AND origin=?', (cohort, origin)).fetchone()[0]
        if count < MAX_RECEIPTS_PER_ORIGIN:
            con.execute('INSERT OR IGNORE INTO fc_receipts VALUES(?,?,?,?,?,?)', (cohort, origin, kind, _json(detail), digest, now))

    @staticmethod
    def _capture(con, cohort, bars, now):
        count = con.execute('SELECT COUNT(*) FROM fc_bars WHERE cohort_id=?', (cohort,)).fetchone()[0]
        for bar in bars:
            digest = fingerprint(bar)
            old = con.execute('SELECT digest FROM fc_bars WHERE cohort_id=? AND time=?', (cohort, bar['time'])).fetchone()
            if old and old['digest'] != digest:
                con.execute('INSERT OR IGNORE INTO fc_conflicts VALUES(?,?,?,?,?)', (cohort, bar['time'], old['digest'], digest, now))
            elif not old and count < MAX_BARS:
                con.execute('INSERT INTO fc_bars VALUES(?,?,?,?,?)', (cohort, bar['time'], _json(bar), digest, now))
                count += 1

    @staticmethod
    def _conflicted(con, cohort, origin, seconds):
        return bool(con.execute('SELECT 1 FROM fc_conflicts WHERE cohort_id=? AND time>=? AND time<? LIMIT 1',
            (cohort, origin-CONTEXT_BARS*seconds, origin+HORIZON_BARS*seconds)).fetchone())

    def observe(self, status, candles, control_forecast, challenger_forecast, now=None):
        now = _now(now)
        if not isinstance(status, dict):
            return {'accepted': False, 'reason': 'invalid_status', 'entry_authority': False}
        if status.get('forward_protocol') is not None:
            try:
                requested = _protocol(status['forward_protocol'])
                if (status.get('exact') is not True or status.get('sources_consistent') is not True
                        or str(status.get('provider_key', status.get('provider', ''))).upper() != requested['provider']
                        or status.get('source_id') != requested['source_id']
                        or status.get('recipe_id') != requested['recipe_id']
                        or _number((status.get('policy') or {}).get('round_trip_cost_bps')) != requested['cost_bps']):
                    raise ValueError('untrusted_or_changed_context')
                selected = self.ensure_protocol(requested, now)
                cohort_id = selected['cohort_id']
            except (ValueError, TypeError, KeyError, OverflowError) as error:
                return {'accepted':False,'reason':str(error),'entry_authority':False}
        else:
            cohort_id = status.get('forward_cohort_id')
        with self._db() as con:
            row = con.execute('SELECT * FROM fc_protocols WHERE id=?', (cohort_id,)).fetchone()
            if not row:
                return {'accepted': False, 'reason': 'protocol_not_activated', 'entry_authority': False}
            protocol = json.loads(row['protocol_json'])
            seconds = int(protocol['timeframe'])*60
            latest = self._latest(con, row['market'])
            if latest['id'] != cohort_id:
                return {'accepted': False, 'reason': 'protocol_superseded', 'entry_authority': False}
            try:
                if (status.get('exact') is not True or status.get('sources_consistent') is not True
                        or str(status.get('provider_key', status.get('provider', ''))).upper() != protocol['provider']
                        or status.get('source_id') != protocol['source_id']
                        or status.get('recipe_id') != protocol['recipe_id']
                        or _number((status.get('policy') or {}).get('round_trip_cost_bps')) != protocol['cost_bps']):
                    raise ValueError('untrusted_or_changed_context')
                bars = _bars(candles, protocol, now)
                if len(bars) < CONTEXT_BARS or status.get('last_closed_time') != bars[-1]['time']:
                    raise ValueError('insufficient_or_mismatched_history')
                recent = bars[-CONTEXT_BARS:]
                if any(b['time']-a['time'] != seconds for a,b in zip(recent,recent[1:])):
                    raise ValueError('non_contiguous_history')
                origin = bars[-1]['time']+seconds
            except (ValueError, TypeError, KeyError, OverflowError) as error:
                return {'accepted': False, 'reason': str(error), 'entry_authority': False}
            if origin < row['scheduled_start']:
                return {'accepted': False, 'reason': 'before_future_start', 'entry_authority': False}
            if (origin-row['scheduled_start']) % (HORIZON_BARS*seconds):
                return {'accepted': False, 'reason': 'not_scheduled_origin', 'entry_authority': False}
            if now < origin or now >= origin+seconds:
                self._receipt(con, cohort_id, origin, 'late_observation', {'reason':'observation_after_first_future_close'}, now)
                return {'accepted': False, 'reason': 'observation_after_first_future_close', 'entry_authority': False}
            self._capture(con, cohort_id, bars, now)
            origin_id = fingerprint([cohort_id, origin])
            previous = con.execute('SELECT * FROM fc_origins WHERE id=?', (origin_id,)).fetchone()
            reference = recent[-1]
            if previous is None:
                if con.execute('SELECT COUNT(*) FROM fc_origins WHERE cohort_id=?', (cohort_id,)).fetchone()[0] >= MAX_ORIGINS:
                    return {'accepted':False,'reason':'cohort_capacity_reached','entry_authority':False}
                control = _forecast(control_forecast, 'control', protocol, origin, reference['close'])
                con.execute('INSERT INTO fc_origins VALUES(?,?,?,?,?,?,?,?)', (origin_id, cohort_id, origin, now,
                    fingerprint(recent), _json(reference), _json(control), 'observed' if control['available'] else 'control_missing'))
            if self._conflicted(con, cohort_id, origin, seconds):
                return {'accepted': False, 'reason': 'revised_candle_conflict', 'cohort_id':cohort_id,'entry_authority':False}
            if previous is not None:
                reference = json.loads(previous['reference_json'])
            challenger = _forecast(challenger_forecast, 'challenger', protocol, origin, reference['close'])
            if challenger['available']:
                con.execute('INSERT OR IGNORE INTO fc_predictions VALUES(?,?,?,?)', (origin_id, now, _json(challenger), fingerprint(challenger)))
                kind = 'challenger_received'
            else:
                raw_state = challenger_forecast.get('state') if isinstance(challenger_forecast,dict) else None
                kind = raw_state if raw_state in {'pending','running','failed','unavailable','expired'} else 'challenger_missing'
            self._receipt(con, cohort_id, origin, kind, {'reason':challenger.get('reason',kind)}, now)
            return {'accepted':True,'reason':kind,'cohort_id':cohort_id,'origin':origin,'entry_authority':False}

    def advance(self, context, candles, now=None):
        context, now = _context(context), _now(now)
        bars = _bars(candles, context, now)
        seconds = int(context['timeframe'])*60
        with self._db() as con:
            cohorts = [r for r in con.execute('SELECT * FROM fc_protocols ORDER BY rowid')
                       if all(json.loads(r['protocol_json'])[k] == context[k] for k in CONTEXT_FIELDS)]
            added = missed = 0
            for cohort in cohorts:
                key = cohort['id']
                self._capture(con, key, bars, now)
                next_activation = con.execute('SELECT MIN(activated_at) FROM fc_protocols WHERE market=? AND rowid>(SELECT rowid FROM fc_protocols WHERE id=?)', (cohort['market'],key)).fetchone()[0]
                end = min(now, next_activation if next_activation is not None else now+1)
                bytime = {r['time']:r for r in bars}
                for origin in range(cohort['scheduled_start'], int(end)+1, HORIZON_BARS*seconds):
                    if origin >= end and next_activation is not None:
                        break
                    origin_id = fingerprint([key,origin])
                    if (origin+seconds <= now and origin-seconds in bytime
                            and not con.execute('SELECT 1 FROM fc_origins WHERE id=?',(origin_id,)).fetchone()
                            and con.execute('SELECT COUNT(*) FROM fc_origins WHERE cohort_id=?',(key,)).fetchone()[0] < MAX_ORIGINS):
                        reference=bytime[origin-seconds]
                        con.execute('INSERT INTO fc_origins VALUES(?,?,?,?,?,?,?,?)',(origin_id,key,origin,now,'',_json(reference),_json({'available':False,'reason':'missed_observation'}),'missed_observation'))
                        missed += 1
                for origin in con.execute('SELECT * FROM fc_origins WHERE cohort_id=? ORDER BY origin',(key,)).fetchall():
                    if origin['origin']+HORIZON_BARS*seconds > now:
                        continue
                    if con.execute('SELECT 1 FROM fc_outcomes WHERE origin_id=?',(origin['id'],)).fetchone():
                        continue
                    expected=[origin['origin']+i*seconds for i in range(HORIZON_BARS)]
                    stored=con.execute('SELECT time,payload_json FROM fc_bars WHERE cohort_id=? AND time>=? AND time<? ORDER BY time',(key,expected[0],expected[-1]+seconds)).fetchall()
                    if [r['time'] for r in stored] != expected:
                        self._receipt(con,key,origin['origin'],'outcome_missing',{'reason':'missing_future_candles'},now)
                        continue
                    future=[json.loads(r['payload_json']) for r in stored]
                    con.execute('INSERT INTO fc_outcomes VALUES(?,?,?,?)',(origin['id'],now,_json(future[-1]),fingerprint(future)))
                    added += 1
            return {'outcomes_added':added,'missed_origins_recorded':missed,'entry_authority':False}

    def report(self, symbol, frame, source_id=None, *, now=None):
        now = _now(now)
        market=str(symbol).upper()+'|'+str(frame)
        with self._db() as con:
            cohorts=con.execute('SELECT rowid,* FROM fc_protocols WHERE market=? ORDER BY rowid',(market,)).fetchall()
            reports=[]
            for index,cohort in enumerate(cohorts):
                protocol=json.loads(cohort['protocol_json'])
                if source_id is not None and protocol['source_id'] != source_id:
                    continue
                seconds=int(protocol['timeframe'])*60;stride=HORIZON_BARS*seconds
                ended=cohorts[index+1]['activated_at'] if index+1<len(cohorts) else None
                def count(until):
                    bound=min(until,ended-1e-6) if ended is not None else until
                    return max(0,int((bound-cohort['scheduled_start'])//stride)+1)
                scheduled,mature_scheduled=count(now),count(now-stride)
                raw=con.execute('SELECT o.*,p.payload_json AS prediction,p.recorded_at AS prediction_at,u.target_json FROM fc_origins o LEFT JOIN fc_predictions p ON p.origin_id=o.id LEFT JOIN fc_outcomes u ON u.origin_id=o.id WHERE o.cohort_id=? ORDER BY o.origin',(cohort['id'],)).fetchall()
                eligible=[];excluded=0;pending=0;mature_control=mature_challenger=0
                observed=sum(r['initial_reason']!='missed_observation' for r in raw)
                for origin in raw:
                    if origin['origin']+stride>now:
                        pending+=1;continue
                    if self._conflicted(con,cohort['id'],origin['origin'],seconds):
                        excluded+=1;continue
                    control=json.loads(origin['control_json']);challenger=json.loads(origin['prediction']) if origin['prediction'] else {'available':False}
                    mature_control+=bool(control.get('available'));mature_challenger+=bool(challenger.get('available'))
                    if origin['target_json'] is None:
                        continue
                    eligible.append({'origin':origin['origin'],'reference':json.loads(origin['reference_json'])['close'],
                        'target':json.loads(origin['target_json'])['close'],'control':control,'challenger':challenger,
                        'unchanged':{'available':True,'point_price':json.loads(origin['reference_json'])['close']}})
                paired=[r for r in eligible if r['control'].get('available') and r['challenger'].get('available')]
                metrics={role:_series(paired,role,protocol['cost_bps']) for role in ('control','challenger','unchanged')}
                all_metrics={role:_series(eligible,role,protocol['cost_bps'],fallback=True) for role in ('control','challenger','unchanged')}
                coverage=mature_challenger/mature_scheduled if mature_scheduled else None
                complete_labels=len(eligible)+excluded==mature_scheduled and excluded==0
                for series in all_metrics.values():
                    series.update(known_labeled_mae_bps=series['mae_bps'],
                        known_labeled_mean_opportunity_net_bps=series['mean_opportunity_net_bps'],
                        scheduled_opportunities=mature_scheduled,
                        unmeasured_opportunities=mature_scheduled-len(eligible))
                    if not complete_labels:
                        series.update(mae_bps=None,mean_opportunity_net_bps=None,total_proxy_net_bps=None)
                m=metrics['challenger'];c=metrics['control'];b=metrics['unchanged']
                criteria=protocol['criteria']
                tests={'mature_pairs':len(paired)>=criteria['minimum_mature_pairs'],
                    'coverage':coverage is not None and coverage>=criteria['minimum_challenger_coverage'],
                    'mae_control':m['mae_bps'] is not None and m['mae_bps']<=criteria['maximum_mae_ratio_control']*c['mae_bps'],
                    'mae_unchanged':m['mae_bps'] is not None and m['mae_bps']<=criteria['maximum_mae_ratio_unchanged']*b['mae_bps'],
                    'direction':m['direction_hit_rate'] is not None and m['direction_hit_rate']>=criteria['minimum_direction_hit_rate'],
                    'active_proxy_samples':all_metrics['challenger']['active_proxy_samples']>=criteria['minimum_active_proxy_samples'],
                    'mean_opportunity_net':complete_labels and all_metrics['challenger']['mean_opportunity_net_bps'] is not None and all_metrics['challenger']['mean_opportunity_net_bps']>criteria['minimum_mean_opportunity_net_bps']}
                blocks=[]
                for block in range(criteria['chronological_blocks']):
                    subset=paired[len(paired)*block//criteria['chronological_blocks']:len(paired)*(block+1)//criteria['chronological_blocks']]
                    blocks.append({'block':block+1,'samples':len(subset),'challenger':_series(subset,'challenger',protocol['cost_bps']),'control':_series(subset,'control',protocol['cost_bps'])})
                receipts={r['kind']:r['n'] for r in con.execute('SELECT kind,COUNT(*) AS n FROM fc_receipts WHERE cohort_id=? GROUP BY kind',(cohort['id'],))}
                reports.append({**self._public_protocol(cohort),'active':ended is None,'ended_at':ended,
                    'scheduled_origins':scheduled,'mature_scheduled_origins':mature_scheduled,
                    'observed_origins':observed,'recorded_origins':len(raw),
                    'missed_observation_origins':sum(r['initial_reason']=='missed_observation' for r in raw),
                    'pending_maturity':pending,'pending_scheduled_origins':scheduled-mature_scheduled,'mature_pairs':len(paired),
                    'known_qualified_outcomes':len(eligible),'missing_or_unqualified_labels':mature_scheduled-len(eligible),
                    'revised_candle_exclusions':excluded,'missing_control_forecasts':mature_scheduled-mature_control,
                    'missing_challenger_forecasts':mature_scheduled-mature_challenger,'valid_challenger_coverage':coverage,
                    'receipts':receipts,'receipt_counts_are_unique_states_not_poll_count':True,
                    'maximum_receipts_per_origin':MAX_RECEIPTS_PER_ORIGIN,
                    'paired':metrics,'all_opportunities_with_unchanged_fallback':all_metrics,
                    'all_opportunity_label_coverage_complete':complete_labels,'chronological_blocks':blocks,
                    'criteria_checks':tests,'criteria_passed':all(tests.values()),
                    'state':'awaiting_future_evidence' if len(paired)<criteria['minimum_mature_pairs'] else 'criteria_met_for_manual_research_review' if all(tests.values()) else 'criteria_not_met',
                    'profitability_verified':False,'trade_forward_results_merged':False,
                    'brier_score':None,'calibration_assessed':False})
            return {'revision':REVISION,'symbol':str(symbol).upper(),'timeframe':str(frame),'cohorts':reports,
                'entry_authority':False,'automatic_promotion':False,'profitability_verified':False,
                'metric_scope':'six_bar_price_and_costed_fixed_horizon_proxy_not_tp_sl_trades',
                'trade_forward_bridge':'Existing ProspectiveEvaluation measures frozen Entry/SL/TP plan outcomes separately; counts and returns are never merged.',
                'sampling_caveat':'Upward path fractions and sample ranges are uncalibrated; no Brier score or probability calibration is inferred.',
                'block_caveat':'Five chronological blocks describe temporal variation; associations are not causal explanations.'}
