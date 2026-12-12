"""Bound inbound HTTP bodies and emit metadata-only request logs."""
import json, logging
from starlette.responses import JSONResponse
log=logging.getLogger('uvicorn.error')
def request_log(method,status,duration,request_id):
 log.info(json.dumps({'event':'http_request','method':method,'status':status,'duration_ms':round(duration*1000,2),'request_id':request_id}))
class RequestLimitMiddleware:
 def __init__(self,app,max_bytes=65536):self.app=app;self.max_bytes=max_bytes
 async def __call__(self,scope,receive,send):
  if scope['type']!='http':return await self.app(scope,receive,send)
  if scope['method'] not in ('POST','PUT','PATCH'):return await self.app(scope,receive,send)
  body=bytearray()
  while True:
   msg=await receive()
   if msg['type']=='http.disconnect':return
   body.extend(msg.get('body',b''))
   if len(body)>self.max_bytes:
    return await JSONResponse({'detail':'Request body too large'},status_code=413)(scope,receive,send)
   if not msg.get('more_body',False):break
  sent=False
  async def replay():
   nonlocal sent
   if sent:return await receive()
   sent=True;return {'type':'http.request','body':bytes(body),'more_body':False}
  await self.app(scope,replay,send)
