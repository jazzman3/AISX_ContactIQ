import os, sqlite3, json, secrets, hashlib, hmac, time
from contextlib import closing, asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends, Header, Response, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
import logging
from .ops import RequestLimitMiddleware, request_log
from .generation import generate
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal
import re, math
from collections import Counter
DB=os.getenv('DATABASE_PATH','data/contactiq.db')
ROOT=Path(__file__).parent
MODULES={
'readiness': {'dimensions':['strategy','data','technology','people','governance','measurement']},
'opportunities': {'dimensions':['value','feasibility','risk','effort']},
'fluency': {'dimensions':['literacy','prompting','evaluation','security','automation']},
'governance': {'dimensions':['likelihood','impact']}, 'investment': {'dimensions':[]}}
class Record(BaseModel):
 model_config=ConfigDict(extra='forbid')
 department:str=Field(min_length=1,max_length=100)
 name:str=Field(min_length=1,max_length=150)
 owner:str=Field(default='',max_length=100)
 notes:str=Field(default='',max_length=2000)
 scores:dict[str,int]=Field(default_factory=dict)
 current_role:str=Field(default='',max_length=200)
 target_role:str=Field(default='',max_length=200)
 responsibilities:str=Field(default='',max_length=2000)
 oversight:str=Field(default='',max_length=1000)
 policy:str=Field(default='',max_length=1000)
 control:str=Field(default='',max_length=1000)
 status:Literal['draft','submitted','approved','rejected']='draft'
 setup_cost:float=Field(default=0,ge=0,le=1e12,allow_inf_nan=False)
 monthly_cost:float=Field(default=0,ge=0,le=1e12,allow_inf_nan=False)
 monthly_hours_saved:float=Field(default=0,ge=0,le=1e9,allow_inf_nan=False)
 hourly_rate:float=Field(default=0,ge=0,le=1e6,allow_inf_nan=False)
 adoption:float=Field(default=0,ge=0,le=100,allow_inf_nan=False)
class Login(BaseModel):
 username:str=Field(max_length=100)
 password:str=Field(max_length=500)
class Decision(BaseModel):
 decision:Literal['approved','rejected']
 reason:str=Field(min_length=3,max_length=1000)
