from pathlib import Path
import argparse, io, random, math
import numpy as np
from PIL import Image, ImageOps, ImageEnhance, ImageFilter, ImageDraw, ImageFont
from scipy.optimize import linear_sum_assignment
import cairosvg
import cv2
ROOT=Path(__file__).resolve().parents[1]; A=ROOT/'assets'; W,H=300,340
p=argparse.ArgumentParser(); p.add_argument('--photo',type=Path); p.add_argument('--mask',type=Path); p.add_argument('--crop',nargs=4,type=int); args=p.parse_args()

def dither(im):
    a=np.asarray(im,dtype=float).copy()/255; out=np.zeros_like(a,dtype=bool)
    for y in range(H):
        s=1 if y%2==0 else -1
        for x in (range(W) if s==1 else range(W-1,-1,-1)):
            v=a[y,x]; q=v>=.5; out[y,x]=q; e=v-int(q)
            for dx,dy,k in [(s,0,7),(-s,1,3),(0,1,5),(s,1,1)]:
                if 0<=x+dx<W and y+dy<H:a[y+dy,x+dx]+=e*k/16
    return out

def portrait():
    if not args.photo:return None,None
    im=ImageOps.exif_transpose(Image.open(args.photo)).convert('RGB'); box=tuple(args.crop) if args.crop else None
    if box:im=im.crop(box)
    im=ImageOps.fit(im,(W,H),centering=(.5,.42)); rgb=np.asarray(im)
    if args.mask:
        mask=Image.open(args.mask).convert('L'); mask=mask.crop(box) if box else mask; mask=np.asarray(ImageOps.fit(mask,(W,H),centering=(.5,.42)))>127
    else:
        m=np.zeros((H,W),np.uint8); cv2.grabCut(rgb,m,(9,4,W-18,H-5),np.zeros((1,65),np.float64),np.zeros((1,65),np.float64),5,cv2.GC_INIT_WITH_RECT); mask=(m==1)|(m==3)
    gray=ImageOps.autocontrast(ImageOps.grayscale(im),cutoff=1); gray=ImageEnhance.Contrast(gray).enhance(1.3).filter(ImageFilter.UnsharpMask(radius=3,percent=140))
    return dither(gray)&mask,dither(ImageOps.invert(gray))&mask

def logo(name):
    if name=='glyph':
        im=Image.new('L',(240,240)); d=ImageDraw.Draw(im); font=ImageFont.truetype('DejaVuSansMono-Bold.ttf',230); d.text((120,120),'>',font=font,fill=255,anchor='mm'); a=np.asarray(im)>100
    else:
        im=Image.open(io.BytesIO(cairosvg.svg2png(url=str(A/'logos'/f'{name}.svg'),output_width=240,output_height=240))).convert('RGBA'); a=np.asarray(im)[:,:,3]>100
    y,x=np.where(a); pts=np.column_stack([x+30,y+50]); rng=np.random.default_rng(42); return pts[rng.choice(len(pts),750,replace=False)]

def match(a,b):
    _,j=linear_sum_assignment(((a[:,None,:]-b[None,:,:])**2).sum(2)); return b[j]

def path(points):
    rows={}
    for x,y in points:rows.setdefault(int(y),[]).append(int(x))
    chunks=[]
    for y,xs in sorted(rows.items()):
        xs=sorted(set(xs)); start=prev=xs[0]
        for x in xs[1:]+[10000]:
            if x!=prev+1:chunks.append(f'M{start} {y}h{prev-start+1}v1h-{prev-start+1}z');start=x
            prev=x
    return ''.join(chunks)

