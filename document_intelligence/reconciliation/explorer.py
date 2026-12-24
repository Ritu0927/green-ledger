"""Private, offline reconciliation and workload inspection."""

import json

from .audit import OUT


def build():
    data = {
        k: json.loads((OUT / (k + ".json")).read_text())
        for k in ("policy", "engagements")
    }
    html = """<!doctype html><meta charset=utf-8><title>Green Ledger · Development audit</title>
<style>body{margin:0 auto;max-width:1180px;background:#f3f6f4;color:#113932;font:15px system-ui;padding:3%}h1,h2{font-family:Georgia}select,section{background:white;border:1px solid #ccdcd6;border-radius:10px;padding:13px;margin-bottom:10px;color:inherit}table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:10px;border-bottom:1px solid #e0ebe7}tr:hover{background:#ecf7ef}small{letter-spacing:1px}summary{cursor:pointer;padding:10px}pre{white-space:pre-wrap}</style>
<small>GREEN LEDGER / DEVELOPMENT ONLY</small><h1>Reconciliation audit</h1>
<select id="mode"><option>hybrid</option><option>controlled</option></select> <select id="eng"></select>
<section id="results"></section>
<h2>Review workload</h2><select id="part"><option value="dev">Stress scans</option><option>original</option></select> <select id="subset"></select>
<section id="scores"></section>
<script>
const data=PAYLOAD,$=id=>document.getElementById(id);
for(const k of Object.keys(data.engagements.hybrid))$('eng').add(new Option(k,k));
function show(){
const d=data.engagements[$('mode').value][$('eng').value];
$('results').innerHTML=Object.values(d.lines).map(l=>'<details><summary>'+l.line+' · '+l.status+' · '+(l.cents===null?'Unavailable':'$'+(l.cents/100).toFixed(2))+'</summary><pre>'+JSON.stringify(l,null,2)+'</pre></details>').join('')+['issues','pairs','states'].map(k=>'<details><summary>'+k+'</summary><pre>'+JSON.stringify(d[k],null,2)+'</pre></details>').join('')}
function reset(){
$('subset').replaceChildren(new Option('All',''));
const a=data.policy[$('part').value].A2;
for(const k of ['form','kind','optional','method'])for(const v of Object.keys(a[k]))$('subset').add(new Option(k+' · '+v,k+':'+v));scores()}
function scores(){
const [k,v]=$('subset').value.split(':');
$('scores').innerHTML='<table><tr><th>Policy / level</th><th>Flags</th><th>Documents</th><th>Precision</th><th>Recall</th><th>Tasks</th><th>Missed money</th></tr>'+Object.entries(data.policy[$('part').value]).map(([policy,r])=>{
const m=k?r[k][v]:r,pc=x=>x===null?'—':(100*x).toFixed(2)+'%';
return '<tr>'+[policy,m.flags+'/'+m.slots,m.review+'/'+m.documents,pc(m.precision),pc(m.recall),m.tasks,m.counts.missed_missing+m.counts.missed_wrong].map(t=>'<td>'+t+'</td>').join('')+'</tr>'}).join('')+'</table><p>A conservative · B rules · C agreement and geometry. Level 2 includes recommended and blocking reviews.</p>'}
$('eng').onchange=$('mode').onchange=show;$('part').onchange=reset;$('subset').onchange=scores;show();reset();
</script>"""
    (OUT / "explorer.html").write_text(
        html.replace("PAYLOAD", json.dumps(data).replace("<", "\\u003c"))
    )


if __name__ == "__main__":
    build()
