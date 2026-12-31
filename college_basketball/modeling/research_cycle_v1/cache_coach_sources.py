import urllib.request, concurrent.futures, json, hashlib, datetime
from pathlib import Path
p=Path('college_basketball/modeling/research_cycle_v1/coach_sources.json');registry=json.loads(p.read_text())
out=Path('college_basketball/data/modeling/research_cycle_v1/coach_sources');out.mkdir(exist_ok=True)
def fetch(r):
 try:
  req=urllib.request.Request(r['source'],headers={'User-Agent':'Mozilla/5.0 (research source verification)'})
  with urllib.request.urlopen(req,timeout=25) as f: data=f.read();url=f.url
  filename=f"{r['season']}_{r['team_id']}.html";(out/filename).write_bytes(data)
  return {**r,'retrieved_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'final_url':url,'sha256':hashlib.sha256(data).hexdigest(),'file':filename,'bytes':len(data),'coach_name_present':r['coach'].split()[-1].lower() in data.decode(errors='ignore').lower()}
 except Exception as e:return {**r,'retrieval_error':str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:rows=list(pool.map(fetch,registry['rows']))
path=Path('college_basketball/modeling/results/research_cycle_v1/coach_source_audit.json');path.write_text(json.dumps(rows,indent=2)+'\n')
for r in rows:print(r['season'],r['coach'],r.get('bytes'),r.get('coach_name_present'),r.get('retrieval_error'))