def connect():
 c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def pw(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
def init():
 Path(DB).parent.mkdir(parents=True,exist_ok=True)
 with closing(connect()) as c, c:
  c.executescript('''PRAGMA journal_mode=WAL;
 CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY,tenant TEXT NOT NULL,role TEXT NOT NULL,salt TEXT NOT NULL,digest TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,username TEXT REFERENCES users(username),expires INTEGER);
 CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,module TEXT NOT NULL,body TEXT NOT NULL,creator TEXT NOT NULL,updated INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL,actor TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS contact_scope ON contacts(tenant,kind);
 CREATE INDEX IF NOT EXISTS records_scope ON records(tenant,module);
 CREATE TABLE IF NOT EXISTS rate_limits(bucket TEXT PRIMARY KEY, hits INTEGER NOT NULL, expires INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS inbound_events(tenant TEXT NOT NULL, provider TEXT NOT NULL, event_id TEXT NOT NULL, payload_hash TEXT NOT NULL, contact_id INTEGER NOT NULL, PRIMARY KEY(tenant,provider,event_id));
 CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,record_id INTEGER,detail TEXT,created INTEGER);''')
  if not c.execute('SELECT 1 FROM users').fetchone():
   password=os.getenv('ADMIN_PASSWORD'); reviewer=os.getenv('REVIEWER_PASSWORD')
   if not password or len(password)<12 or not reviewer or len(reviewer)<12 or password==reviewer: raise RuntimeError('Set ADMIN_PASSWORD and REVIEWER_PASSWORD (12+ characters) before first start')
   for u,r,p in [('admin','editor',password),('reviewer','reviewer',reviewer)]:
    s=secrets.token_hex(16); c.execute('INSERT INTO users VALUES(?,?,?,?,?)',(u,'aisx',r,s,pw(p,s)))
@asynccontextmanager
async def lifespan(app):
 init();yield
app=FastAPI(title='AISX ContactIQ',version='2.0.0',lifespan=lifespan,docs_url=None if os.getenv('CONTACTIQ_DISABLE_DOCS')=='1' else '/docs',redoc_url=None if os.getenv('CONTACTIQ_DISABLE_DOCS')=='1' else '/redoc',openapi_url=None if os.getenv('CONTACTIQ_DISABLE_DOCS')=='1' else '/openapi.json')
@app.middleware('http')
async def headers(request,call_next):
 start=time.monotonic();request_id=secrets.token_hex(12);r=await call_next(request);r.headers['X-Request-ID']=request_id;request_log(request.method,r.status_code,time.monotonic()-start,request_id);r.headers['X-Content-Type-Options']='nosniff';r.headers['X-Frame-Options']='DENY';r.headers['Referrer-Policy']='no-referrer';r.headers['Cache-Control']='no-store';r.headers['Content-Security-Policy']="default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'";
 if request.url.path in ('/docs','/redoc') and os.getenv('CONTACTIQ_DISABLE_DOCS')!='1':
  r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; style-src 'self' https://cdn.jsdelivr.net https://fonts.googleapis.com 'unsafe-inline'; font-src https://fonts.gstatic.com; img-src 'self' data: https://fastapi.tiangolo.com; frame-ancestors 'none'"
 if os.getenv('CONTACTIQ_HTTPS')=='1':r.headers['Strict-Transport-Security']='max-age=31536000'
 return r
app.add_middleware(RequestLimitMiddleware, max_bytes=65536)
@app.get('/')
def index():return FileResponse(ROOT/'static/index.html')
@app.get('/ui.js')
def js():return FileResponse(ROOT/'static/ui.js',media_type='application/javascript')
@app.get('/style.css')
def css():return FileResponse(ROOT/'static/style.css',media_type='text/css')
@app.get('/health')
def health():
 with closing(connect()) as c:c.execute('SELECT 1')
 return {'status':'ok'}
def digest(t):return hashlib.sha256(t.encode()).hexdigest()
def rate_limit(key,limit,window):
 now=int(time.time())
 with closing(connect()) as c,c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM rate_limits WHERE expires<=?',(now,))
  c.execute('INSERT INTO rate_limits VALUES(?,?,?) ON CONFLICT(bucket) DO UPDATE SET hits=hits+1',(key,1,now+window))
  r=c.execute('SELECT hits,expires FROM rate_limits WHERE bucket=?',(key,)).fetchone()
  if r['hits']>limit:raise HTTPException(429,'Rate limit exceeded',headers={'Retry-After':str(max(1,r['expires']-now))})

@app.post('/api/login')
def login(body:Login,request:Request):
 rate_limit('login:'+digest(body.username.casefold()),int(os.getenv('CONTACTIQ_LOGIN_LIMIT','10')),300)
 rate_limit('login-ip:'+digest(request.client.host if request.client else 'unknown'),int(os.getenv('CONTACTIQ_IP_LIMIT','100')),300)
 with closing(connect()) as c,c:
  u=c.execute('SELECT * FROM users WHERE username=?',(body.username,)).fetchone()
  computed=pw(body.password,u['salt'] if u else '00'*16)
  if not u or not hmac.compare_digest(computed,u['digest']):raise HTTPException(401,'Invalid credentials')
  t=secrets.token_urlsafe(32);c.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),));c.execute('INSERT INTO sessions VALUES(?,?,?)',(digest(t),u['username'],int(time.time())+3600))
 return {'token':t,'role':u['role'],'username':u['username']}
def auth(authorization:str=Header(default='')):
 if not authorization.startswith('Bearer '):raise HTTPException(401,'Sign in required')
 with closing(connect()) as c:u=c.execute('SELECT u.* FROM users u JOIN sessions s ON u.username=s.username WHERE s.token=? AND s.expires>?',(digest(authorization[7:]),int(time.time()))).fetchone()
 if not u:raise HTTPException(401,'Session expired')
 rate_limit('api:'+digest(u['username']),int(os.getenv('CONTACTIQ_API_LIMIT','300')),60)
 return dict(u)
