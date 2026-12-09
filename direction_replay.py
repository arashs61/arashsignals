"""Hard-bounded, isolated numerical inference for causal research comparisons."""
import json
import os
from pathlib import Path
import subprocess
import sys


class ReplayFitError(Exception):
    pass


def isolated_prediction(candles, timeframe, symbol, cost, *, timeout=8):
    # Do not copy application credentials, provider URLs or private settings to
    # a diagnostic fit. This process has no network or application imports.
    allowed={'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','LANG','LC_ALL'}
    env={key:value for key,value in os.environ.items() if key.upper() in allowed}
    env.update(PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',
               OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    request=json.dumps({'candles':candles,'timeframe':timeframe,'symbol':symbol,'cost':cost},allow_nan=False)
    proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve())],stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',env=env)
    try:
        output,_=proc.communicate(request,timeout=max(.001,float(timeout)))
    except subprocess.TimeoutExpired:
        proc.kill();proc.communicate()
        raise ReplayFitError('direction_fit_timeout') from None
    except BaseException:
        proc.kill();proc.communicate()
        raise
    if proc.returncode or len(output.encode())>131072:
        raise ReplayFitError('direction_fit_failed')
    try:
        value=json.loads(output)
        if not isinstance(value,dict):raise ValueError()
        return value
    except (ValueError,TypeError):
        raise ReplayFitError('direction_fit_response_invalid') from None


def _worker():
    import socket
    def denied(*args,**kwargs):raise OSError('research_network_disabled')
    socket.create_connection=denied
    socket.socket.connect=denied
    socket.socket.connect_ex=denied
    socket.getaddrinfo=denied
    value=json.loads(sys.stdin.read(2_000_001))
    from ml_engine import analyze_market_ai
    result=analyze_market_ai(value['candles'],value['timeframe'],value['symbol'],round_trip_cost_bps=value['cost'])
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':_worker()
