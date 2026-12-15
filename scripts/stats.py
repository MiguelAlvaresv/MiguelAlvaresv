# Repository-hosted SVG cards; public repositories only. No third-party stats service needed.
import os,json,urllib.request,collections,html
from pathlib import Path
A=Path(__file__).resolve().parents[1]/'assets'; user='MiguelAlvaresv'
def get(path):
    req=urllib.request.Request('https://api.github.com'+path,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json','User-Agent':'profile-cards'})
    with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
u=get('/users/'+user); repos=[]
for page in range(1,100):
    batch=get(f'/users/{user}/repos?per_page=100&page={page}');repos+=batch
    if len(batch)<100:break
repos=[r for r in repos if not r['fork']]; langs=collections.Counter()
for r in repos:langs.update(get('/repos/'+r['full_name']+'/languages'))
def card(title,rows,theme):
    bg,ink,accent,line=('#0A101F','#E5EEF8','#68E3CE','#263750') if theme=='dark' else ('#FFFFFF','#18283B','#087C72','#D4DFEA')
    s=f'<svg xmlns="http://www.w3.org/2000/svg" width="500" height="230" viewBox="0 0 500 230"><rect x="1" y="1" width="498" height="228" rx="13" fill="{bg}" stroke="{line}"/><g font-family="Verdana,sans-serif" fill="{ink}"><text x="23" y="35" font-size="19" font-weight="bold" fill="{accent}">{title}</text>'
    for i,(k,v) in enumerate(rows):
        y=73+29*i;s+=f'<text x="23" y="{y}" font-size="14">{html.escape(str(k))}</text><text x="477" y="{y}" font-size="14" text-anchor="end">{html.escape(str(v))}</text>'
    return s+'</g></svg>'
for theme in ('dark','light'):
    (A/f'stats-{theme}.svg').write_text(card('GitHub statistics',[('Public repositories',u['public_repos']),('Stars earned (non-forks)',sum(r['stargazers_count'] for r in repos)),('Forks received',sum(r['forks_count'] for r in repos)),('Followers',u['followers']),('Following',u['following'])],theme))
    total=sum(langs.values());(A/f'langs-{theme}.svg').write_text(card('Top languages · public code bytes',[(k,f'{v/total:.1%}') for k,v in langs.most_common(5)],theme))
