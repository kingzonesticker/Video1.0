from PIL import Image, ImageDraw, ImageFilter, ImageFont
import math, sys, os
OUT=sys.argv[1]; os.makedirs(OUT,exist_ok=True)
FD="/usr/share/fonts/opentype/inter/"
F=lambda n,s: ImageFont.truetype(FD+n,s)
BLACK=lambda s:F("InterDisplay-Black.otf",s); BOLD=lambda s:F("Inter-Bold.otf",s)
SEMI=lambda s:F("Inter-SemiBold.otf",s); MED=lambda s:F("Inter-Medium.otf",s)
PINK=(236,92,140); DEEP=(196,52,104); INK=(58,30,46); SOFT=(255,226,236)
S=2  # supersample
N=1200*S
cut=Image.open('cutout.png')

def grad(w,h,top,bot):
    g=Image.new('RGB',(1,h))
    for y in range(h):
        t=y/(h-1); g.putpixel((0,y),tuple(int(top[i]+(bot[i]-top[i])*t) for i in range(3)))
    return g.resize((w,h))

def heart(d,cx,cy,size,fill):
    pts=[]
    for i in range(200):
        t=2*math.pi*i/200
        x=16*math.sin(t)**3; y=13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t)
        pts.append((cx+x*size/32, cy-y*size/32))
    d.polygon(pts,fill=fill)

def deco_hearts(img,items,color):
    lay=Image.new('RGBA',img.size,(0,0,0,0)); d=ImageDraw.Draw(lay)
    for cx,cy,s,a in items: heart(d,cx*S,cy*S,s*S,color+(a,))
    img.alpha_composite(lay)

def place_product(img,width,cx,cy,angle=0):
    p=cut.resize((width*S,int(width*S*cut.height/cut.width)),Image.LANCZOS)
    if angle: p=p.rotate(angle,resample=Image.BICUBIC,expand=True)
    x=cx*S-p.width//2; y=cy*S-p.height//2
    pad=90*S
    A=Image.new('L',(p.width+2*pad,p.height+2*pad),0); A.paste(p.getchannel('A').point(lambda v:int(v*0.30)),(pad,pad))
    sh=Image.new('RGBA',A.size,(120,30,70,0)); sh.putalpha(A.filter(ImageFilter.GaussianBlur(22*S)))
    img.alpha_composite(sh,(max(0,x-pad+10*S),y-pad+26*S)) if x-pad+10*S>=0 else img.alpha_composite(sh.crop((pad-x-10*S,0,sh.width,sh.height)),(0,y-pad+26*S))
    img.alpha_composite(p,(x,y))

def ctext(d,y,text,font,fill,cx=600):
    w=d.textlength(text,font=font); d.text((cx*S-w/2,y*S),text,font=font,fill=fill)

