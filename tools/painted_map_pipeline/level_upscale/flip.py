"""FLIP PAGE, THIS PC: look at every redrawn spot before pasting: pass 1 vs the redraw pasted in (as paste.py does it),
and for large tiles both ways (bigger, shrink). Writes <work>/flip/ (JPEGs + index.html) and opens it.
    python -X utf8 -I flip.py <work folder> <pass-1 map PNG>
Keys on the page: Space flips pass 1 / new; 1 pass 1, 2 new (bigger), 3 shrink; O outline on/off; arrows previous / next."""
import json, os, sys, webbrowser
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import TILE, MASK_MARGIN, MASK_FEATHER

Image.MAX_IMAGE_PIXELS = None
work, pass1 = sys.argv[1], sys.argv[2]
plan = json.load(open(os.path.join(work, "plan_approved.json")))
R, OUT = os.path.join(work, "refined"), os.path.join(work, "flip")
os.makedirs(OUT, exist_ok=True)
full = Image.open(pass1).convert("RGB")
spots = []
for t in plan["tiles"]:
    w, h = t.get("w", TILE), t.get("h", TILE)
    before = full.crop((t["x"], t["y"], t["x"] + w, t["y"] + h))
    m = Image.new("L", (w, h), 0); d = ImageDraw.Draw(m); lines = []
    for o in t["objects"]:
        if o.get("outline"):
            pts = [(x - t["x"], y - t["y"]) for x, y in o["outline"]]
        else:
            b = o["box"]; pts = [(b[0] - t["x"] - MASK_MARGIN, b[1] - t["y"] - MASK_MARGIN), (b[2] - t["x"] + MASK_MARGIN, b[1] - t["y"] - MASK_MARGIN),
                                 (b[2] - t["x"] + MASK_MARGIN, b[3] - t["y"] + MASK_MARGIN), (b[0] - t["x"] - MASK_MARGIN, b[3] - t["y"] + MASK_MARGIN)]
        d.polygon(pts, fill=255); lines.append([[round(x), round(y)] for x, y in pts])
    a = (np.asarray(m.filter(ImageFilter.GaussianBlur(MASK_FEATHER)), np.float32) / 255)[..., None]
    b0 = np.asarray(before, np.float32)
    views = {"pass1": before}
    for way, suffix in (("new", ""), ("shrink", "s")) if t.get("large") else (("new", ""),):
        p = os.path.join(R, t["name"] + suffix + ".png")
        if not os.path.exists(p):
            continue
        im = Image.open(p).convert("RGB")
        ref = np.asarray(im.resize((w, h), Image.LANCZOS) if im.size != (w, h) else im, np.float32)
        views[way] = Image.fromarray(np.clip(b0 * (1 - a) + ref * a, 0, 255).round().astype(np.uint8))
    for k, v in views.items():
        v.save(os.path.join(OUT, f"{t['name']}_{k}.jpg"), quality=90)
    spots.append({"name": t["name"], "w": w, "h": h, "large": bool(t.get("large")), "views": list(views),
                  "labels": sorted({o["label"] for o in t["objects"]}), "n": len(t["objects"]), "outlines": lines})
    print(t["name"], list(views), flush=True)

html = """<!DOCTYPE html><html><head><meta charset=utf-8><title>Flip: pass 1 vs redraw</title><style>
body{margin:0;background:#222;color:#ddd;font:14px sans-serif;display:flex;height:100vh}
#list{width:220px;overflow:auto;border-right:1px solid #444}#list div{padding:4px 8px;cursor:pointer}#list div.on{background:#456}
#main{flex:1;display:flex;flex-direction:column}#bar{padding:6px 10px;background:#333}#bar b{color:#fc6}
#wrap{flex:1;position:relative;overflow:hidden}#wrap img,#wrap svg{position:absolute;left:0;top:0;width:100%;height:100%;object-fit:contain}
</style></head><body><div id=list></div><div id=main><div id=bar></div><div id=wrap><img id=im><svg id=sv preserveAspectRatio="xMidYMid meet"></svg></div></div>
<script>const S=__SPOTS__;let i=0,v='new',ol=false;const L=document.getElementById('list');
S.forEach((s,k)=>{const d=document.createElement('div');d.textContent=s.name+' '+s.labels.join(',')+(s.large?' (LARGE)':'')+' x'+s.n;d.onclick=()=>{i=k;show()};L.appendChild(d)});
function show(){const s=S[i];if(!s.views.includes(v))v='new';document.getElementById('im').src=s.name+'_'+v+'.jpg';
const sv=document.getElementById('sv');sv.setAttribute('viewBox','0 0 '+s.w+' '+s.h);
sv.innerHTML=ol?s.outlines.map(p=>'<polygon points="'+p.map(q=>q.join(',')).join(' ')+'" fill=none stroke=#0ff stroke-width='+(s.w/400)+' />').join(''):'';
[...L.children].forEach((d,k)=>d.className=k==i?'on':'');L.children[i].scrollIntoView({block:'nearest'});
const names={pass1:'PASS 1 (before)',new:s.large?'NEW: bigger':'NEW (redraw pasted)',shrink:'NEW: shrink'};
document.getElementById('bar').innerHTML=(i+1)+'/'+S.length+'  <b>'+names[v]+'</b>  '+s.name+' '+s.labels.join(', ')+
'  &nbsp; | Space flip pass 1/new, 1 pass 1, 2 new'+(s.large?' (bigger), 3 shrink':'')+', O outline, arrows prev/next';}
document.onkeydown=e=>{const s=S[i];if(e.key==' '){v=v=='pass1'?'new':'pass1';e.preventDefault()}else if(e.key=='1')v='pass1';else if(e.key=='2')v='new';
else if(e.key=='3'&&s.views.includes('shrink'))v='shrink';else if(e.key=='o'||e.key=='O')ol=!ol;
else if(e.key=='ArrowDown'||e.key=='ArrowRight'){i=Math.min(S.length-1,i+1)}else if(e.key=='ArrowUp'||e.key=='ArrowLeft'){i=Math.max(0,i-1)}else return;show()};
S.sort((a,b)=>b.large-a.large);L.innerHTML='';S.forEach((s,k)=>{const d=document.createElement('div');d.textContent=s.name+' '+s.labels.join(',')+(s.large?' (LARGE)':'')+' x'+s.n;d.onclick=()=>{i=k;show()};L.appendChild(d)});show();
</script></body></html>"""
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(html.replace("__SPOTS__", json.dumps(spots)))
print("FLIP_DONE", len(spots), "spots ->", os.path.join(OUT, "index.html"))
webbrowser.open(os.path.join(OUT, "index.html"))
