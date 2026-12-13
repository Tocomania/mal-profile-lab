"""Tocowan MAL profile proof of concept. Public MAL API data; Client ID read from environment."""
import argparse, base64, html, io, json, os, time, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlparse, urlencode
from PIL import Image, ImageDraw, ImageFont, ImageOps

USER='Tocowan'
W=792
BG='#17182b'; INK='#f4e8d1'; GOLD='#c3a576'; MUTED='#b4b1c8'; PANEL='#23263d'
FONTROOT=Path('/usr/share/fonts/truetype/dejavu')
OUT=Path('site')
LINKS=[('Anime list','https://myanimelist.net/animelist/Tocowan','01-anime'),('Manga list','https://myanimelist.net/mangalist/Tocowan','02-manga'),('History','https://myanimelist.net/history/Tocowan','03-history'),('Watching','https://myanimelist.net/animelist/Tocowan?status=1','04-watching'),('Completed','https://myanimelist.net/animelist/Tocowan?status=2','05-completed'),('Plan to watch','https://myanimelist.net/animelist/Tocowan?status=6','06-planned')]
DAYS=['MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','SUNDAY']
ACCENTS=['#c0a3e6','#9ebbe3','#a0c9b8','#d3a5bb','#e0bc8d','#b0acd9','#d9c5e8']

def font(size, serif=False):
    return ImageFont.truetype(str(FONTROOT/('DejaVuSerif.ttf' if serif else 'DejaVuSans.ttf')),size)
def label(d, xy, s, size=17, fill=INK, anchor='la', serif=False):
    d.text(xy,str(s),font=font(size,serif),fill=fill,anchor=anchor)
def canvas(w,h,accent=GOLD):
    im=Image.new('RGB',(w,h),BG); d=ImageDraw.Draw(im)
    d.rectangle((1,1,w-2,h-2),outline=accent,width=1)
    d.rectangle((6,6,w-7,h-7),outline='#42445b',width=1)
    return im,d

def save(im,name): im.save(OUT/(name+'.png'),optimize=True)
def get(url, as_json=True, extra_headers=None):
    req=urllib.request.Request(url,headers={'User-Agent':'Tocowan-MAL-profile-prototype/1.0','Accept':'application/json' if as_json else 'image/*', **(extra_headers or {})})
    with urllib.request.urlopen(req,timeout=20) as r:
        data=r.read(8_000_001)
    if len(data)>8_000_000: raise ValueError('Response too large')
    return json.loads(data) if as_json else data

def mal_data():
    client_id=os.environ.get('MAL_CLIENT_ID','').strip()
    if not client_id:
        raise SystemExit('Missing MAL Client ID. Set repository secret MAL_CLIENT_ID or SECRET to the Client ID (not Client Secret).')
    rows=[]; offset=0; limit=100
    while True:
        query=urlencode({'fields':'list_status,num_episodes','sort':'list_updated_at','limit':limit,'offset':offset})
        url=f'https://api.myanimelist.net/v2/users/{USER}/animelist?{query}'
        for attempt in range(3):
            try:
                page=get(url,extra_headers={'X-MAL-CLIENT-ID':client_id})
                break
            except urllib.error.HTTPError as e:
                if e.code in (400,401,403,404):
                    raise SystemExit(f'MAL API HTTP {e.code}. Check the Client ID, app registration and public list visibility.') from None
                if attempt==2: raise SystemExit(f'MAL API HTTP {e.code}. Try again later.') from None
                time.sleep(3*(attempt+1))
            except (OSError,ValueError) as e:
                if attempt==2: raise SystemExit(f'MAL API request failed: {type(e).__name__}') from None
                time.sleep(3*(attempt+1))
        batch=page['data']
        if not isinstance(batch,list): raise ValueError('Unexpected MAL API data')
        rows.extend(batch)
        if not page.get('paging',{}).get('next'):break
        if not batch:raise ValueError('Empty MAL page with next link')
        offset+=len(batch)
        if offset>50000:raise ValueError('Pagination limit exceeded')
        time.sleep(1)
    return summarize(rows)

