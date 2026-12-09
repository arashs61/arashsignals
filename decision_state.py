"""One server-owned entry verdict; UI translates it and adds account checks."""
from trade_tracker import parse_utc_timestamp
from entry_validation import approved_entry_model

def decision_snapshot(signal, tracking, engine, now, seconds):
    signal, tracking, engine = signal or {}, tracking or {}, engine or {}
    ml, candidate = engine.get('ml') or {}, engine.get('candidate') or {}
    issued = bool(signal.get('id') and signal.get('signal_source') in {'server_native','tradingview_webhook'})
    state = tracking.get('status') or ('PENDING_ENTRY' if issued else 'NO_SIGNAL')
    closed = int(engine.get('last_closed_time') or 0)
    deadline = parse_utc_timestamp(signal.get('expires_at'))
    fresh = closed > 0 and closed + seconds <= now < closed + seconds * 2
    trade_approved=approved_entry_model(engine,signal)
    direction_approved=bool(ml.get('available') and ml.get('approved') and (ml.get('gates') or {}).get('validation')
        and ml.get('last_candle_time')==closed and ml.get('signal')==signal.get('side')==candidate.get('side'))
    model_approved=trade_approved if (engine.get('entry_model') or {}).get('basis')=='trade_outcome' else direction_approved
    approved = bool(issued and state == 'PENDING_ENTRY' and signal.get('status') in {'active','ready'}
        and deadline > now and fresh and engine.get('exact') and engine.get('state')=='ready'
        and model_approved
        and candidate.get('signal_time')==signal.get('signal_time'))
    return {'signal_id':signal.get('id'), 'signal_side':signal.get('side'),
            'signal_time':signal.get('signal_time'), 'entry_deadline':deadline,
            'record_state':state, 'closed_at':tracking.get('closed_at'),
            'new_entry_allowed':approved, 'analysis_fresh':fresh,
            'analysis_candle':closed, 'analysis_reason':engine.get('reason','analysis_queued'),
            'current_model_side':ml.get('signal') if ml.get('approved') else None,
            'policy_id':signal.get('policy_id'), 'evaluated_at':now}