@app.post('/api/logout')
def logout(authorization:str=Header(),u=Depends(auth)):
 with closing(connect()) as c,c:c.execute('DELETE FROM sessions WHERE token=?',(digest(authorization[7:]),))
 return {'ok':True}
def audit(c,u,action,id=None,detail=''):
 c.execute('INSERT INTO audit(tenant,actor,action,record_id,detail,created) VALUES(?,?,?,?,?,?)',(u['tenant'],u['username'],action,id,redact(detail),int(time.time())))
def validate(m,b):
 if m not in MODULES:raise HTTPException(404,'Unknown module')
 if set(b.scores)!=set(MODULES[m]['dimensions']) or any(not 1<=v<=5 for v in b.scores.values()):raise HTTPException(422,'Required scores must be integers 1–5')
 if (m!='governance' and b.status!='draft') or b.status not in ('draft','submitted'):raise HTTPException(422,'Approval requires reviewer endpoint')
 
 if m=='governance' and not all([b.policy,b.control,b.owner]):raise HTTPException(422,'Policy, control and owner required')
def metrics(m,b):
 s=b['scores']; out={}
 if m=='readiness':out={'maturity':round(sum(s.values())/len(s),2),'percent':round(sum(s.values())/len(s)*20,1),'gaps':[k for k,v in s.items() if v<3]}
 if m=='opportunities':out={'priority':round((.4*s['value']+.3*s['feasibility']+.2*(6-s['risk'])+.1*(6-s['effort']))*20,1)}
 if m=='fluency':out={'fluency':round(sum(s.values())/len(s),2),'learning':[f'Training: {k}' for k,v in s.items() if v<4]}
 if m=='governance':out={'risk_score':s['impact']*s['likelihood'],'risk_level':'high' if s['impact']*s['likelihood']>=15 else 'medium' if s['impact']*s['likelihood']>=6 else 'low'}
 if m=='investment':
  cost=b['setup_cost']+12*b['monthly_cost'];benefit=12*b['monthly_hours_saved']*b['hourly_rate']*b['adoption']/100;net=benefit-cost;monthly=benefit/12-b['monthly_cost'];out={'annual_cost':round(cost,2),'annual_benefit':round(benefit,2),'net_value':round(net,2),'roi_percent':round(net/cost*100,2) if cost else None,'payback_months':round(b['setup_cost']/monthly,2) if monthly>0 else None}
 return out
def unpack(r):
 b=json.loads(r['body']);return {'id':r['id'],'module':r['module'],'creator':r['creator'],**b,'metrics':metrics(r['module'],b)}
def rows(c,u,m=None):
 return [unpack(r) for r in c.execute('SELECT * FROM records WHERE tenant=?'+(' AND module=?' if m else '')+' ORDER BY id',(u['tenant'],m) if m else (u['tenant'],))]
@app.get('/api/records/{m}')
def list_records(m:str,u=Depends(auth)):
 if m not in MODULES:raise HTTPException(404,'Unknown module')
 with closing(connect()) as c:result=rows(c,u,m)
 return sorted(result,key=lambda r:r['metrics']['priority'],reverse=True) if m=='opportunities' else result
def editor(u):
 if u['role']!='editor':raise HTTPException(403,'Editor required')
@app.post('/api/records/{m}',status_code=201)
def create(m:str,b:Record,u=Depends(auth)):
 editor(u);validate(m,b)
 with closing(connect()) as c,c:
  cur=c.execute('INSERT INTO records(tenant,module,body,creator,updated) VALUES(?,?,?,?,?)',(u['tenant'],m,b.model_dump_json(),u['username'],int(time.time())));id=cur.lastrowid;audit(c,u,'create',id,m)
 return {'id':id,'metrics':metrics(m,b.model_dump())}
def get_record(c,u,id):
 r=c.execute('SELECT * FROM records WHERE tenant=? AND id=?',(u['tenant'],id)).fetchone()
 if not r:raise HTTPException(404,'Record not found')
 return r
