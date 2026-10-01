"""Stephanie Open Interface simulator. Tables from supplied Stephanie 1.1.0."""
import binascii, re, struct
from pathlib import Path
ROOT=Path(__file__).parent

def crc(data): return binascii.crc_hqx(data,0)
def frame(data): return data+struct.pack('>H',crc(data))
# Exact signatures found in IntellibridgeLibProcessMessage at 0x25ba58.
# Prefer the observed 15-byte prefix so a repeated request is not consumed
# as the missing final CRC byte of the preceding request.
REQUESTS={bytes.fromhex('010c48502d5675654c696e6b2d316189'):'spec',
          bytes.fromhex('010c48502d5675654c696e6b2d31618901'):'spec',
          frame(b'\x01\x0cHP-VueLink-1a'):'spec',
          bytes.fromhex('010953494d554c41544f526189'):'spec',
          frame(b'\x01\x09SIMULATOR'):'spec',
          bytes.fromhex('02006662'):'data'}

def profile(number):
 text=(ROOT/'profiles'/f'spectabl_{number}_EN.rpt').read_text(encoding='latin-1')
 blocks=re.findall(r'data part for "([^"]+)" \((MEASUREMENT NUMERIC|SETTING NUMERIC)\):(.*?)(?=  data part for|==== LIST)',text,re.S)
 signals=[]
 for name,kind,body in blocks:
  lo,hi=map(int,re.search(r'allowed range: (-?\d+) \.\. (-?\d+)',body).groups())
  represented=float(re.search(r'represented range: (-?[\d.]+)',body).group(1))
  scale=abs(represented/lo) if lo else float(re.search(r'represented range: [-\d.]+ \.\. ([\d.]+)',body).group(1))/hi
  signals.append(dict(name=name,kind=kind,scale=scale,minimum=lo*scale,maximum=hi*scale))
 identity=bytes(int(x,16) for x in re.findall(r'<< 0x([0-9A-Fa-f]{2})\s+device identification',text))
 def enums(heading):
  section=text.split('==== '+heading+' ====')[1].split('====')[0]
  return [{'value':0,'label':'Geen / leeg'}]+[{'value':int(i),'label':label} for i,label in re.findall(r'^\s*(\d+)\s+"([^"]+)"',section,re.M)]
 spec=(ROOT/'profiles'/f'spectabl_{number}_EN.bin').read_bytes()
 assert crc(spec[:-2])==int.from_bytes(spec[-2:],'big')
 assert len(signals)==44 and len(identity)==4
 return dict(number=number,signals=signals,identity=identity.hex(),spec=spec,
             modes=enums('LIST of MODE STRINGS'),enums=enums('LIST of ENUMERATION STRINGS'),
             alarms=enums('LIST of ALARM STRINGS'),inops=enums('LIST of INOP STRINGS'),general=enums('LIST of GENERAL INOP STRINGS'))

def response(p,values,status):
 payload=bytes([status['enabled'],status['general'],status['inop'],status['alarm']])+bytes.fromhex(p['identity'])
 for sig in p['signals']:
  value=values.get(sig['name'])
  if value is None: raw=0x7fff
  else:
   raw=round(float(value)/sig['scale'])
   if not (round(sig['minimum']/sig['scale'])<=raw<=round(sig['maximum']/sig['scale'])): raise ValueError('Buiten bereik: '+sig['name'])
  payload+=struct.pack('>H',raw&0xffff)
 payload+=bytes([status['mode'],status['vent'],status['supp']])
 assert len(payload)==99
 return frame(bytes([0x82,99])+payload)

class Parser:
 def __init__(self): self.buffer=bytearray()
 def feed(self,data):
  self.buffer.extend(data); result=[]
  while self.buffer:
   b=bytes(self.buffer)
   hit=next(((r,k) for r,k in REQUESTS.items() if b.startswith(r)),None)
   if hit:
    r,k=hit; del self.buffer[:len(r)]; result.append((k,r)); continue
   if any(r.startswith(b) for r in REQUESTS): break
   del self.buffer[0]
  return result