def summarize(rows):
    stats={k:0 for k in ('completed','watching','on_hold','dropped','plan_to_watch')}
    stats['total_entries']=len(rows); stats['episodes_watched']=0
    scores=[]; updates=[]
    for row in rows:
        node=row['node']; status=row['list_status']; state=status.get('status')
        if state in stats: stats[state]+=1
        seen=status.get('num_episodes_watched',0) or 0
        stats['episodes_watched']+=seen
        score=status.get('score',0) or 0
        if 1<=score<=10:scores.append(score)
        poster=node.get('main_picture') or {}
        updates.append({'entry':{'title':node.get('title'),'images':{'jpg':{'image_url':poster.get('medium') or poster.get('large')}}},'episodes_seen':seen,'episodes_total':node.get('num_episodes'),'score':score,'status':(state or 'updated').replace('_',' ').title(),'date':status.get('updated_at') or ''})
    stats['mean_score']=sum(scores)/len(scores) if scores else None
    updates.sort(key=lambda u:u['date'],reverse=True)
    return stats,updates

def cover(entry):
    imgs=entry.get('images') or {}
    url=(imgs.get('jpg') or {}).get('image_url') or (imgs.get('webp') or {}).get('image_url')
    if not url:return None
    u=urlparse(url)
    if u.scheme!='https' or u.hostname not in ('cdn.myanimelist.net','myanimelist.net'):return None
    try:
        with Image.open(io.BytesIO(get(url,False))) as im: return ImageOps.fit(im.convert('RGB'),(104,145))
    except Exception as e: print('Cover unavailable:',type(e).__name__);return None

def short(d,s,w,size):
    s=str(s or 'Untitled'); f=font(size)
    if d.textlength(s,font=f)<=w:return s
    while len(s)>1 and d.textlength(s+'…',font=f)>w:s=s[:-1]
    return s+'…'

