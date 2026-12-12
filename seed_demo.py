"""Load synthetic examples into an empty local ContactIQ workspace."""
import os, urllib.request, json
BASE=os.getenv('CONTACTIQ_URL','http://127.0.0.1:8000').rstrip('/')
def call(path,body=None,token=None):
 headers={'Content-Type':'application/json'}
 if token:headers['Authorization']='Bearer '+token
 with urllib.request.urlopen(urllib.request.Request(BASE+'/api/'+path,data=None if body is None else json.dumps(body).encode(),headers=headers),timeout=10) as r:return json.load(r)
def main():
 t=call('login',{'username':'admin','password':os.environ['ADMIN_PASSWORD']})['token']
 if call('contacts',token=t) or call('knowledge',token=t) or call('export',token=t)['records'] or call('actions',token=t):raise SystemExit('Refusing to seed a non-empty workspace.')
 for title,body in [('Order tracking','Track shipping orders using the order history page. Select the order and open its tracking link.'),('Service hours','Customer support is available Monday through Friday from 8 AM to 6 PM Central time.'),('Device troubleshooting','Restart the device, check its power supply, and reconnect to the network. If the issue persists, contact support.')]:call('knowledge',{'title':title,'text':body},t)
 for provider,channel,transcript,seconds,resolved,automated,csat in [('amazon-connect','voice','Hello. Sorry for the billing issue. I will follow up with a ticket. Thanks.',380,True,False,4),('genesys','chat','Hi, track my shipping order. The tracking link worked, thanks!',85,True,True,5),('five9','email','Hello, my device is broken and I am frustrated. Sorry, we will follow up.',260,False,False,2),('nice','chat','Hello, great help with order delivery. Thank you.',100,True,True,5)]:call('contacts',dict(provider=provider,channel=channel,transcript=transcript,handle_seconds=seconds,resolved=resolved,automated=automated,csat=csat),t)
 base={'department':'Customer Operations','owner':'CX Lead'}
 for module,b in [('readiness',{'name':'Service AI baseline','scores':dict(zip(['strategy','data','technology','people','governance','measurement'],[4,3,3,2,2,2]))}),('opportunities',{'name':'Order tracking self-service','scores':{'value':5,'feasibility':4,'risk':2,'effort':2}}),('fluency',{'name':'Agent enablement','scores':dict(zip(['literacy','prompting','evaluation','security','automation'],[3,2,2,3,1]))}),('governance',{'name':'Transcript privacy','scores':{'likelihood':4,'impact':5},'policy':'Synthetic data only until privacy review','control':'Redaction and independent review','status':'submitted'}),('investment',{'name':'Agent assistance pilot','setup_cost':12000,'monthly_cost':1500,'monthly_hours_saved':250,'hourly_rate':55,'adoption':65})]:call('records/'+module,{**base,**b},t)
 call('actions',{'operation':'create_support_ticket','reference':'DEMO-001','reason':'Synthetic device troubleshooting escalation'},t)
 print('Loaded 3 articles, 4 interactions, 5 assessments and 1 pending action.')
if __name__=='__main__':main()
