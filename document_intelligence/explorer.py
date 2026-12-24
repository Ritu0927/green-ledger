"""Build a disconnected, one-page-per-document audit viewer after scoring."""
import base64,hashlib,json,re
from io import BytesIO
from pathlib import Path
import pypdfium2 as pdf

def build(a,b,blind,out):
 dirs=[a,b]
 metrics=[json.loads((d/'metrics.json').read_text()) for d in dirs]
 docs=[{x['token']:x for x in json.loads((d/'details.json').read_text())} for d in dirs]
 if docs[0].keys()!=docs[1].keys():raise ValueError('different inputs')
 data=[]
 for token in docs[0]:
  if not re.fullmatch('[a-f0-9]{24}',token):raise ValueError('invalid token')
  pair=[d[token] for d in docs]
  raw=(blind/'inbox'/(token+'.pdf')).read_bytes()
  if any(d['hash']!=hashlib.sha256(raw).hexdigest() for d in pair):raise ValueError('wrong file')
  with pdf.PdfDocument(raw) as doc:
   page=doc[0]
   width,height=page.get_size()
   img=page.render(scale=1.6).to_pil()
   buffer=BytesIO();img.save(buffer,format='PNG',optimize=True)
   page.close()
  data.append(dict(width=width,height=height,preview=base64.b64encode(buffer.getvalue()).decode(),pair=pair))
 payload=dict(docs=data,metrics=[dict(name=m['run']['provider'],version=m['run']['version'],part=m['run']['part'],native=m['native'],scores=m['groups']['all']) for m in metrics])
 html=Path(__file__).with_name('viewer.html').read_text()
 out.parent.mkdir(exist_ok=True,parents=True)
 out.write_text(html.replace('/*PAYLOAD*/',json.dumps(payload,separators=(',',':')).replace('<','\\u003c')))