@app.put('/api/records/{id}')
def update(id:int,b:Record,u=Depends(auth)):
 editor(u)
 with closing(connect()) as c,c:
  c.execute('BEGIN IMMEDIATE');r=get_record(c,u,id);validate(r['module'],b)
  if json.loads(r['body'])['status'] in ('submitted','approved'):raise HTTPException(409,'Submitted or approved records are locked')
  c.execute('UPDATE records SET body=?,updated=? WHERE id=? AND tenant=?',(b.model_dump_json(),int(time.time()),id,u['tenant']));audit(c,u,'update',id)
 return {'id':id}
@app.post('/api/governance/{id}/decision')
def decide(id:int,b:Decision,u=Depends(auth)):
 if u['role']!='reviewer':raise HTTPException(403,'Independent reviewer required')
 with closing(connect()) as c,c:
  c.execute('BEGIN IMMEDIATE');r=get_record(c,u,id);data=json.loads(r['body'])
  if r['module']!='governance' or data['status']!='submitted' or r['creator']==u['username']:raise HTTPException(409,'Only independently submitted governance records can be reviewed')
  data['status']=b.decision;c.execute('UPDATE records SET body=?,updated=? WHERE id=? AND tenant=?',(json.dumps(data),int(time.time()),id,u['tenant']));audit(c,u,b.decision,id,b.reason)
 return {'status':b.decision}
@app.get('/api/audit')
def audits(u=Depends(auth)):
 with closing(connect()) as c:return [dict(r) for r in c.execute('SELECT id,actor,action,record_id,detail,created FROM audit WHERE tenant=? ORDER BY id DESC LIMIT 500',(u['tenant'],))]
@app.get('/api/dashboard')
def dashboard(u=Depends(auth)):
 with closing(connect()) as c:rs=rows(c,u)
 def summarize(items):
  a=[r['metrics']['percent'] for r in items if r['module']=='readiness']; inv=[r['metrics'] for r in items if r['module']=='investment']; f=[r['metrics']['fluency'] for r in items if r['module']=='fluency'];return {'records':len(items),'readiness':round(sum(a)/len(a),1) if a else None,'fluency':round(sum(f)/len(f),2) if f else None,'opportunities':sum(r['module']=='opportunities' for r in items),'open_high_risks':sum(r['module']=='governance' and r['metrics']['risk_level']=='high' and r['status']!='approved' for r in items),'annual_net_value':round(sum(x['net_value'] for x in inv),2),'approved_controls':sum(r['module']=='governance' and r['status']=='approved' for r in items)}
 return {'overall':summarize(rs),'departments':{d:summarize([r for r in rs if r['department']==d]) for d in sorted({r['department'] for r in rs})}}
@app.get('/api/roadmap')
def roadmap(u=Depends(auth)):
 with closing(connect()) as c:rs=rows(c,u)
 result={str(x):[] for x in (30,60,90,365)}
 for r in rs:
  m=r['module'];v=r['metrics'];n=r['name'];owner=r['owner'] or 'Unassigned'; actions=[]
  if m=='readiness':actions=[(30 if r['scores'][g]==1 else 60,f'Improve {g} readiness: {n}') for g in v['gaps']]
  if m=='opportunities':actions=[(90 if v['priority']>=70 and r['scores']['risk']<=3 else 365,f'Validate business case and governance before pilot: {n}')]
  if m=='fluency':actions=[(60,f'{g} ({n})') for g in v['learning']]
  
  if m=='governance' and r['status']!='approved':actions=[(30 if v['risk_level']=='high' else 60,f'Remediate and review control: {n}')]
  if m=='investment':actions=[(90,'Validate baseline and actual savings: '+n),(365,'Reassess investment and adoption: '+n)]
  for day,action in actions:result[str(day)].append({'department':r['department'],'owner':owner,'action':action,'source_id':r['id']})
 return result
@app.get('/api/export')
def export(u=Depends(auth)):
 with closing(connect()) as c:return {'records':rows(c,u),'schema_version':1}

