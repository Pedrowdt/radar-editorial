import json, re, html, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone
CANAIS = {'Filipe Boni':'filipe_boni','Samuel Borelli':'samuelborelli','João Carvalho':'assimdisseojoao','Ian Neves':'iannevesoficial','Soberana':'soberana_tv','Audioteca Crítica':'audiotecacritica','Tese Onze':'teseonze','Humberto Matos':'humbertomatos','Gustavo Gaiofato':'gustavogaiofato','Laura Sabino':'mylaura_m','José Kobori':'josekoborioficial','Cortes Podcast 3 Irmãos':'cortespodcast3irmaosoficial','Elias Jabbour':'EliasMKJabbour','O Mundi':'omundi'}
D=Path('docs'); D.mkdir(exist_ok=True)
def load(p,default):
 return json.loads(p.read_text()) if p.exists() else default
def get(url):
 return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=25).read()
ids=load(D/'canais.json',{}); videos=load(D/'videos.json',{}); erros=[]; ns={'a':'http://www.w3.org/2005/Atom','yt':'http://www.youtube.com/xml/schemas/2015','m':'http://search.yahoo.com/mrss/'}
for nome,handle in CANAIS.items():
 try:
  if handle not in ids:
   page=get('https://www.youtube.com/@'+handle).decode('utf-8','replace')
   match=re.search(r'<meta\s+itemprop="channelId"\s+content="(UC[\w-]{22})"',page) or re.search(r'"externalId"\s*:\s*"(UC[\w-]{22})"',page)
   if not match: raise ValueError('ID do canal não localizado')
   ids[handle]=match.group(1)
  root=ET.fromstring(get('https://www.youtube.com/feeds/videos.xml?channel_id='+ids[handle]))
  if (root.findtext('yt:channelId',namespaces=ns) or '').removeprefix('UC')!=ids[handle].removeprefix('UC'): raise ValueError('Feed inesperado')
  for e in root.findall('a:entry',ns):
   vid=e.findtext('yt:videoId',namespaces=ns)
   if not vid: continue
   videos[vid]={'canal':nome,'titulo':e.findtext('a:title',default='',namespaces=ns),'data':e.findtext('a:published',default='',namespaces=ns),'link':'https://www.youtube.com/watch?v='+vid,'descricao':e.findtext('m:group/m:description',default='',namespaces=ns)}
 except Exception as exc: erros.append(f'{nome}: {exc}')
for name,obj in [('canais',ids),('videos',videos)]: (D/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
now=datetime.now(timezone.utc).isoformat(); items=sorted(videos.values(),key=lambda x:x['data'],reverse=True)
report=['# Radar Editorial',f'Coleta UTC: {now}',f'Canais sem erro: {len(CANAIS)-len(erros)}/{len(CANAIS)}',*erros,'']
for v in items: report.extend([f"## {v['titulo']}",f"{v['canal']} | {v['data']}",v['link'],v['descricao'],''])
(D/'relatorio.md').write_text('\n'.join(report))
esc=html.escape
(D/'index.html').write_text('<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Radar Editorial</title><style>body{font:16px system-ui;max-width:800px;margin:auto;padding:20px}article{border-bottom:1px solid #aaa;padding:15px 0}small{color:#666}</style><h1>Radar Editorial</h1><p>'+esc(now)+f' | {len(CANAIS)-len(erros)}/{len(CANAIS)} canais sem erro</p><p><a href="relatorio.md">Relatório para curadoria</a></p><p>'+esc('; '.join(erros))+'</p>'+''.join('<article><small>'+esc(v['canal']+' | '+v['data'])+'</small><h3><a href="'+esc(v['link'],quote=True)+'">'+esc(v['titulo'])+'</a></h3><details><summary>Descrição</summary><p>'+esc(v['descricao'])+'</p></details></article>' for v in items)+'</html>')
print(f'{len(items)} vídeos; {len(erros)} erros'); print('\n'.join(erros))
