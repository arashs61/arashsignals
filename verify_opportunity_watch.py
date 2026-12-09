from types import SimpleNamespace
import json,sqlite3,tempfile
from pathlib import Path
import opportunity_watch as m
t=1796296500
symbol="BINANCE:ETHUSDT"
def sample(side="LONG"):
    pair={"LONG":(95.,110.),"SHORT":(105.,90.)}[side]
    return {"state":"no_setup","exact":True,"sources_consistent":True,"confirmation_history_complete":True,
    "last_closed_time":t-310,"technical_ready":True,"reason":"ai_direction_disagreement",
    "paper_geometry":{"allowed":True},"entry_freshness":{"expired":False},
    "news":{"state":"clear","allow_entry":True,"checked_at":t-1},
    "ml":{"available":True,"forecast_skill_supported":True,"signal":"SHORT" if side=="LONG" else "LONG",
    "probability_long":.44 if side=="LONG" else .48,"probability_short":.48 if side=="LONG" else .44},
    "candidate":{"symbol":symbol,"timeframe":"5","side":side,"entry":100.,"stop":pair[0],"tp1":pair[1]}}
def project(s,checked=t-2):
    return m.project(symbol,"5",checked,s,t)
for side in ("LONG","SHORT"):
    v=project(sample(side)); assert v["side"]==side and v["balanced"]["margin_pct"]==4 and not v["entry_allowed"] and not v["balanced"]["entry_allowed"]
s=sample();s["ml"]["probability_short"]=.8;assert project(s)["balanced"] is None
s=sample();s["news"]["allow_entry"]=False;assert project(s)["balanced"] is None
s=sample();s["paper_geometry"]["allowed"]=False;assert project(s)["balanced"] is None
s=sample();s["reason"]="early_level_not_reached";assert project(s)["balanced"] is None
s=sample();s["exact"]=False; assert project(s) is None
s=sample();s["candidate"]["stop"]=100.; assert project(s) is None
assert project(sample(),t-151) is None
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"db.sqlite"
    with sqlite3.connect(p) as c:
        c.executescript("create table analysis_snapshots(symbol,timeframe,checked_at,status_json,context_key);create table signals(symbol,signal_source,status,expires_at,created_at);")
        c.execute("insert into analysis_snapshots values(?,?,?,?,?)",(symbol,"5",t-2,json.dumps(sample()),"abc"))
        c.execute("insert into signals values(?,?,?, ?,datetime(?,'unixepoch'))",(symbol,"server_shadow","active",t+50,t-2))
    board=SimpleNamespace(payload=lambda *a,**kw:{"frames":[{"engine_entry_approved":True,"timeframe":"5","entry_deadline":t+5,"plan":{"side":"LONG"}}]})
    core=SimpleNamespace(DB_PATH=p,recommendation_context=lambda:"abc",market_decision_board=board)
    r=m.payload(core,1,t); assert r["confirmed"]==[] and r["watch_count"]==1 and r["balanced_count"]==1 and r["paper_8d"]==1
    with sqlite3.connect(p) as c:c.execute("insert into signals values(?,?,?, ?, datetime(?,'unixepoch'))",(symbol,"server_native","active",t+50,t-2))
    r=m.payload(core,1,t); assert len(r["confirmed"])==1 and r["watch_count"]==0 and r["confirmed_8d"]==1
print("WATCH_RULES_AND_DATA_ISOLATION_OK")
import app
from wsgiref.util import setup_testing_defaults
def request(path):
    env={};setup_testing_defaults(env);env["PATH_INFO"]=path
    res=[]
    out=b"".join(app.app(env,lambda status,headers:res.append((status,headers))))
    return res[0],out
app.current_user=lambda environ:None
assert request("/opportunities")[0][0].startswith("302")
assert request("/api/opportunities")[0][0].startswith("401")
app.current_user=lambda environ:{"id":123,"role":"admin"}
app.opportunity_watch.payload=lambda *_:{"watch":[],"confirmed":[]}
assert request("/opportunities")[0][0].startswith("200")
assert json.loads(request("/api/opportunities")[1])["watch"]==[]
assert b'/opportunities' in request("/dashboard")[1]
assert request("/static/opportunity-watch-v1.js")[0][0].startswith("200")
print("WSGI_LOGIN_ROUTES_AND_ASSETS_OK")