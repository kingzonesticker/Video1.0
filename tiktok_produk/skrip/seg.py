from PIL import Image, ImageFilter, ImageDraw
import numpy as np
c=Image.open('crop.jpg').convert('RGB')
W,H=c.size
a=np.asarray(c).astype(int); r,g,b=a[...,0],a[...,1],a[...,2]
lum=(r+g+b)/3; d=g-r
strict=((d<16)&(lum>70))|((r-g)>25)
def toimg(m): return Image.fromarray((m*255).astype(np.uint8))
def flood_keep(mask_img, seeds):
    m=mask_img.copy()
    for s in seeds:
        if m.getpixel(s)==255: ImageDraw.floodfill(m,s,128)
    return np.asarray(m)==128
# plates: opening then flood from centers
sm=toimg(strict).filter(ImageFilter.MinFilter(25)).filter(ImageFilter.MaxFilter(25))
plates=flood_keep(sm,[(1800,600),(1800,1350)])
# fill holes in plates except key holes: close a bit
pl=toimg(plates).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
plates=np.asarray(pl)>128
# chain region: thick polylines
reg=Image.new('L',(W,H),0); dr=ImageDraw.Draw(reg)
dr.line([(430,370),(500,500),(600,560),(700,650),(900,710)],fill=255,width=140,joint='curve')
dr.line([(410,1190),(560,1310),(680,1400),(760,1490),(900,1520)],fill=255,width=140,joint='curve')
chain=strict&(np.asarray(reg)>0)
chain=flood_keep(toimg(chain),[])  # placeholder
# chain: keep components of significant size via flood from many seeds = all pixels on polyline centre
cm=toimg(strict&(np.asarray(reg)>0))
cen=Image.new('L',(W,H),0); ImageDraw.Draw(cen).line([(430,370),(500,500),(600,560),(700,650),(900,710)],fill=255,width=30); ImageDraw.Draw(cen).line([(410,1190),(560,1310),(680,1400),(760,1490),(900,1520)],fill=255,width=30)
cenA=np.asarray(cen)>0
seeds=[(int(x),int(y)) for y,x in zip(*np.nonzero(cenA&np.asarray(cm).astype(bool)))][::7]
chain=flood_keep(cm,seeds)
# rings: elliptical annulus
yy,xx=np.mgrid[0:H,0:W]
def ann(cx,cy,rx,ry,i,o):
    rr=np.sqrt(((xx-cx)/rx)**2+((yy-cy)/ry)**2)
    return (rr>i)&(rr<o)
band=ann(303,305,258,265,0.80,1.0)|ann(288,1062,252,272,0.80,1.0)
ring=band&(lum>65)
ring=np.asarray(toimg(ring).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5)))>128
ring=ring&band
hw=(chain|ring)&~plates
alpha=plates|hw
np.save('plates.npy',plates); np.save('hw.npy',hw)
toimg(alpha).resize((W//3,H//3)).save('alpha_prev.png')
# preview on white
A=toimg(alpha).filter(ImageFilter.GaussianBlur(1.2))
bg=Image.new('RGB',(W,H),(255,255,255)); bg.paste(c,(0,0),A); bg.resize((W//3,H//3)).save('prev.png')
# ---- colour clean-up and export RGBA cutout
out=a.astype(float)
# hardware: neutral silver
L=0.3*r+0.59*g+0.11*b
for i,t in enumerate((1.0,1.01,1.04)):
    out[...,i]=np.where(hw, np.clip(L*1.12*t+8,0,255), out[...,i])
# plates: lift whites, keep pink
gains=np.array([246/209,246/210,246/202])
lv=np.clip(out*gains,0,255)
mean=lv.mean(axis=2,keepdims=True)
lv=np.clip(mean+(lv-mean)*1.18,0,255)
out=np.where(hw[...,None],out,lv)
A=Image.fromarray(np.maximum(np.asarray(toimg(plates).filter(ImageFilter.MinFilter(3))),np.asarray(toimg(hw)))).filter(ImageFilter.GaussianBlur(1.3))
rgba=Image.fromarray(out.astype(np.uint8)).convert('RGBA'); rgba.putalpha(A)
bb=A.getbbox(); rgba=rgba.crop(bb); rgba.save('cutout.png')
bg=Image.new('RGB',rgba.size,(255,255,255)); bg.paste(rgba,(0,0),rgba); bg.resize((rgba.width//3,rgba.height//3)).save('prev2.png')
print(rgba.size)
