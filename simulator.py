#!/usr/bin/env python3
import argparse,json,threading,time,webbrowser,logging
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from protocol import profile,response,Parser
VERSION='1.4'
DEFAULT_PORT='/dev/cu.usbserial-FTF8UHHF'
class Simulator:
 def __init__(self):
  self.lock=threading.RLock(); self.port=None; self.thread=None; self.stop_event=threading.Event(); self.logs=[]; self.rx=0; self.tx=0; self.error=''; self.p=profile(1)
  self.values={s['name']:None for s in self.p['signals']}
  self.values.update(PEEP=5,PIP=20,Pmean=9,Pplat=18,ExpTi=1.1,InsTi=.4,TVin=15,TVex=14,MVin=.6,MVexp=.56,RRaw=40,FIO_2=30,SpO_2=97,PULSE=140,sPIP=20,sPEEP=5,sInsTi=.4,sFIO_2=30,sTubeD=3)
  self.status=dict(enabled=1,general=0,inop=0,alarm=0,mode=1,vent=1,supp=0)
 def log(self,message):
  line=time.strftime('%H:%M:%S')+' '+message
  with self.lock: self.logs.append(line); self.logs=self.logs[-150:]
  logging.info(line)
 def snapshot(self):
  with self.lock:
   p={k:v for k,v in self.p.items() if k!='spec'}
   return dict(profile=p,values=self.values,status=self.status,connected=self.port is not None,rx=self.rx,tx=self.tx,error=self.error,logs=self.logs,port=DEFAULT_PORT,version=VERSION)
 def configure(self,data):
  with self.lock:
   if self.port is not None and int(data['profile'])!=self.p['number']: raise ValueError('Stop eerst voordat je een ander profiel kiest.')
   p=profile(int(data['profile']))
   values={s['name']:None if data['values'].get(s['name']) in ('',None) else float(data['values'][s['name']]) for s in p['signals']}
   st={k:int(data['status'][k]) for k in self.status}
   for key,group in [('mode','modes'),('vent','enums'),('supp','enums'),('alarm','alarms'),('general','general'),('inop','inops')]:
    if st[key] not in [x['value'] for x in p[group]]: raise ValueError('Ongeldige keuze: '+key)
   if st['enabled'] not in (0,1): raise ValueError('Ongeldige alarmstatus')
   response(p,values,st) # Full validation before atomic replacement.
   self.p,self.values,self.status=p,values,st
   self.log('Waarden toegepast; profiel '+str(p['number']))
 def start(self,name,baud):
  self.stop()
  import serial
  if baud not in (1200,2400,4800,9600,19200): raise ValueError('Ongeldige baudrate')
  self.port=serial.Serial(name,baudrate=baud,bytesize=8,parity='N',stopbits=1,timeout=.1,write_timeout=3,rtscts=False,dsrdtr=False,xonxoff=False,exclusive=True)
  self.error=''; self.rx=self.tx=0; self.stop_event.clear()
  self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start(); self.log(f'Luistert op {name}, {baud} baud 8N1 — simulator versie {VERSION}')
 def stop(self):
  self.stop_event.set()
  if self.thread and self.thread is not threading.current_thread(): self.thread.join(timeout=4)
  if self.port: self.port.close()
  self.port=None; self.thread=None
 def run(self):
  parser=Parser(); ser=self.port
  try:
   while not self.stop_event.is_set():
    raw=ser.read(1)
    if raw and ser.in_waiting: raw+=ser.read(ser.in_waiting)
    if not raw: continue
    self.log('RX '+raw.hex(' ')); self.rx+=len(raw)
    for kind,request in parser.feed(raw):
     with self.lock:
      reply=self.p['spec'] if kind=='spec' else response(self.p,self.values,self.status)
      context=f"profiel={self.p['number']} mode={self.status['mode']} vent={self.status['vent']} supp={self.status['supp']}"
     self.log('Aanvraag herkend '+kind+' '+request.hex(' '))
     sent=ser.write(reply)
     if sent!=len(reply): raise IOError('Onvolledig verzonden antwoord')
     ser.flush(); self.tx+=1; self.log(f'TX {kind}: {len(reply)} bytes '+(reply.hex(' ') if kind=='data' else reply[:24].hex(' ')+' …')+' '+context)
  except Exception as e: self.error=str(e); self.log('FOUT '+str(e))
  finally:
   ser.close(); self.port=None
SIM=Simulator()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args): pass
 def send_json(self,obj,code=200):
  b=json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
 def do_GET(self):
  if self.path=='/api/state': return self.send_json(SIM.snapshot())
  if self.path=='/api/ports':
   from serial.tools import list_ports
   return self.send_json([p.device for p in list_ports.comports()])
  if self.path in ('/','/index.html'):
   b=(Path(__file__).parent/'index.html').read_bytes(); self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
  else: self.send_error(404)
 def do_POST(self):
  # Only accept same-origin local UI requests.
  if self.headers.get('Origin') not in (None,'http://127.0.0.1:'+str(self.server.server_port),'http://localhost:'+str(self.server.server_port)): return self.send_json({'error':'Ongeldige oorsprong'},403)
  try:
   n=int(self.headers.get('Content-Length',0))
   if n>50000: raise ValueError('Aanvraag te groot')
   data=json.loads(self.rfile.read(n))
   if self.path=='/api/config': SIM.configure(data)
   elif self.path=='/api/start': SIM.start(data['port'],int(data['baud']))
   elif self.path=='/api/stop': SIM.stop()
   else: raise ValueError('Onbekende actie')
   self.send_json({'ok':True})
  except Exception as e: self.send_json({'error':str(e)},400)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--web-port',type=int,default=8765); parser.add_argument('--no-browser',action='store_true');args=parser.parse_args()
 logging.basicConfig(filename=Path(__file__).parent/'session.log',level=logging.INFO,format='%(asctime)s %(message)s')
 server=ThreadingHTTPServer(('127.0.0.1',args.web_port),Handler)
 print('Stephanie SIMULATIE — alleen testopstelling zonder patiënt.');print(f'Open http://127.0.0.1:{args.web_port}')
 if not args.no_browser: webbrowser.open(f'http://127.0.0.1:{args.web_port}')
 try: server.serve_forever()
 except KeyboardInterrupt: pass
 finally: SIM.stop();server.server_close()
if __name__=='__main__': main()
