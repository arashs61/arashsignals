"""The same ML policy for live signals and chronological backtests."""

def apply_ml_policy(technical, ml, mode='strict', enabled=True):
    result=dict(technical)
    candidate=technical.get('candidate')
    if not candidate:return result
    candidate=dict(candidate);result['candidate']=candidate
    score=int(candidate.get('score') or 0)
    available=bool(enabled and ml.get('available'))
    if available:
        probability=float(ml.get('probability_long' if candidate.get('side')=='LONG' else 'probability_short',0))
        candidate['score']=max(1,min(100,round(score*.68+probability*100*.32)))
    candidate.update(technical_score=score,ml_used=available,ai_signal=str(ml.get('signal') or 'WAIT'),
                     ai_confidence=float(ml.get('confidence') or 0),ai_regime=str(ml.get('regime') or 'UNKNOWN'),
                     ai_validation=float((ml.get('validation') or {}).get('balanced_accuracy') or 0),ai_payload=ml)
    approved=available and bool(ml.get('approved'))
    aligned=approved and ml.get('signal')==candidate.get('side')
    opposition=approved and ml.get('signal') in {'LONG','SHORT'} and ml.get('signal')!=candidate.get('side')
    if enabled and result.get('ready'):
        if mode=='strict' and not aligned:
            audit = (ml.get('validation') or {}).get('quality_target') or {}
            if not available:
                reason = 'ai_model_unavailable'
            elif not approved and audit.get('supported') is False:
                reason = 'ai_quality_target_unproven'
            elif not approved and (ml.get('gates') or {}).get('validation') is False:
                reason = 'ai_validation_gate'
            elif ml.get('signal') != candidate.get('side'):
                reason = 'ai_direction_disagreement'
            else:
                reason = 'ai_validation_gate'
            result.update(ready=False, reason=reason)
        elif mode!='strict' and opposition:result.update(ready=False,reason='ai_direction_disagreement')
    candidate['setup_reason']=result.get('reason',candidate.get('setup_reason',''))
    return result