portraits=portrait(); logos=[logo(n) for n in ['react','glyph','node']]; rng=np.random.default_rng(17)
for theme,mask in zip(['dark','light'],portraits):
    dark=theme=='dark'; bg,panel,ink,muted,line,accent=('#0A101F','#101A2B','#E5EEF8','#95A8BF','#263750','#68E3CE') if dark else ('#F5F8FC','#FFFFFF','#18283B','#52667B','#D4DFEA','#087C72')
    # 3 + 3*2 + 4*1.3 = 14.2 seconds
    if mask is not None:
        yy,xx=np.where(mask); pts=np.column_stack([xx,yy]); start=pts[rng.choice(len(pts),750,replace=len(pts)<750)] if len(pts) else logos[0]; remaining=pts
    else:start=logos[0];remaining=np.empty((0,2),int)
    r=match(start,logos[0]); g=match(r,logos[1]); n=match(g,logos[2]); states=[start,start,r,r,g,g,n,n,start]; times=[0,3,4.3,6.3,7.6,9.6,10.9,12.9,14.2]; kt=';'.join(str(round(t/14.2,7)) for t in times)
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="610" viewBox="0 0 1180 610" role="img" aria-label="Miguel Alvares Vitorino developer profile"><style>@media(prefers-reduced-motion:reduce){{.moving{{display:none}}.still{{display:inline}}}} .still{{display:none}} @media(prefers-reduced-motion:reduce){{.still{{display:inline}}}}</style><rect width="1180" height="610" rx="20" fill="{bg}"/><rect x="12" y="12" width="1156" height="586" rx="15" fill="none" stroke="{line}"/><path d="M12 65H1168" stroke="{line}"/>']
    for i,c in enumerate(['#F87171','#FBBF24','#34D399']):parts.append(f'<circle cx="{38+i*22}" cy="39" r="5" fill="{c}"/>')
    def text(x,y,t,size=19,color=ink,weight=400):return f'<text x="{x}" y="{y}" font-family="ui-monospace,Consolas,monospace" font-size="{size}" font-weight="{weight}" fill="{color}">{t}</text>'
    parts += [text(110,45,'profile.sh -live',17,muted),text(1010,45,'● ONLINE',15,accent),f'<rect x="30" y="85" width="425" height="493" rx="12" fill="{panel}" stroke="{line}"/><rect x="65" y="103" width="355" height="391" rx="7" fill="none" stroke="{line}"/>',f'<g transform="translate(79 112) scale(1.09)" fill="{accent}" shape-rendering="crispEdges">']
    if len(remaining):
        # random interleaving 60 intro cohorts, independent 94 spatial drift bands
        order=rng.permutation(len(remaining)); groups=np.empty(len(remaining),int);groups[order]=np.arange(len(remaining))%60
        bands=(remaining[:,1]*94//H).clip(0,93)
        parts.append('<g class="moving">')
        for b in range(94):
            dx=int(rng.integers(-28,29)); dy=int(rng.integers(-18,19)); parts.append(f'<g><animateTransform attributeName="transform" type="translate" values="0 0;0 0;{dx} {dy};{dx} {dy};0 0" keyTimes="0;0.2112676;0.3028169;0.9084507;1" begin="3.2s" dur="14.2s" repeatCount="indefinite"/><animate attributeName="opacity" values="1;1;0;0;1" keyTimes="0;0.2112676;0.3028169;0.9084507;1" begin="3.2s" dur="14.2s" repeatCount="indefinite"/>')
            for j in range(60):
                q=remaining[(bands==b)&(groups==j)]
                if len(q):parts.append(f'<path d="{path(q)}" opacity="0"><animate attributeName="opacity" from="0" to="1" begin="{j*2/60:.3f}s" dur="1.2s" fill="freeze"/></path>')
            parts.append('</g>')
        parts.append('</g>')
    parts.append(f'<path class="still" d="{path(remaining if len(remaining) else start)}"/>')
    parts.append('<g class="moving">')
    for i in range(750):
        x,y=start[i]; vx=';'.join(str(int(s[i,0])) for s in states); vy=';'.join(str(int(s[i,1])) for s in states)
        parts.append(f'<rect x="{x}" y="{y}" width="1.5" height="1.5" opacity="{0 if len(remaining) else 1}"><animate attributeName="x" values="{vx}" keyTimes="{kt}" begin="3.2s" dur="14.2s" repeatCount="indefinite"/><animate attributeName="y" values="{vy}" keyTimes="{kt}" begin="3.2s" dur="14.2s" repeatCount="indefinite"/>'+ (f'<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;0.2112676;0.3028169;0.9084507;1" begin="3.2s" dur="14.2s" repeatCount="indefinite"/>' if len(remaining) else '')+'</rect>')
    parts += ['</g></g>',text(48,526,'MIGUEL ALVARES VITORINO',23,ink,700),text(48,551,'Full-Stack Developer | Frontend &amp; Web',15,muted),text(490,111,'$ whoami',19,accent),text(490,149,'Miguel Alvares Vitorino',32,ink,700),text(490,180,'Full-Stack Developer | Frontend &amp; Web',20,muted),text(490,218,'Franca, Brasil  /  Ensino Médio Completo',17,muted),text(490,259,'$ stack --list',19,accent)]
    for i,(label,value) in enumerate([('TOOLCHAIN','VS Code · Git · GitHub · Docker · Cursor · npm'),('LANGUAGES','JavaScript · TypeScript · Java · SQL'),('FRONTEND','React · Next.js · Tailwind CSS · HTML5/CSS3'),('BACKEND','Node.js · REST APIs'),('DATABASE','PostgreSQL · Firebase'),('INFRA','Docker · Coolify · Firebase · Vercel · CI/CD')]):
        y=296+i*36; parts.extend([text(490,y,label,15,accent,700),text(625,y,value,16,ink)])
    parts += [f'<path d="M490 505H1140" stroke="{line}"/>',text(490,542,'$ status',18,accent),text(490,570,'Building + Developing + Shipping',21,ink,700),'</svg>']; (A/f'{theme}.svg').write_text(''.join(parts))
