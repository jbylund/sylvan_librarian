import sys, os, json, numpy as np
SP="SCRATCHPAD"
sys.path.insert(0,SP); os.chdir(SP)
import build_templates as B
from PIL import Image, ImageDraw
DEPTH=80
BKS=[["2015","black",(),"artifact","none",True],["2015","black",(),"W","none",False],
     ["2015","black",(),"U","pt",False],["2015","black",(),"R","pt",True],
     ["2015","black",(),"land","none",False],["2015","black",(),"multicolor","none",False]]
rep={}; tiles=[]
for bk in BKS:
    slug=f"2015_{bk[3]}_{bk[4]}_{'stamp' if bk[5] else 'nostamp'}"
    o=B.build(bk,f"bk_{slug}",depth=DEPTH)
    raw,fix=o["raw"],o["blank"]
    lifts=[];gf=[];ge=[];er=0
    for name,g in B.BARS_2015.items():
        y0,y1=g["y0"]+B.ROW_INSET+1,g["y1"]-B.ROW_INSET-1
        L,R=B.trace(raw.mean(2),y0,y1,g["xa"],g["xb"])
        lo=int(round(np.median(L)))+3
        lifts.append(float(fix[y0:y1,lo:lo+6].mean()-raw[y0:y1,lo:lo+6].mean()))
        gf.append(float(B.ghost_profile(fix,y0,y1,66,684).mean()))
        ge.append(float(B.ghost_profile(fix,g["y0"]+1,g["y0"]+B.ROW_INSET+1,100,500).mean()))
        ge.append(float(B.ghost_profile(fix,g["y1"]-B.ROW_INSET-1,g["y1"]-1,100,500).mean()))
        for xs in (slice(g["xa"]-10,g["xa"]+11), slice(g["xb"]-10,g["xb"]+11)):
            er+=int(((raw[:,xs].mean(2)<110)&(fix[:,xs].mean(2)>200)).sum())
    rep[slug]=dict(donors=o["n"], bevel_lift=round(float(np.mean(lifts)),2),
                   ghost_filled=round(float(np.mean(gf)),2), ghost_edge=round(float(np.mean(ge)),2),
                   rule_erased_px=er)
    print(f"  {slug:30s} n={o['n']:3d}  bevel {rep[slug]['bevel_lift']:+5.2f}  "
          f"ghost filled {rep[slug]['ghost_filled']:.2f}  edge {rep[slug]['ghost_edge']:.2f}  "
          f"rule erased {er:3d}", flush=True)
    np.save(f"tmpl_{slug}.npy",fix)
    Image.fromarray(np.clip(fix,0,255).astype(np.uint8)).save(f"tmpl_{slug}.png")
    tiles.append((slug,fix))
    if bk[3]=="W":
        ts=[Image.fromarray(np.clip(x[46:112,30:140],0,255).astype(np.uint8)) for x in (raw,fix)]
        ts=[t.resize((t.width*7,t.height*7),Image.NEAREST) for t in ts]
        cv=Image.new("RGB",(sum(t.width+6 for t in ts)-6,ts[0].height),(40,40,40)); x=0
        for t in ts: cv.paste(t,(x,0)); x+=t.width+6
        cv.save("cap_corner_fix_W.png")
    if bk[3]=="R":
        for nm,crop in (("type",(slice(582,646),slice(30,140))),("title",(slice(46,112),slice(30,140)))):
            ts=[Image.fromarray(np.clip(x[crop],0,255).astype(np.uint8)) for x in (raw,fix)]
            ts=[t.resize((t.width*6,t.height*6),Image.NEAREST) for t in ts]
            cv=Image.new("RGB",(sum(t.width+6 for t in ts)-6,ts[0].height),(40,40,40)); x=0
            for t in ts: cv.paste(t,(x,0)); x+=t.width+6
            cv.save(f"cap_final_{nm}.png")
    if bk[3]=="artifact":
        ch=(np.abs(raw-fix).mean(2)>0.5)
        ov=np.asarray(Image.fromarray(np.clip(fix,0,255).astype(np.uint8)).convert("RGB")).copy()
        ov[ch]=(ov[ch]*0.5+np.array([255,40,40])*0.5).astype(np.uint8)
        im=Image.fromarray(ov); d=ImageDraw.Draw(im)
        d.text((58,118),"RED = the only pixels the template build modifies",fill=(255,40,40))
        y0,y1,x0,x1=B.TEXTBOX_2015
        d.rectangle([x0,y0,x1,y1],outline=(0,190,255),width=2)
        d.text((x0+5,y0+4),"text box - NOT modified",fill=(0,190,255))
        im.save("inpaint_bounds.png")
json.dump(rep,open("template_report.json","w"),indent=1)
CW,CH=320,447
cv=Image.new("RGB",(3*(CW+10)-10,2*(CH+22)-22),(247,248,247)); d=ImageDraw.Draw(cv)
for i,(slug,img) in enumerate(tiles):
    x=(i%3)*(CW+10); y=(i//3)*(CH+22)
    cv.paste(Image.fromarray(np.clip(img,0,255).astype(np.uint8)).resize((CW,CH),Image.LANCZOS),(x,y))
    d.text((x+3,y+CH+4),slug,fill=(30,30,30))
cv.save("templates_contact.png")
print("\ndone")
