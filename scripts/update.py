import sys,json,time,re,os
from pathlib import Path
from diyanet_server import fetch_official
from html.parser import HTMLParser
from datetime import datetime
from zoneinfo import ZoneInfo
class Check(HTMLParser):
    def __init__(self): super().__init__(); self.h=False; self.names=[]
    def handle_starttag(self,t,a):
        if t=='h1': self.h=True
    def handle_endtag(self,t):
        if t=='h1': self.h=False
    def handle_data(self,d):
        if self.h:self.names.append(d.strip())
root=Path(sys.argv[1]).resolve(); out=root/'public'/'diyanet-data'; out.mkdir(parents=True,exist_ok=True)
places=sys.argv[2:] or ['9560:Izmir']
failed=False
for item in places:
    city,name=item.split(':',1)
    try:
        if not re.fullmatch('[1-9][0-9]{0,7}',city): raise ValueError('ID')
        html=fetch_official(city).decode('utf-8'); c=Check(); c.feed(html)
        def norm(s):
            import unicodedata
            return ''.join(x for x in unicodedata.normalize('NFKD',s.lower().replace('ı','i')) if not unicodedata.combining(x)).strip()
        if norm(name+' Namaz Vakitleri') not in [norm(x) for x in c.names]: raise ValueError('Location mismatch: '+str(c.names))
        if len(re.findall(r'\b\d{2}:\d{2}\b',html))<42: raise ValueError('Insufficient timetable')
        dest=out/(city+'.json'); tmp=dest.with_suffix('.tmp'); tmp.write_text(json.dumps(dict(id=city,checked=int(time.time()*1000),html=html),ensure_ascii=False),encoding='utf-8'); os.replace(tmp,dest); print('OK',city,name)
    except Exception as e: failed=True; print('ERROR',city,str(e))
    time.sleep(1)
if failed: sys.exit(1)
