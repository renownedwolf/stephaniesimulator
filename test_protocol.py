import unittest,struct,os,pty,time
from protocol import *
class ProtocolTests(unittest.TestCase):
 def test_tables_crc_and_fields(self):
  for i in range(1,5):
   p=profile(i); self.assertEqual(len(p['signals']),44); b=p['spec']; self.assertEqual(len(b),int.from_bytes(b[2:4],'big')+6)
 def test_crc_known(self): self.assertEqual(crc(b'123456789'),0x31c3)
 def test_stream(self):
  parser=Parser();r=bytes.fromhex('02006662');self.assertEqual(parser.feed(b'noise'+r[:2]),[]);self.assertEqual([k for k,r in parser.feed(r[2:]+r)],['data','data'])
 def test_observed_ec10_recognition(self):
  r=bytes.fromhex('010c48502d5675654c696e6b2d316189')
  for cut in range(1,len(r)):
   parser=Parser();self.assertEqual(parser.feed(r[:cut]),[])
   self.assertEqual(parser.feed(r[cut:]),[('spec',r)])
  parser=Parser();self.assertEqual(parser.feed(r+r),[('spec',r),('spec',r)])
  for low in (0,1):
   parser=Parser();self.assertEqual([k for k,_ in parser.feed(r+bytes([low])+bytes.fromhex('02006662'))],['spec','data'])
  parser=Parser();self.assertEqual(parser.feed(r[:-1]+b'\x88'),[])
 def test_data(self):
  for i in range(1,5):
   p=profile(i); st=dict(enabled=1,general=0,inop=0,alarm=0,mode=0,vent=0,supp=0)
   b=response(p,{'PEEP':5,'FIO_2':30},st);self.assertEqual(len(b),103);self.assertEqual(b[:2],b'\x82\x63');self.assertEqual(b[6:10],bytes.fromhex(p['identity']));self.assertEqual(b[10:12],b'\x00\x32');self.assertEqual(b[12:14],b'\x7f\xff');self.assertEqual(crc(b[:-2]),int.from_bytes(b[-2:],'big'))
   with self.assertRaises(ValueError):response(p,{'PIP':200},st)
 def test_serial_roundtrip(self):
  from simulator import Simulator
  master,slave=pty.openpty();os.set_blocking(master,False);s=Simulator()
  try:
   s.start(os.ttyname(slave),19200)
   def exchange(req,expected):
    os.write(master,req);out=b'';deadline=time.monotonic()+3
    while len(out)<expected and time.monotonic()<deadline:
     try:out+=os.read(master,8192)
     except BlockingIOError:time.sleep(.01)
    return out
   spec=s.p['spec'];self.assertEqual(exchange(bytes.fromhex('010c48502d5675654c696e6b2d316189'),len(spec)),spec)
   b=exchange(bytes.fromhex('02006662'),103);self.assertEqual(b,response(s.p,s.values,s.status));self.assertEqual(s.tx,2)
   connection=s.port; worker=s.thread
   s.configure({'profile':1,'values':dict(s.values,PIP=27,PEEP=7,FIO_2=45),'status':dict(s.status,alarm=1)})
   self.assertIs(s.port,connection);self.assertIs(s.thread,worker)
   changed=exchange(bytes.fromhex('02006662'),103)
   self.assertEqual(changed[5],1)
   self.assertEqual(changed[10:14],bytes.fromhex('0046010e'))
   self.assertEqual(changed[38:40],bytes.fromhex('002d'))
   self.assertEqual(s.tx,3)
  finally:s.stop();os.close(master);os.close(slave)
if __name__=='__main__':unittest.main()
