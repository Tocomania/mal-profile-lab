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

PREFIX='cathedral-v2-'
def save(im,name): im.save(OUT/(PREFIX+name+'.png'),optimize=True)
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
        updates.append({'entry':{'title':node.get('title'),'id':node.get('id'),'images':{'jpg':{'image_url':poster.get('medium') or poster.get('large')}}},'episodes_seen':seen,'episodes_total':node.get('num_episodes'),'score':score,'status':(state or 'updated').replace('_',' ').title(),'date':status.get('updated_at') or ''})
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

# Original concept artwork is the architectural skin; no fake MAL chrome is published.
ASSET=Path(__file__).with_name('cathedral.jpg')
CW=1101
GOLD='#d6b77f'; INK='#f7e7ce'; MUTED='#d0c3df'; BG='#19182d'
RES=Image.Resampling.LANCZOS

def framed(im,box,fill='#23213a',r=12):
    d=ImageDraw.Draw(im);d.rounded_rectangle(box,radius=r,fill=fill,outline=GOLD,width=2)
    x,y,x1,y1=box;d.rounded_rectangle((x+5,y+5,x1-5,y1-5),radius=max(1,r-4),outline='#77648a',width=1)
    for a,b in [(x+10,y+10),(x1-10,y+10),(x+10,y1-10),(x1-10,y1-10)]:d.polygon([(a,b-4),(a+4,b),(a,b+4),(a-4,b)],fill=GOLD)
    return d

def center(d,x,y,s,size=20,color=INK,serif=True):label(d,(x,y),s,size,color,'mm',serif)

def section(im,name):
    out=im.resize((W,round(im.height*W/im.width)),RES);save(out,name);return out