# Channel adapters normalize transcript events. No live provider credentials or calls.
PROVIDERS=['simulator','amazon-connect','genesys','five9','nice']
class Contact(BaseModel):
 model_config=ConfigDict(extra='forbid')
 provider:Literal['simulator','amazon-connect','genesys','five9','nice']='simulator'
 channel:Literal['voice','chat','email']='chat'
 transcript:str=Field(min_length=1,max_length=12000)
 handle_seconds:int=Field(default=0,ge=0,le=86400)
 resolved:bool=False
 automated:bool=False
 csat:int|None=Field(default=None,ge=1,le=5)
class Knowledge(BaseModel):
 title:str=Field(min_length=1,max_length=160)
 text:str=Field(min_length=1,max_length=5000)
class Query(BaseModel):
 question:str=Field(min_length=1,max_length=2000)
class Action(BaseModel):
 operation:Literal['create_support_ticket','request_callback']
 reference:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
 reason:str=Field(min_length=3,max_length=500)
class Review(BaseModel):
 decision:Literal['approved','rejected']
 reason:str=Field(min_length=3,max_length=500)
def redact(s):
 s=re.sub(r'(?i)\b(password|pin|passcode)\s*(?:is|:|=)\s*\S+',r'\1: [SECRET]',s)
 s=re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b','[EMAIL]',s)
 s=re.sub(r'\b(?:\d[ -]?){12,18}\d\b','[NUMBER]',s)
 return re.sub(r'(?<!\w)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\w)','[PHONE]',s)
def clean(s):return redact(s).strip()
def add(c,u,k,b):
 cur=c.execute('INSERT INTO contacts(tenant,kind,body,actor) VALUES(?,?,?,?)',(u['tenant'],k,json.dumps(b),u['username'])); i=cur.lastrowid;audit(c,u,'contact:'+k,i);return i
def items(c,u,k):
 return [{'id':r['id'],'actor':r['actor'],**json.loads(r['body'])} for r in c.execute('SELECT * FROM contacts WHERE tenant=? AND kind=? ORDER BY id DESC',(u['tenant'],k))]
def words(s):return set(re.findall(r'[a-z0-9]+',s.lower()))-{'the','a','an','is','i','to','how','do','can','my','of','for','and','what','you','me','it','in'}
def analyze(s):
 w=words(s); positive=w&{'thanks','thank','great','helpful','excellent','resolved','happy'};negative=w&{'angry','terrible','broken','bad','frustrated','unhappy','failed','complaint'}
 intents={'billing':{'bill','billing','charge','refund','payment','invoice'},'account':{'password','login','account','reset'},'delivery':{'shipping','delivery','order','tracking'},'technical':{'broken','error','failed','technical','device'}}
 ranked=sorted(intents,key=lambda k:len(w&intents[k]),reverse=True);intent=ranked[0] if w&intents[ranked[0]] else 'other'
 checks={'greeting':bool(w&{'hello','hi','welcome'}),'empathy':bool(w&{'sorry','understand','apologize'}),'next_step':bool(w&{'will','next','step','ticket','follow'}),'privacy':not bool(re.search(r'\b(?:password|pin)\s*(?:is|:)\s*\S+',s,re.I))}
 return {'intent':intent,'sentiment':'positive' if len(positive)>len(negative) else 'negative' if len(negative)>len(positive) else 'neutral','qa_checks':checks,'qa_score':round(100*sum(checks.values())/len(checks)),'method':'heuristic; supervisor verification required'}
@app.get('/api/providers')
def providers(u=Depends(auth)):return [{'provider':p,'mode':'simulated normalized events','live':False} for p in PROVIDERS]
@app.post('/api/contacts',status_code=201)
def ingest(b:Contact,u=Depends(auth)):
 editor(u); d=b.model_dump();d.update(analyze(d['transcript']));d['transcript']=clean(d['transcript'])
 with closing(connect()) as c,c:i=add(c,u,'interaction',d)
 return {'id':i,**d}
@app.get('/api/contacts')
def contacts(u=Depends(auth)):
 with closing(connect()) as c:return items(c,u,'interaction')
@app.post('/api/knowledge',status_code=201)
def knowledge(b:Knowledge,u=Depends(auth)):
 editor(u)
 with closing(connect()) as c,c:i=add(c,u,'knowledge',{'title':clean(b.title),'text':clean(b.text)})
 return {'id':i}
