"""Explicit, causal video-inspired experiments. Never imported by live issuance.

The rule below is an operational hypothesis, not a transcription or evidence
of profitability. Parameters are versioned, fixed and reported, not optimized.
"""
import math

STRATEGY_ID = 'sweep_ifvg_v1'
RULES = dict(sweep_lookback=20, gap_lookback=5, sweep_gap_distance=5,
             atr_period=14, stop_atr_buffer=.1, min_gap_atr=.05,
             targets_r=[1., 2., 3.], max_hold_bars=40,
             confirmation='first_close_through_gap_and_reclaim_swept_level')


def analyze(chart, mid=None, high=None, timeframe='30', symbol='', **kwargs):
    """Input must contain only closed candles available at the decision time."""
    if len(chart) < 30:
        return {'ready':False,'reason':'research_insufficient_history','candidate':None}
    n=len(chart)-1
    atr=sum(max(b['high']-b['low'], abs(b['high']-chart[i-1]['close']),
                abs(b['low']-chart[i-1]['close']))
            for i,b in enumerate(chart) if n-13<=i<=n)/14
    if not math.isfinite(atr) or atr<=0:
        return {'ready':False,'reason':'research_invalid_volatility','candidate':None}
    matches=[]
    for side in ('SHORT','LONG'):
        chosen=None
        for g in range(n-1,max(1,n-6),-1):
            older,gap=chart[g-2],chart[g]
            lo,hi=(older['high'],gap['low']) if side=='SHORT' else (gap['high'],older['low'])
            if hi-lo<.05*atr: continue
            # Opposite close confirms inversion once, not on every later bar.
            crossed=(chart[n]['close']<lo if side=='SHORT' else chart[n]['close']>hi)
            earlier=any((b['close']<lo if side=='SHORT' else b['close']>hi) for b in chart[g+1:n])
            if not crossed or earlier: continue
            for j in range(min(n-1,g+5),max(19,g-6),-1):
                prior=chart[j-20:j]
                level=max(b['high'] for b in prior) if side=='SHORT' else min(b['low'] for b in prior)
                swept=(chart[j]['high']>level and chart[n]['close']<level) if side=='SHORT' else (chart[j]['low']<level and chart[n]['close']>level)
                if not swept: continue
                entry=float(chart[n]['close'])
                stop=(max(b['high'] for b in chart[j:n+1])+.1*atr if side=='SHORT'
                      else min(b['low'] for b in chart[j:n+1])-.1*atr)
                risk=abs(entry-stop)
                if risk<=0 or (side=='SHORT' and stop<=entry) or (side=='LONG' and stop>=entry):continue
                direction=-1 if side=='SHORT' else 1
                targets=[entry+direction*risk*r for r in RULES['targets_r']]
                if min(targets)<=0:continue
                chosen=dict(symbol=symbol,timeframe=timeframe,side=side,entry=entry,stop=stop,
                    tp1=targets[0],tp2=targets[1],tp3=targets[2],score=0,regime='RESEARCH',
                    entry_mode='SWEEP_IFVG',max_hold_bars=40,anchored_at=chart[n]['time'],
                    research_evidence={'sweep_time':chart[j]['time'],'gap_time':chart[g]['time'],
                        'gap_low':lo,'gap_high':hi,'swept_level':level,'atr':atr})
                break
            if chosen:break
        if chosen:matches.append(chosen)
    if len(matches)!=1:
        return {'ready':False,'reason':'research_ambiguous_setup' if matches else 'research_no_sweep_ifvg','candidate':None}
    return {'ready':True,'reason':'research_close_confirmed','candidate':matches[0]}