def build(demo):
    OUT.mkdir(exist_ok=True)
    now=datetime.now(timezone.utc);local=now.astimezone(ZoneInfo('Europe/Stockholm'));day=local.weekday();accent=ACCENTS[day]
    if demo:
        stats={'completed':391,'watching':2,'on_hold':1,'dropped':54,'plan_to_watch':37,'total_entries':485,'mean_score':None,'episodes_watched':None}
        updates=[{'entry':{'title':f'Example title {i+1}'},'episodes_seen':i+1,'episodes_total':12,'score':0,'status':'Watching'} for i in range(5)]
    else:stats,updates=mal_data()
    mode='DEMO — SAMPLE DATA' if demo else 'PUBLIC MAL DATA'
    stamp=local.strftime('%Y-%m-%d %H:%M %Z')
    art=Image.open(ASSET).convert('RGB').resize((CW,1376),RES)
    d=ImageDraw.Draw(art)
    # Replace the concept-only labels, faux controls and sidebar with our own content.
    d=framed(art,(875,77,1085,157),'#282139');center(d,980,102,'DREAM',20);center(d,980,130,'CATHEDRAL',19)
    d=framed(art,(44,487,219,552),'#201d33');center(d,131,510,'Tocowan',24);center(d,131,535,'Celestial archive',13,MUTED)
    d=framed(art,(44,560,219,829),'#201d33');center(d,131,581,'THE ARCHIVE',15,accent)
    # Each sidebar strip links to a real filtered list.
    small=[('Watching',LINKS[3][1]),('Completed',LINKS[4][1]),('Plan to watch',LINKS[5][1])]
    for i,(name,url) in enumerate(small):
        y=600+i*48;d.rounded_rectangle((53,y,210,y+39),radius=6,fill='#37304c',outline=GOLD,width=1);center(d,131,y+19,name,15)
    center(d,131,774,'A little archive',15,MUTED);center(d,131,798,'of animated worlds',13,MUTED)
    # About area, no fake text lines.
    d=framed(art,(313,649,789,737),'#26233d');center(d,551,671,'An archive of beautiful,',23);center(d,551,699,'strange and unforgettable stories.',21);center(d,551,722,DAYS[day].title()+' edition',13,accent,False)
    # Keep original illustrations and replace nav titles only.
    big=[('Anime list',LINKS[0][1]),('Manga list',LINKS[1][1]),('Watch history',LINKS[2][1])]
    for (x0,x1),(name,url) in zip([(271,451),(465,637),(649,821)],big):
        d.rounded_rectangle((x0+9,775,x1-9,798),radius=5,fill='#242039');center(d,(x0+x1)//2,786,name,18)
    # Store every contiguous row as crops of the SAME resized canvas. This avoids mismatched edges.
    top=art.crop((0,40,CW,905));top=top.resize((W,round(top.height*W/CW*0.90)),RES)
    rows=[]
    def cut(y0,y1,segments):
        yy0=round((y0-40)*W/CW*0.90);yy1=round((y1-40)*W/CW*0.90);row=[]
        for x0,x1,name,url,alt in segments:
            a=round(x0*W/CW);b=round(x1*W/CW);save(top.crop((a,yy0,b,yy1)),name);row.append({'name':name,'url':url,'alt':alt,'width':b-a})
        assert sum(t['width'] for t in row)==W
        rows.append(row)
    cut(40,596,[(0,CW,'hero',None,'Dream cathedral — Tocowan')])
    for i,(name,url) in enumerate(small):
        y=596+i*48;cut(y,y+48,[(0,233,f'side-{i+1}',url,name),(233,CW,f'arch-{i+1}',None,'Cathedral architecture')])
    cut(740,755,[(0,CW,'nav-transition',None,'Ornamental divider')])
    cut(755,905,[(0,260,'nav-left',None,'Left decoration'),(260,457,'01-anime',big[0][1],big[0][0]),(457,643,'02-manga',big[1][1],big[1][0]),(643,829,'03-history',big[2][1],big[2][0]),(829,CW,'nav-right',None,'Staircase')])
    # The central panels are expanded vertically so data stays legible at MAL width.
    im=art.crop((0,905,CW,1045)).resize((CW,263),RES);d=framed(im,(260,9,835,254),'#232139');center(d,548,30,'The celestial ledger',24)
    for i,(key,name) in enumerate([('completed','Completed'),('watching','Watching'),('mean_score','Mean score'),('episodes_watched','Episodes')]):
        x=278+(i%2)*271;y=52+(i//2)*70;d.rounded_rectangle((x,y,x+263,y+64),radius=7,fill='#34304c',outline='#77648a');v=stats.get(key);v='—' if v is None else f'{v:.2f}' if key=='mean_score' else f'{v:,}'
        center(d,x+131,y+23,v,29);center(d,x+131,y+47,name,15,MUTED,False)
    center(d,548,209,f"{stats['total_entries']} entries  ·  {stats['plan_to_watch']} planned  ·  {stats['dropped']} dropped",15,INK,False)
    center(d,548,233,mode,12,accent,False);section(im,'stats');rows.append([{'name':'stats','url':None,'alt':'Anime list statistics','width':W}])
    im=art.crop((0,1045,CW,1185)).resize((CW,330),RES);d=framed(im,(260,8,835,321),'#232139');center(d,548,31,'Recently updated',24)
    latest=updates[:4]
    for i,u in enumerate(latest):
        e=u.get('entry') or {};x=274+i*138;d.rounded_rectangle((x,54,x+132,277),radius=7,fill='#332d49',outline='#8a719e');poster=None if demo else cover(e)
        if poster:im.paste(poster,(x+14,63))
        else:
            d.rectangle((x+14,63,x+117,207),fill='#413958',outline=GOLD);center(d,x+66,123,'◇',32,accent);center(d,x+66,160,'Sample' if demo else 'No cover',12,MUTED,False)
        center(d,x+66,220,short(d,e.get('title'),124,14),14,INK,False)
        center(d,x+66,240,f"Ep {u.get('episodes_seen',0)}/{u.get('episodes_total') or '?'}",15,MUTED,False)
        center(d,x+66,260,short(d,(u.get('status') or 'Updated')+(f" · {u['score']}/10" if u.get('score') else ''),124,12),12,accent,False)
    if not latest:center(d,548,155,'No public updates returned',22)
    center(d,548,293,mode,12,accent,False);center(d,548,309,stamp+'  ·  Open history',12,MUTED,False)
    section(im,'recent');rows.append([{'name':'recent','url':LINKS[2][1],'alt':'Recently updated anime — open history','width':W}])
    # Music and lower reveal: same original art, genuine YouTube embed rather than drawn player.
    floor=Image.new('RGB',(W,70),'#19182d');d=framed(floor,(3,3,W-4,66),'#272239');center(d,396,35,'The music chamber',20);d.polygon([(55,22),(59,31),(68,35),(59,39),(55,48),(51,39),(42,35),(51,31)],outline=GOLD);d.polygon([(737,22),(741,31),(750,35),(741,39),(737,48),(733,39),(724,35),(733,31)],outline=GOLD);save(floor,'floor')
    rows.append([{'name':'floor','url':None,'alt':'Music chamber','width':W}])
    stage=Image.new('RGB',(W,355),'#000000');l=art.crop((285,275,445,590)).resize((183,355),RES);r=art.crop((650,275,810,590)).resize((184,355),RES)
    for image,right in [(l,False),(r,True)]:
        shade=Image.new('L',image.size);sd=ImageDraw.Draw(shade)
        for x in range(image.width):
            v=int(255*max(0,(x/image.width-.67)/.33)**1.5) if not right else int(255*max(0,(.33-x/image.width)/.33)**1.5)
            sd.line((x,0,x,354),fill=min(255,v))
        image.paste((0,0,0),(0,0,*image.size),shade)
    save(l,'music-left');save(r,'music-right')
    annex=art.crop((0,1185,CW,1376)).resize((W,188),RES);d=framed(annex,(214,45,578,138),'#272239');center(d,396,70,'Until the next screening',23);center(d,396,105,'Thank you for visiting.',16,MUTED);save(annex,'annex')
    # Generate a real site and matching MAL BBCode. The hosted recent strip always links to history,
    # avoiding stale per-cover links on MAL when the art updates.
    def tag(t):
        image=f'<img src="{t["name"]}.png" alt="{html.escape(t["alt"])}" width="{t["width"]}">'
        return f'<a style="flex:{t["width"]}" href="{html.escape(t["url"])}" target="_blank" rel="noopener">{image}</a>' if t['url'] else f'<div style="flex:{t["width"]}">{image}</div>'
    art_html=''.join('<div class="strip">'+''.join(tag(t) for t in row)+'</div>' for row in rows)
    entries=[]
    for u in latest:
        e=u['entry']; ident=e.get('id');entries.append({'title':e.get('title'),'url':f'https://myanimelist.net/anime/{ident}' if isinstance(ident,int) else LINKS[2][1],'progress':f"Ep {u.get('episodes_seen',0)}/{u.get('episodes_total') or '?'}"})
    template='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Tocowan — Dream Cathedral</title><style>*{box-sizing:border-box}body{margin:0;background:#100e20;color:#f5e6d3;font:15px system-ui}main{max-width:792px;margin:18px auto;padding:0 6px}h1,h2{font-family:Georgia;font-weight:normal}h1{font-size:23px;margin:0 0 8px}p,small{color:#c7bdd9;line-height:1.55}.art{max-height:1000px;overflow:hidden}.art.expanded{max-height:none}.strip{display:flex;width:100%;margin:0;padding:0}.strip>*{min-width:0;display:block}.strip img{display:block;width:100%;height:auto}.strip a:hover,.strip a:focus-visible{outline:2px solid #f1d39c;outline-offset:-3px;z-index:2;filter:brightness(1.08)}button{background:#302843;border:1px solid #c5a778;color:#f5e6d3;padding:10px 16px;cursor:pointer;font:inherit}#expand{width:100%;margin:0 0 16px}.video{background:#000;display:grid;grid-template-columns:183fr 425fr 184fr;align-items:stretch}.video img{width:100%;display:block}.video .screen{display:grid;place-items:center;min-width:0;aspect-ratio:425/355}.video iframe{width:100%;height:100%;border:0}.tools{background:#1b182c;padding:16px;border:1px solid #786488;margin-top:12px}textarea,input{width:100%;padding:10px;border:1px solid #77648a;background:#100e20;color:#f5e6d3;font:13px monospace}textarea{height:180px}a{color:#dac7ef}#recent-links{display:grid;gap:6px;margin:10px 0}#recent-links a{text-decoration:none;border-bottom:1px solid #54466b;padding:6px}</style></head><body><main><h1>Dream Cathedral</h1><p>Working MAL profile edition · MODE · STAMP. The artwork below uses real links; the browser preview imitates MAL’s collapsed About Me.</p><div id="art" class="art">ART<div class="video"><img src="music-left.png" alt=""><div class="screen"><button id="play">Play music</button></div><img src="music-right.png" alt=""></div><div class="strip"><div style="flex:1"><img src="annex.png" alt="Thank you for visiting"></div></div></div><button id="expand" aria-expanded="false">Show more ▾</button><div class="tools"><h2>Latest anime links</h2><p>These individual title links update on this hosted page. The MAL artwork links to your history, so it never points to an old title.</p><div id="recent-links"></div><h2>MAL BBCode</h2><p>Paste into Classic About Me after saving your old code. The images are refreshed by the existing workflow.</p><input id="base" aria-label="Published URL" value="https://tocomania.github.io/mal-profile-lab/"><textarea id="code" readonly aria-label="BBCode"></textarea><button id="copy">Copy BBCode</button><p><small>Data updates on successful scheduled builds; MAL caching may delay changes. Demo data is labeled. Weekday accent follows Stockholm time.</small></p></div></main><script>const rows=ROWJSON, latest=LATESTJSON;const base=document.querySelector('#base'),code=document.querySelector('#code');if(location.protocol==='https:')base.value=new URL('.',location.href).href;function generate(){const b=base.value.trim().replace(/\\/+$/,'');if(!/^https:\\/\\/[^\\s\\[\\]]+$/.test(b)){code.value='Enter the HTTPS site URL';return;}const img=n=>'[img]'+b+'/'+n+'.png[/img]';const tile=t=>t.url?'[url='+t.url+']'+img(t.name)+'[/url]':img(t.name);code.value='[center]'+rows.map(r=>r.map(tile).join('')).join('\\n')+'\\n'+img('music-left')+'[yt]mp9JRrFs0ow[/yt]'+img('music-right')+'\\n'+img('annex')+'[/center]';}base.oninput=generate;generate();document.querySelector('#copy').onclick=async()=>{try{await navigator.clipboard.writeText(code.value);document.querySelector('#copy').textContent='Copied';}catch{code.select();document.execCommand('copy');}};document.querySelector('#expand').onclick=e=>{const b=document.querySelector('#art').classList.toggle('expanded');e.target.textContent=b?'Show less ▴':'Show more ▾';e.target.setAttribute('aria-expanded',b);};document.querySelector('#play').onclick=e=>{let f=document.createElement('iframe');f.src='https://www.youtube-nocookie.com/embed/mp9JRrFs0ow?rel=1';f.title='Music chamber';f.allow='encrypted-media; picture-in-picture';f.allowFullscreen=true;e.target.replaceWith(f);};for(const item of latest){let a=document.createElement('a');a.href=item.url;a.target='_blank';a.rel='noopener';a.textContent=item.title+' — '+item.progress;document.querySelector('#recent-links').append(a);}</script></body></html>'''
    safe=lambda x:json.dumps(x,ensure_ascii=True).replace('<','\\u003c')
    page=template.replace('MODE',html.escape(mode)).replace('STAMP',html.escape(stamp)).replace('ART',art_html,1).replace('ROWJSON',safe(rows)).replace('LATESTJSON',safe(entries))
    import re
    page=re.sub(r'src="([\w-]+\.png)"',lambda m:'src="'+PREFIX+m.group(1)+'"',page)
    page=page.replace("b+'/'+n+'.png[/img]'","b+'/' + '"+PREFIX+"'+n+'.png[/img]'")
    (OUT/'index.html').write_text(page,encoding='utf-8')
    base='https://tocomania.github.io/mal-profile-lab/'
    def bimg(n):return '[img]'+base+PREFIX+n+'.png[/img]'
    def btile(t):return '[url='+t['url']+']'+bimg(t['name'])+'[/url]' if t['url'] else bimg(t['name'])
    bb='[center]'+'\n'.join(''.join(btile(t) for t in row) for row in rows)+'\n'+bimg('music-left')+'[yt]mp9JRrFs0ow[/yt]'+bimg('music-right')+'\n'+bimg('annex')+'[/center]'
    (OUT/'cathedral-v2-bbcode.txt').write_text(bb,encoding='utf-8')
    if demo:
        import re
        standalone=re.sub(r'src="([\w-]+\.png)"',lambda m:'src="data:image/png;base64,'+base64.b64encode((OUT/m.group(1)).read_bytes()).decode()+'"',page)
        Path('preview.html').write_text(standalone,encoding='utf-8')
    # Local QA composite; the production site uses actual linked slices instead.
    stacked=[]
    for row in rows:
        pieces=[Image.open(OUT/(PREFIX+t['name']+'.png')) for t in row];assert len({p.height for p in pieces})==1
        strip=Image.new('RGB',(W,pieces[0].height));x=0
        for piece in pieces:strip.paste(piece,(x,0));x+=piece.width
        assert x==W;stacked.append(strip)
    stage.paste(l,(0,0));stage.paste(r,(608,0));sd=ImageDraw.Draw(stage);center(sd,395,177,'▶  YouTube player',20);stacked.extend([stage,annex]);preview=Image.new('RGB',(W,sum(s.height for s in stacked)));y=0
    for s in stacked:preview.paste(s,(0,y));y+=s.height
    if demo:preview.save('layout-preview.jpg',quality=92)
    print(f'Generated {len(list(OUT.glob("*.png")))} PNGs, {mode}, {stamp}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--demo',action='store_true');build(p.parse_args().demo)