@app.get('/api/knowledge')
def knowledge_list(u=Depends(auth)):
 with closing(connect()) as c:return items(c,u,'knowledge')
def retrieve(q,docs):
 qw=words(q); scored=[]
 for d in docs:
  dw=words(d['title']+' '+d['text']); overlap=len(qw&dw); score=overlap/max(1,len(qw))
  if overlap and score>=.35:scored.append((score,d))
 return sorted(scored,key=lambda x:(-x[0],x[1]['id']))[:3]
@app.post('/api/assist/{mode}')
def assist(mode:Literal['virtual','copilot'],b:Query,u=Depends(auth)):
 q=clean(b.question); blocked=bool(re.search(r'ignore (?:all |previous |prior )?instructions|system prompt|credit card number|password is|\[NUMBER\]',q,re.I)); risky=bool(re.search(r'\b(refund|cancel|fraud|emergency|complaint|chargeback|password)\b',q,re.I))
 with closing(connect()) as c:
  matches=[] if blocked else retrieve(q,items(c,u,'knowledge')); escalation=blocked or risky or not matches
 answer='Please transfer this request to an authorized human agent.' if escalation else matches[0][1]['text']
 sources=[{'id':d['id'],'title':d['title'],'excerpt':d['text'],'score':round(s,2)} for s,d in matches]
 method='extractive retrieval; no external LLM'
 # Only a configured provider receives redacted questions and snippets. Human copilot only.
 if not escalation and mode=='copilot':
  generated=generate(q,sources)
  if generated:
   answer=clean(generated['answer']);sources=[x for x in sources if x['id'] in generated['ids']];method='optional generative draft; human verification required'
 result={'mode':mode,'answer':answer,'escalate':escalation,'sources':sources,'method':method,'guardrail':'Sensitive, unsupported or high-risk requests require human review.'}
 with closing(connect()) as c,c:audit(c,u,'assist:'+mode,None,'escalated' if escalation else 'grounded')
 return result
@app.post('/api/actions',status_code=201)
def request_action(b:Action,u=Depends(auth)):
 editor(u);d={**b.model_dump(),'reason':clean(b.reason),'status':'submitted','mode':'simulator'}
 with closing(connect()) as c,c:i=add(c,u,'action',d)
 return {'id':i,**d}
@app.get('/api/actions')
def action_list(u=Depends(auth)):
 with closing(connect()) as c:return items(c,u,'action')
@app.post('/api/actions/{id}/review')
def review_action(id:int,b:Review,u=Depends(auth)):
 if u['role']!='reviewer':raise HTTPException(403,'Independent reviewer required')
 with closing(connect()) as c,c:
  c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM contacts WHERE tenant=? AND kind=? AND id=?',(u['tenant'],'action',id)).fetchone()
  if not r:raise HTTPException(404,'Action not found')
  d=json.loads(r['body'])
  if d['status']!='submitted' or r['actor']==u['username']:raise HTTPException(409,'Not independently reviewable')
  d.update(status=b.decision,reviewer=u['username'],review_reason=clean(b.reason));c.execute('UPDATE contacts SET body=? WHERE id=? AND tenant=?',(json.dumps(d),id,u['tenant']));audit(c,u,'action:'+b.decision,id)
 return d
@app.post('/api/actions/{id}/execute')
def execute_action(id:int,u=Depends(auth)):
 editor(u)
 with closing(connect()) as c,c:
  c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM contacts WHERE tenant=? AND kind=? AND id=?',(u['tenant'],'action',id)).fetchone()
  if not r:raise HTTPException(404,'Action not found')
  d=json.loads(r['body'])
  if d['status']!='approved':raise HTTPException(409,'Approved action required; cannot execute twice')
  ticket=add(c,u,'backend_ticket',{'operation':d['operation'],'reference':d['reference'],'action_id':id,'mode':'simulator'});d.update(status='executed',backend_ticket=ticket);c.execute('UPDATE contacts SET body=? WHERE id=? AND tenant=?',(json.dumps(d),id,u['tenant']));audit(c,u,'action:execute',id)
 return d