def build(demo):
    OUT.mkdir(exist_ok=True)
    now=datetime.now(timezone.utc); local=now.astimezone(ZoneInfo('Europe/Stockholm')); day=local.weekday(); accent=ACCENTS[day]
    if demo:
        stats={'completed':391,'watching':2,'on_hold':1,'dropped':54,'plan_to_watch':37,'total_entries':485,'mean_score':None,'episodes_watched':None}
        updates=[{'entry':{'title':f'Example title {i+1}'},'episodes_seen':i+1,'episodes_total':12,'score':0,'status':'Watching'} for i in range(5)]
    else:
        stats,updates=mal_data()
    mode='DEMO / NOT LIVE' if demo else 'PUBLIC MAL API DATA'
    # Header with scheduled weekday color. A deliberately minimal architecture motif.
    im,d=canvas(W,214,accent)
    for x in [65,727]:
        d.arc((x-40,25,x+40,155),180,360,fill=accent,width=2);d.line((x-40,90,x-40,190),fill=accent);d.line((x+40,90,x+40,190),fill=accent)
    d.ellipse((371,21,421,71),fill=accent);d.ellipse((384,16,430,62),fill=BG)
    label(d,(W//2,88),'TOCOWAN',37,anchor='ma',serif=True)
    label(d,(W//2,139),'PROFILE LAB  /  '+DAYS[day],16,accent,'ma')
    label(d,(W//2,174),'FUNCTIONAL PROTOTYPE   •   '+mode,12,MUTED,'ma')
    save(im,'hero')
    for i,(name,url,file) in enumerate(LINKS):
        im,d=canvas(264,74,accent);label(d,(16,16),f'{i+1:02}',12,accent);label(d,(132,37),name,19,INK,'mm',True);label(d,(247,37),'›',24,accent,'rm');save(im,file)
    im,d=canvas(W,206,accent);label(d,(24,21),'THE ARCHIVE  /  ANIME STATISTICS',19,accent)
    for i,(key,name) in enumerate([('completed','COMPLETED'),('watching','WATCHING'),('mean_score','MEAN SCORE'),('episodes_watched','EPISODES')]):
        x=24+i*187; d.rounded_rectangle((x,62,x+181,141),radius=6,fill=PANEL);v=stats.get(key);v='—' if v is None else f'{v:.2f}' if key=='mean_score' else f'{v:,}'
        label(d,(x+90,73),v,27,INK,'ma',True);label(d,(x+90,116),name,11,MUTED,'ma')
    label(d,(24,154),f"Total entries: {stats.get('total_entries','—')}   |   On hold: {stats.get('on_hold','—')}   |   Dropped: {stats.get('dropped','—')}   |   Planned: {stats.get('plan_to_watch','—')}",14,MUTED)
    label(d,(24,182),mode,10,accent);save(im,'stats')
    im,d=canvas(W,316,accent);label(d,(24,20),'RECENTLY UPDATED  /  ANIME',19,accent)
    for i,u in enumerate(updates[:5]):
        e=u.get('entry') or {};x=24+i*150
        d.rounded_rectangle((x,58,x+144,271),radius=5,fill=PANEL)
        poster=None if demo else cover(e)
        if poster:im.paste(poster,(x+20,66))
        else:
            d.rectangle((x+20,66,x+123,210),fill='#363951',outline=accent);label(d,(x+72,126),'COVER',12,accent,'mm');label(d,(x+72,145),'PLACEHOLDER' if demo else 'UNAVAILABLE',10,MUTED,'mm')
        label(d,(x+72,218),short(d,e.get('title'),136,12),12,INK,'ma')
        seen=u.get('episodes_seen'); total=u.get('episodes_total'); ep=f"Ep {seen if seen is not None else '—'}/{total or '?'}"
        label(d,(x+72,239),ep,12,MUTED,'ma')
        score=u.get('score');status=short(d,u.get('status') or 'Updated',85,11)
        label(d,(x+72,255),status+(f' • {score}/10' if score else ''),10,accent,'ma')
    if not updates:label(d,(W//2,150),'No public recent updates returned',22,MUTED,'mm')
    stamp=local.strftime('%Y-%m-%d %H:%M %Z');label(d,(24,290),f'{mode}  |  Image built {stamp}',11,MUTED);save(im,'recent')
    im,d=canvas(W,62,accent);label(d,(W//2,31),'INTERMISSION  /  MUSIC CHAMBER',18,accent,'mm',True);save(im,'music')
    im,d=canvas(W,275,accent);label(d,(W//2,65),'THE SECRET ANNEX',29,INK,'ma',True);label(d,(W//2,119),'If you can read this after expanding About Me,',17,MUTED,'ma');label(d,(W//2,148),'the second-act reveal works.',17,MUTED,'ma');label(d,(W//2,203),'END OF TECHNICAL PROTOTYPE',13,accent,'ma');save(im,'annex')
    # Site preview and a BBCode generator that automatically uses its deployment URL.
    template=r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Tocowan | Profile lab</title><style>body{background:#10111c;color:#eee6d4;font:15px system-ui;margin:0;padding:24px 12px}main{max-width:792px;margin:auto}h1{font:30px Georgia}p{line-height:1.55;color:#b9b8ce} .art img{width:100%;height:auto;display:block}.nav{display:grid;grid-template-columns:repeat(3,1fr)}.nav a:focus-visible,.nav a:hover{outline:2px solid #e8cf9e;outline-offset:-3px;z-index:1}.content{max-height:1000px;overflow:hidden}.content.expanded{max-height:none}.video{background:#17182b;text-align:center;padding:8px}.video iframe{max-width:100%;border:0}.video button,button{background:#292c43;color:#f4e8d1;border:1px solid #bca278;padding:10px 15px;border-radius:4px;cursor:pointer}#expand{width:100%}textarea,input{box-sizing:border-box;width:100%;background:#1b1d30;color:#eee6d4;border:1px solid #555;padding:10px;margin:6px 0;font:14px monospace}textarea{height:170px}small{color:#b9b8ce}a{color:#d5c6e8}</style><main><h1>Profile lab</h1><p>Technical preview, not MAL itself. Navigation tiles link to MAL; the preview expand button simulates the native 1,000px cutoff. Data mode: MODE.</p><div id="content" class="content art"><img src="hero.png" alt="Tocowan profile lab"><div class="nav">NAV</div><img src="stats.png" alt="Anime statistics"><a href="https://myanimelist.net/history/Tocowan" target="_blank" rel="noopener"><img src="recent.png" alt="Recent updates — open MAL history"></a><img src="music.png" alt="Music chamber"><div class="video"><button id="play">Load YouTube player</button></div><img src="annex.png" alt="Secret annex"></div><button id="expand" aria-expanded="false">Show more ▾</button><h2>BBCode generator</h2><p>Use your published HTTPS site URL, not a local file path. Copy the generated code into Classic About Me after saving your existing BBCode.</p><input id="base" aria-label="Published site URL" placeholder="https://your-account.github.io/mal-profile-lab/"><textarea id="code" readonly aria-label="Generated BBCode"></textarea><button id="copy">Copy BBCode</button><p><small>Recent artwork is one clickable image linking to history; individual covers are not separate links. Image updates require a published workflow and may be cached.</small></p></main><script>const links=LINKJSON;const base=document.querySelector('#base'),code=document.querySelector('#code');if(location.protocol==='https:')base.value=new URL('.',location.href).href;function generate(){let b=base.value.trim().replace(/\/+$/,'');if(!/^https:\/\/[^\s\[\]]+$/.test(b)){code.value='Enter the published HTTPS site URL.';return;}let img=n=>'[img]'+b+'/'+n+'.png[/img]',link=(u,n)=>'[url='+u+']'+img(n)+'[/url]';code.value='[center]'+img('hero')+'\n'+links.slice(0,3).map(a=>link(a[1],a[2])).join('')+'\n'+links.slice(3).map(a=>link(a[1],a[2])).join('')+'\n'+img('stats')+'\n'+link('https://myanimelist.net/history/Tocowan','recent')+'\n'+img('music')+'\n[yt]mp9JRrFs0ow[/yt]\n'+img('annex')+'[/center]';}base.oninput=generate;generate();document.querySelector('#copy').onclick=async()=>{try{await navigator.clipboard.writeText(code.value);document.querySelector('#copy').textContent='Copied';}catch{code.select();document.execCommand('copy');}};document.querySelector('#expand').onclick=e=>{let b=document.querySelector('#content').classList.toggle('expanded');e.target.textContent=b?'Show less ▴':'Show more ▾';e.target.setAttribute('aria-expanded',b);};document.querySelector('#play').onclick=e=>{let f=document.createElement('iframe');f.src='https://www.youtube-nocookie.com/embed/mp9JRrFs0ow?rel=1';f.width=425;f.height=355;f.title='Music chamber';f.allow='encrypted-media; picture-in-picture';f.allowFullscreen=true;e.target.replaceWith(f);};</script></html>'''
    nav=''.join(f'<a href="{html.escape(u)}" target="_blank" rel="noopener"><img src="{f}.png" alt="{html.escape(n)}"></a>' for n,u,f in LINKS)
    page=template.replace('MODE',html.escape(mode)).replace('NAV',nav).replace('LINKJSON',json.dumps(LINKS))
    (OUT/'index.html').write_text(page,encoding='utf-8')
    # A portable single-file preview for local use.
    if demo:
        import re
        standalone=re.sub(r'src="([\w-]+\.png)"',lambda m:'src="data:image/png;base64,'+base64.b64encode((OUT/m.group(1)).read_bytes()).decode()+'"',page)
        Path('preview.html').write_text(standalone,encoding='utf-8')
    print(f'Generated {len(list(OUT.glob("*.png")))} PNGs, {mode}, {stamp}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--demo',action='store_true');build(p.parse_args().demo)
