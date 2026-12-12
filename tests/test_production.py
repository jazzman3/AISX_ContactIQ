import os,time,json,hmac,hashlib,sqlite3
import pytest
from fastapi.testclient import TestClient
from app import main
@pytest.fixture
def client(tmp_path,monkeypatch):
 monkeypatch.setattr(main,'DB',str(tmp_path/'db.sqlite'));monkeypatch.setenv('ADMIN_PASSWORD','test-admin-long-123');monkeypatch.setenv('REVIEWER_PASSWORD','test-reviewer-long-456');monkeypatch.setenv('CONTACTIQ_WEBHOOK_AMAZON_CONNECT','s'*40)
 with TestClient(main.app) as c:yield c

def sign(b,stamp=None):
 raw=json.dumps(b).encode();stamp=str(stamp or int(time.time()));return raw,{'Content-Type':'application/json','X-ContactIQ-Timestamp':stamp,'X-ContactIQ-Signature':hmac.new(b's'*40,stamp.encode()+b'.'+raw,hashlib.sha256).hexdigest()}
def event():return {'provider':'amazon-connect','event_id':'evt-1','transcript':'hello password: secret123 a@example.com','channel':'voice'}
def post(c,b,stamp=None):
 raw,h=sign(b,stamp);return c.post('/api/inbound/amazon-connect',content=raw,headers=h)
def test_signed_and_replay(client):
 first=post(client,event());assert first.status_code==201 and not first.json()['duplicate'];second=post(client,event());assert second.json()=={'id':first.json()['id'],'duplicate':True};assert post(client,{**event(),'transcript':'different'}).status_code==409
 with sqlite3.connect(main.DB) as db:
  rows=db.execute('SELECT body FROM contacts').fetchall();assert len(rows)==1;assert 'secret123' not in rows[0][0] and 'a@example.com' not in rows[0][0];assert not json.loads(rows[0][0])['qa_checks']['privacy']
def test_bad_signature(client):
 raw,h=sign(event());h['X-ContactIQ-Signature']='bad';assert client.post('/api/inbound/amazon-connect',content=raw,headers=h).status_code==401
 defunct=post(client,event(),int(time.time())-301);assert defunct.status_code==401
def test_provider_mismatch(client):assert post(client,{**event(),'provider':'genesys'}).status_code==422
def test_unconfigured(client):assert client.post('/api/inbound/five9',json=event()).status_code==503
def test_size(client):assert client.post('/api/login',content=b'x'*65537).status_code==413
def test_ready(client):assert client.get('/ready').json()['status']=='ready';assert client.get('/health').headers['X-Request-ID']
def test_login_rate(client,monkeypatch):
 monkeypatch.setenv('CONTACTIQ_LOGIN_LIMIT','2');b={'username':'admin','password':'bad'};assert client.post('/api/login',json=b).status_code==401;assert client.post('/api/login',json=b).status_code==401;r=client.post('/api/login',json=b);assert r.status_code==429 and int(r.headers['Retry-After'])>0
def test_api_rate(client,monkeypatch):
 monkeypatch.setenv('CONTACTIQ_API_LIMIT','1');t=client.post('/api/login',json={'username':'admin','password':'test-admin-long-123'}).json()['token'];h={'Authorization':'Bearer '+t};assert client.get('/api/providers',headers=h).status_code==200;assert client.get('/api/providers',headers=h).status_code==429

def test_generation_only_for_copilot(client,monkeypatch):
 t=client.post('/api/login',json={'username':'admin','password':'test-admin-long-123'}).json()['token'];h={'Authorization':'Bearer '+t}
 doc=client.post('/api/knowledge',headers=h,json={'title':'Shipping tracking','text':'Track shipping orders in order history.'}).json()['id']
 called=[]
 def mock(q,sources):called.append(q);return {'answer':'Open order history.','ids':[doc]}
 monkeypatch.setattr(main,'generate',mock)
 for mode in ['virtual','copilot']:
  res=client.post('/api/assist/'+mode,headers=h,json={'question':'shipping tracking'}).json();assert not res['escalate'];assert ('generative' in res['method'])==(mode=='copilot')
 assert len(called)==1
 assert client.post('/api/assist/copilot',headers=h,json={'question':'refund shipping'}).json()['escalate'];assert len(called)==1

def test_generation_disabled(monkeypatch):
 from app.generation import generate
 monkeypatch.delenv('CONTACTIQ_GENERATION_ENABLED',raising=False);assert generate('test',[]) is None

def test_generation_rejects_fake_source(monkeypatch):
 from app import generation
 monkeypatch.setenv('CONTACTIQ_GENERATION_ENABLED','1');monkeypatch.setenv('CONTACTIQ_LLM_URL','https://example.test/v1/chat/completions');monkeypatch.setenv('CONTACTIQ_LLM_KEY','fake');monkeypatch.setenv('CONTACTIQ_LLM_MODEL','model')
 class Fake:
  def open(self,*a,**k):return self
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def read(self,*a):return json.dumps({'choices':[{'message':{'content':json.dumps({'answer':'Draft','source_ids':[999]})}}]}).encode()
 monkeypatch.setattr(generation.urllib.request,'build_opener',lambda *a:Fake());assert generation.generate('test',[{'id':1,'excerpt':'test'}]) is None
