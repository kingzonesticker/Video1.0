"""assemble shots with 8-frame dissolves, light grade, soft original music bed. usage: finish.py FRAMES_DIR OUT.mp4"""
import cv2,numpy as np,subprocess,sys,os,wave,tempfile
D,OUT=sys.argv[1:3];FPS=24;X=8;L=dict(A=60,B=80,C=60,D=64)
f=[];st=0
for s,n in L.items(): f.append((s,n,st));st+=n-X
N=st+X;assert N==240
yy,xx=np.mgrid[0:1920,0:1080].astype(np.float32);vg=1-.04*np.clip(((xx/1080-.5)**2+(yy/1920-.5)**2)*2,0,1)[...,None]
rng=np.random.default_rng(1)
def get(s,i):
    a=cv2.imread(f'{D}/{s}_{i:03d}.png').astype(np.float32)/255;b=cv2.GaussianBlur(a,(0,0),1.1);return a+(a-b)*.35
SR=48000;t=np.arange(SR*10)/SR;m=np.zeros((len(t),2))
def note(fr,t0,d,amp,pan=.5,kind='bell'):
    u=t-t0;on=u>=0;u=np.where(on,u,0)
    if kind=='bell': w=(np.sin(2*np.pi*fr*u)+.35*np.sin(4*np.pi*fr*u)*np.exp(-4*u)+.12*np.sin(2*np.pi*fr*5.4*u)*np.exp(-12*u))*np.exp(-u/d)*(1-np.exp(-u*300))
    else: w=sum(np.sin(2*np.pi*fr*q*u+p) for q,p in((1,0),(1.003,1),(.997,2),(2,.5)))/4*np.clip(u/.7,0,1)*np.clip((d-u)/.9,0,1)
    w=w*on*amp;m[:,0]+=w*(1-pan)**.5;m[:,1]+=w*pan**.5
hz=lambda k:440*2**((k-69)/12)
for i,ch in enumerate([(53,60,64,69),(55,62,67,71),(57,60,64,67),(53,60,65,69)]):
    for j,k in enumerate(ch): note(hz(k),i*2.4-.1 if i else 0,3.4,.07,.3+.13*j,'pad')
    for j,k in enumerate((ch[1],ch[2],ch[3],ch[2]+12,ch[3],ch[1]+12)): note(hz(k+12),i*2.4+j*.4+.1,.7,.085,.25+.1*j)
note(hz(77),9.2,1.0,.1);note(hz(84),9.3,1.0,.08,.6)
for dl,g in((.21,.3),(.43,.18),(.67,.1)): k=int(dl*SR);m[k:]+=g*m[:-k][:,::-1]
m*=np.clip(t/.15,0,1)[:,None]*np.clip((10-t)/.9,0,1)[:,None];m*=.5/np.abs(m).max()
wv=tempfile.mktemp('.wav')
with wave.open(wv,'wb') as w: w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((m*32767).astype('<i2').tobytes())
p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s','1080x1920','-r',str(FPS),'-i','-','-i',wv,'-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-c:v','libx264','-preset','slow','-crf','14','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',OUT],stdin=subprocess.PIPE)
for k in range(N):
    a=None
    for s,n,b in f:
        if b<=k<b+n:
            im=get(s,k-b)
            if a is None: a=im
            else: w=(k-b+1)/(X+1);w=w*w*(3-2*w);a=a*(1-w)+im*w
    a=a*vg;a=a+.075*np.clip(a,0,1)**5  # lift the studio white
    a=a+rng.normal(0,.0035,(1920,1080,1))  # fine dither prevents banding in the white backdrop
    p.stdin.write((np.clip(a,0,1)*255+.5).astype(np.uint8).tobytes())
p.stdin.close();p.wait();os.remove(wv)