def pill(d,x,y,w,h,fill,outline=None):
    d.rounded_rectangle([x*S,y*S,(x+w)*S,(y+h)*S],radius=h*S//2,fill=fill,outline=outline,width=3*S if outline else 0)

def check(d,cx,cy,r,bg,fg):
    d.ellipse([(cx-r)*S,(cy-r)*S,(cx+r)*S,(cy+r)*S],fill=bg)
    d.line([((cx-r*.45)*S,cy*S),((cx-r*.1)*S,(cy+r*.38)*S),((cx+r*.5)*S,(cy-r*.4)*S)],fill=fg,width=int(r*.32*S),joint='curve')

def save(img,name):
    img.convert('RGB').resize((1200,1200),Image.LANCZOS).save(os.path.join(OUT,name),quality=93)

# ---------- 1. main image
img=grad(N,N,(255,247,250),(255,214,228)).convert('RGBA')
deco_hearts(img,[(90,120,110,40),(1110,170,80,45),(1080,1040,140,35),(120,1000,70,40),(1000,330,40,60),(180,330,34,60)],(242,120,160))
d=ImageDraw.Draw(img)
pill(d,410,70,380,58,PINK); ctext(d,82,"CUSTOM NAMA",BOLD(30*S),(255,255,255))
ctext(d,150,"Keychain Nama Sendiri",BLACK(78*S),INK)
ctext(d,250,"Tulis nama anda — kami siapkan untuk anda",MED(32*S),(120,70,95))
place_product(img,1040,600,650)
items=["Nama ikut pilihan","Lengkap ring & rantai","Cetakan 3D kemas"]
f=SEMI(26*S); x0=60; gap=18
ws=[d.textlength(t,font=f)/S+92 for t in items]; tot=sum(ws)+gap*2; x=600-tot/2
for t,w in zip(items,ws):
    pill(d,x,1060,w,72,(255,255,255),outline=(246,170,196)); check(d,x+38,1096,18,PINK,(255,255,255))
    d.text(((x+66)*S,1080*S),t,font=f,fill=INK); x+=w+gap
save(img,"01_gambar_utama.jpg")

# ---------- 2. promo / gift image
img=grad(N,N,(244,96,146),(206,58,112)).convert('RGBA')
deco_hearts(img,[(100,110,120,40),(1100,140,90,45),(1100,980,160,35),(90,1080,90,40),(960,90,40,70),(250,250,30,70)],(255,255,255))
d=ImageDraw.Draw(img)
ctext(d,70,"HADIAH COMEL",BLACK(96*S),(255,255,255))
ctext(d,180,"dengan nama orang tersayang",SEMI(40*S),(255,224,236))
# white card behind product
d.rounded_rectangle([70*S,270*S,1130*S,930*S],radius=48*S,fill=(255,255,255,255))
place_product(img,960,600,600)
d=ImageDraw.Draw(img)
ctext(d,965,"Sesuai untuk",MED(32*S),(255,224,236))
tags=["Hari Jadi","Doorgift","Kawan Baik","Keluarga"]
f=BOLD(30*S); ws=[d.textlength(t,font=f)/S+56 for t in tags]; tot=sum(ws)+16*3; x=600-tot/2
for t,w in zip(tags,ws):
    pill(d,x,1020,w,66,(255,255,255)); d.text(((x+28)*S,1037*S),t,font=f,fill=DEEP); x+=w+16
ctext(d,1118,"Tempah sekarang!",BLACK(44*S),(255,255,255))
save(img,"02_gambar_hadiah.jpg")

# ---------- 3. how to order
img=grad(N,N,(255,250,252),(255,230,239)).convert('RGBA')
deco_hearts(img,[(1110,110,90,40),(80,1110,110,35)],(242,120,160))
d=ImageDraw.Draw(img)
ctext(d,70,"Cara Tempah",BLACK(84*S),INK)
ctext(d,175,"Mudah, 3 langkah sahaja",MED(34*S),(150,80,110))
place_product(img,760,600,450)
steps=[("1","Tekan Beli","Pilih kuantiti yang anda mahu"),
       ("2","Hantar Nama","Tulis nama dalam nota atau chat kami"),
       ("3","Kami Cetak & Pos","Disiapkan dengan kemas, terus ke rumah")]
y=740
for n,t,s in steps:
    d.rounded_rectangle([110*S,y*S,1090*S,(y+130)*S],radius=32*S,fill=(255,255,255,255),outline=(248,190,210),width=3*S)
    d.ellipse([140*S,(y+25)*S,220*S,(y+105)*S],fill=PINK)
    nf=BLACK(46*S); w=d.textlength(n,font=nf); d.text((180*S-w/2,(y+36)*S),n,font=nf,fill=(255,255,255))
    d.text((250*S,(y+24)*S),t,font=BOLD(40*S),fill=INK)
    d.text((250*S,(y+76)*S),s,font=MED(28*S),fill=(130,90,110))
    y+=148
save(img,"03_cara_tempah.jpg")
print("ok")