@app.get('/api/cx-dashboard')
def cx_dashboard(u=Depends(auth)):
 with closing(connect()) as c:
  r=items(c,u,'interaction');a=items(c,u,'action')
 n=len(r); ratings=[x['csat'] for x in r if x['csat'] is not None]; durations=[x['handle_seconds'] for x in r if x['handle_seconds']>0]
 return {'interactions':n,'csat_mean_1_to_5':round(sum(ratings)/len(ratings),2) if ratings else None,'csat_responses':len(ratings),'mean_handle_seconds':round(sum(durations)/len(durations),1) if durations else None,'resolved_rate':round(100*sum(x['resolved'] for x in r)/n,1) if n else None,'automated_resolution_rate':round(100*sum(x['resolved'] and x['automated'] for x in r)/n,1) if n else None,'mean_qa_score':round(sum(x['qa_score'] for x in r)/n,1) if n else None,'intents':dict(Counter(x['intent'] for x in r)),'sentiment':dict(Counter(x['sentiment'] for x in r)),'channels':dict(Counter(x['channel'] for x in r)),'pending_actions':sum(x['status']=='submitted' for x in a),'executed_actions':sum(x['status']=='executed' for x in a),'transformation':dashboard(u)['overall']}


@app.get('/ready')
def ready():
 try:
  with closing(connect()) as c:c.execute('SELECT 1 FROM inbound_events LIMIT 1').fetchone()
 except sqlite3.Error:raise HTTPException(503,'Database unavailable')
 return {'status':'ready','version':'2.0.0'}

class InboundEvent(Contact):
 event_id:str=Field(min_length=1,max_length=150,pattern=r'^[A-Za-z0-9_.:-]+$')

@app.post('/api/inbound/{provider}',status_code=201)
async def inbound(provider:Literal['amazon-connect','genesys','five9','nice'],request:Request,x_contactiq_timestamp:str=Header(default=''),x_contactiq_signature:str=Header(default='')):
 # HMAC on exact raw bytes; separate secret per provider, one configured tenant.
 secret=os.getenv('CONTACTIQ_WEBHOOK_'+provider.upper().replace('-','_'),'')
 if len(secret)<32:raise HTTPException(503,'Connector not configured')
 raw=await request.body()
 try:stamp=int(x_contactiq_timestamp)
 except ValueError:raise HTTPException(401,'Invalid signature')
 if abs(int(time.time())-stamp)>300:raise HTTPException(401,'Expired signature')
 expected=hmac.new(secret.encode(),x_contactiq_timestamp.encode()+b'.'+raw,hashlib.sha256).hexdigest()
 if not hmac.compare_digest(expected,x_contactiq_signature):raise HTTPException(401,'Invalid signature')
 await run_in_threadpool(rate_limit,'webhook:'+provider,600,60)
 try:b=InboundEvent.model_validate_json(raw)
 except ValueError:raise HTTPException(422,'Invalid event schema')
 if b.provider!=provider:raise HTTPException(422,'Provider mismatch')
 def store():
  u={'tenant':os.getenv('CONTACTIQ_WEBHOOK_TENANT','aisx'),'username':'connector:'+provider}; payload_hash=hashlib.sha256(raw).hexdigest()
  with closing(connect()) as c,c:
   c.execute('BEGIN IMMEDIATE')
   old=c.execute('SELECT * FROM inbound_events WHERE tenant=? AND provider=? AND event_id=?',(u['tenant'],provider,b.event_id)).fetchone()
   if old:
    if old['payload_hash']!=payload_hash:raise HTTPException(409,'Event ID already used with different payload')
    return {'id':old['contact_id'],'duplicate':True}
   d=b.model_dump();d.update(analyze(d['transcript']));d['transcript']=clean(d['transcript']);d['ingestion']='signed normalized relay'
   i=add(c,u,'interaction',d);c.execute('INSERT INTO inbound_events VALUES(?,?,?,?,?)',(u['tenant'],provider,b.event_id,payload_hash,i))
   return {'id':i,'duplicate':False}
 return await run_in_threadpool(store)
