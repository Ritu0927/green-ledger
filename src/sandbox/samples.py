"""Build offline assets solely from reviewed native samples. Run from repository root."""
import json
from pathlib import Path
import pypdfium2 as pdf
from document_intelligence.native.engine import extract_document, ProviderConfig

out = Path(__file__).parent / 'samples'
out.mkdir(exist_ok=True)
files = sorted(Path('backend/tests/fixtures/native').glob('*.pdf'))
files += sorted(Path('docs/document-intelligence/sample').glob('*.pdf'))
tour = json.JSONDecoder().raw_decode(Path('site/index.html').read_text().split('const data=')[1])[0]
records = []
for i in [2,5,0,4,1,3,6,7]:
    path = files[i]
    raw = path.read_bytes()
    run = extract_document(raw, ProviderConfig(provider='layout-column'))
    page = pdf.PdfDocument(raw)[0]
    key = path.stem[:8]
    page.render(scale=2).to_pil().save(out / (key+'.png'), optimize=True)
    (out / (key+'.pdf')).write_bytes(raw)
    fields = {o.canonical_field_name:dict(raw=o.raw_value,value=o.normalized_value,box=o.bounding_box,label=o.detected_label) for o in run.observations if o.bounding_box and o.normalized_value is not None}
    main = 'wages' if 'wages' in fields else 'interest'
    if i<6:
        assert any(x['issuer']==fields['issuer_name']['value'] and x['amount']==fields[main]['value'] for x in tour['items'])
    records.append(dict(key=key,fields=fields,main=main,size=page.get_size()))
(out/'records.json').write_text(json.dumps(dict(records=records,draft=tour['lines']['2b']['entered'],answer=tour['answer']),indent=2)+'\n')
