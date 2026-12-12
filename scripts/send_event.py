"""Example relay sender; input is a normalized synthetic JSON file, not native vendor payload."""
import os,sys,time,hmac,hashlib,json,urllib.request
provider=sys.argv[1];raw=open(sys.argv[2],'rb').read();stamp=str(int(time.time()));secret=os.environ['CONTACTIQ_WEBHOOK_'+provider.upper().replace('-','_')];signature=hmac.new(secret.encode(),stamp.encode()+b'.'+raw,hashlib.sha256).hexdigest()
url=os.getenv('CONTACTIQ_URL','http://127.0.0.1:8000').rstrip('/')+'/api/inbound/'+provider
with urllib.request.urlopen(urllib.request.Request(url,data=raw,headers={'Content-Type':'application/json','X-ContactIQ-Timestamp':stamp,'X-ContactIQ-Signature':signature}),timeout=15) as r:print(r.read().decode())
