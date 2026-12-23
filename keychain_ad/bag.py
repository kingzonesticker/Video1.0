# stylish canvas school backpack, z up, front faces -Y. (exec'd from ad.py)
def cloth(name,rgb,scale=9.,bump=.012,r=.82,speck=.25):
    m=Mat(name).set(Roughness=r);m.b.inputs['Sheen Weight'].default_value=.25;m.b.inputs['Sheen Roughness'].default_value=.5
    tc=m.node('ShaderNodeTexCoord');s=m.node('ShaderNodeSeparateXYZ');m.l.new(tc.outputs['Object'],s.inputs[0]);x,y,z=s.outputs
    u=m.math('ADD',x,m.math('MULTIPLY',y,.9))
    a=m.math('SINE',m.math('MULTIPLY',u,2*pi*scale));b=m.math('SINE',m.math('MULTIPLY',z,2*pi*scale))
    wv=m.math('MULTIPLY',a,b);n=m.node('ShaderNodeTexNoise',Scale=22.,Detail=4.);m.l.new(tc.outputs['Object'],n.inputs['Vector'])
    h=m.math('ADD',m.math('MULTIPLY',wv,.5),m.math('MULTIPLY',n.outputs[0],1.2))
    bp=m.node('ShaderNodeBump',Strength=1.,Distance=bump);m.l.new(h,bp.inputs['Height']);m.l.new(bp.outputs[0],m.b.inputs['Normal'])
    mx=m.node('ShaderNodeMix',data_type='RGBA');mx.inputs[6].default_value=(*[c*(1-speck) for c in rgb],1);mx.inputs[7].default_value=(*[c*(1+speck) for c in rgb],1)
    m.l.new(m.math('ADD',m.math('MULTIPLY',wv,.3),n.outputs[0]),mx.inputs[0]);m.l.new(mx.outputs[2],m.b.inputs['Base Color']);return m.m
def leather(name,rgb):
    m=Mat(name).set(Roughness=.5);tc=m.node('ShaderNodeTexCoord');n=m.node('ShaderNodeTexVoronoi',Scale=16.);m.l.new(tc.outputs['Object'],n.inputs['Vector'])
    q=m.node('ShaderNodeTexNoise',Scale=1.3,Detail=5.);m.l.new(tc.outputs['Object'],q.inputs['Vector'])
    b=m.node('ShaderNodeBump',Strength=.6,Distance=.012);m.l.new(n.outputs[0],b.inputs['Height']);m.l.new(b.outputs[0],m.b.inputs['Normal'])
    mx=m.node('ShaderNodeMix',data_type='RGBA');mx.inputs[6].default_value=(*[c*.7 for c in rgb],1);mx.inputs[7].default_value=(*[c*1.25 for c in rgb],1);m.l.new(q.outputs[0],mx.inputs[0]);m.l.new(mx.outputs[2],m.b.inputs['Base Color']);return m.m
NAVY=cloth('navy',(.022,.040,.095));NAVY2=cloth('navy2',(.017,.031,.075));TAPE=cloth('tape',(.012,.018,.04),16,.006);TAN=leather('tan',(.36,.165,.065));THR=simple('thread',(.72,.62,.45),.7);BRASS=metal('zipmetal',(.78,.76,.72),.22)
def outline(w,z0,z1,rt,rb,n=360):
    from shapely.geometry import LineString
    b=box(-w/2,z0,w/2,z1);top=b.buffer(-rt).buffer(rt,quad_segs=40);bot=b.buffer(-rb).buffer(rb,quad_segs=40);zc=(z0+z1)/2
    g=top.intersection(box(-99,zc,99,999)).union(bot.intersection(box(-99,-99,99,zc)));c=(0,zc);o=[]
    for k in range(n):
        a=2*pi*k/n;h=LineString([c,(c[0]+99*math.cos(a),c[1]+99*math.sin(a))]).intersection(g.exterior);h=h if h.geom_type=='Point' else list(h.geoms)[0];o.append((h.x,h.y-zc))
    o=np.array(o);o=(np.roll(o,1,0)+2*o+np.roll(o,-1,0))/4;return o,zc
from shapely.geometry import box
class Puff:
    def __init__(s,w,z0,z1,rt,rb,D,y0,n=5.5,wr=.2,back=None,seed=0):
        s.o,s.zc=outline(w,z0,z1,rt,rb);s.D,s.y0,s.n,s.wr,s.back,s.seed=D,y0,n,wr,back,seed
    def pt(s,k,q,front=True):
        k%=360;i=int(k);f=k-i;e=s.o[i]*(1-f)+s.o[(i+1)%360]*f;x,z=e*q
        d=(1-q**s.n)**(1/s.n) if q<1 else 0;y=s.y0-(s.D*d if front else -s.back*d)
        p=V((x,y,z+s.zc));nn=noise.noise(V((x*.13,s.seed+y*.1,z*.11)))+.45*noise.noise(V((x*.33+7,s.seed,z*.25)))
        r=min(1,(1-q)*8+.35);p.y+=-nn*s.wr*r*(1 if front else -1);p.x+=nn*s.wr*.6*(q**6);return p
    def build(s,mat):
        qs=[math.sin(pi/2*t)**(1/1.0) for t in np.linspace(0,1,60)];qs=sorted(set([1-(1-t)**2.2 for t in np.linspace(0,1,70)]))
        v=[];f=[];R0=qs[1:]
        for side in ([True,False] if s.back else [True]):
            b=len(v);v.append(s.pt(0,0,side))
            for q in R0:
                for k in range(360): v.append(s.pt(k,q,side))
            for k in range(360):
                t=(b,b+1+k,b+1+(k+1)%360);f.append(t if side else t[::-1])
                for j in range(len(R0)-1):
                    A0=b+1+j*360;t=(A0+k,A0+360+k,A0+360+(k+1)%360,A0+(k+1)%360);f.append(t if side else t[::-1])
        return mesh(v,f,mat=mat,ang=0)
    def front(s,x,z):
        """surface point under (x,z) seen from the front"""
        a=math.degrees(math.atan2(z-s.zc,x))%360;ang=np.degrees(np.arctan2(s.o[:,1],s.o[:,0]))%360
        r=math.hypot(x,z-s.zc);k=a
        i=int(k);f=k-i;e=s.o[i]*(1-f)+s.o[(i+1)%360]*f;return s.pt(k,min(r/np.linalg.norm(e),.9999))
def tube(p,r,mat,closed=False): return sweep(p,circ(r,10),closed,mat,up=V((0,-1,0)) if False else None)
def ribbon(p,w,h,mat,up,closed=False): return sweep(p,rrect(h,w,min(h,w)*.45,3),closed,mat,up=up,ang=50)
def stitches(p,L=.32,gap=.2,r=.035):
    """dashes along a polyline"""
    P=[V(q) for q in p];acc=[0]
    for a,b in zip(P,P[1:]): acc.append(acc[-1]+(b-a).length)
    xyz=np.array(P);at=lambda s:V([np.interp(s,acc,xyz[:,i]) for i in range(3)])
    s=0
    while s<acc[-1]-L: tube([at(s),at(s+L/2),at(s+L)],r,THR);s+=L+gap
def off(p,d): return p+V((0,-d,0))
BODY=Puff(30,0.2,42,11,4.5,6.2,0,5.5,.30,back=5.5);BODY.build(NAVY)
Q=.955
tube([off(BODY.pt(k,Q),.02) for k in range(0,360)],.24,NAVY2,True)          # piping
stitches([off(BODY.pt(k,.915),.015) for k in range(-60,241)])
# main zip along the top gusset
zp=[BODY.pt(k,.9999) for k in range(-25,206)];cen=V((0,0,21))
def outw(p,k): return p
ribbon([p+(V((p.x,0,p.z-21)).normalized())*.02 for p in zp],2.2,.16,TAPE,up=None)
for i in np.arange(-24,204,.55):
    p=BODY.pt(i,.9999);n_=V((p.x,0,p.z-21)).normalized()
    # local outward normal from neighbour tangent
    t=(BODY.pt(i+1,.9999)-BODY.pt(i-1,.9999));t.y=0;t.normalize();n_=V((t.z,0,-t.x));n_=n_ if n_.dot(V((p.x,0,p.z-21)))>0 else -n_
    o=mesh([(a*.055,b*.3,c_*.09) for a in(-1,1) for b in(-1,1) for c_ in(-1,1)],[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)],mat=BRASS,ang=30)
    b=V((0,1,0));p=p+n_*.13;o.matrix_world=M(((t.x,b.x,n_.x,p.x),(t.y,b.y,n_.y,p.y),(t.z,b.z,n_.z,p.z),(0,0,0,1)))
# front pocket with its own zip
PK=Puff(23,3.2,17.2,4.5,3.5,3.4,-5.6,4.5,.26,seed=5);PK.build(NAVY)
tube([off(PK.pt(k,.94),.0) for k in range(360)],.2,NAVY2,True);stitches([off(PK.pt(k,.89),.015) for k in range(-180,180)])
zx=np.linspace(-8.6,8.6,60);zl=[PK.front(x,13.9) for x in zx]
ribbon([off(p,.03) for p in zl],1.5,.14,TAPE,V((0,-1,0)))
for x in np.linspace(-8.4,8.4,108):
    p=off(PK.front(x,13.9),.13);o=mesh([(a*.05,b*.07,c_*.26) for a in(-1,1) for b in(-1,1) for c_ in(-1,1)],[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)],mat=BRASS,ang=30);o.location=p
for dz in(.95,-.95): stitches([off(PK.front(x,13.9+dz),.02) for x in zx])
p=off(PK.front(-7.9,13.9),.3);o=mesh([(a*.42,b*.16,c_*.4) for a in(-1,1) for b in(-1,1) for c_ in(-1,1)],[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)],mat=BRASS);bv=o.modifiers.new('b','BEVEL');bv.width=.1;bv.segments=3;o.location=p
ribbon([p+V((0,-.22,-.15-.3*i)) for i in range(9)],.75,.2,TAN,V((0,-1,0)))
# leather base
def plate2d(w,z0,z1,r,surf,mat,lift,th=.22,st=True):
    g=box(-w/2,z0,w/2,z1).buffer(-r).buffer(r,quad_segs=12)
    return g
# horizontal leather accent band behind the pocket top
xs=np.linspace(-14.2,14.2,70)
# handle
ribbon([V((3.6*math.cos(a),1.2,41.3+3.1*math.sin(a)**.8 if 0<a<pi else 41.3)) for a in np.linspace(.0,pi,50)],2.2,.42,TAN,None)
# shoulder straps peeking out behind
for s_ in(-1,1):
    pts=[V((s_*(5.5+9.6*math.sin(pi*t)**.8+4*t),6.0+5.2*math.sin(pi*t),37.5-31*t+4.4*math.sin(pi*min(t*2.2,1)))) for t in np.linspace(0.001,.999,60)]
    ribbon(pts,4.6,1.1,NAVY2,V((0,1,.2)))
# ---- keychain hanger: leather loop folded round the split ring, stitched to the panel
HX=1.2;ZT=33.6                       # ring top (wire centre)
def patch(w,z0,z1,lift,th,mat):
    n=24;v=[];f=[]
    g=box(-w/2,z0,w/2,z1).buffer(-.35).buffer(.35,quad_segs=10);c=np.array(g.exterior.coords)[:-1];K=len(c)
    for d in(0,.8*th,th):
        s=1 if d<th else .95
        for x,z in c: q=off(BODY.front(HX+x*s,(z-(z0+z1)/2)*s+(z0+z1)/2),lift+d);v.append(q)
    f=[(j*K+a,j*K+(a+1)%K,(j+1)*K+(a+1)%K,(j+1)*K+a) for j in(0,1) for a in range(K)]+[tuple(range(2*K,3*K))]
    o=mesh(v,f,mat=mat,ang=50);bmm=bmesh.new();bmm.from_mesh(o.data);bmesh.ops.recalc_face_normals(bmm,faces=bmm.faces);bmm.to_mesh(o.data);bmm.free();return o
yb=BODY.front(HX,ZT).y
YR=yb-.62
arc=[V((HX,YR+.30*math.cos(a),ZT-.0+.30*-math.sin(a))) for a in np.linspace(0,pi,14)]
lp=[V((HX,yb-.18,ZT+2.4)),V((HX,yb-.28,ZT+1.5))]+arc+[V((HX,yb-.62,ZT+1.0)),V((HX,yb-.50,ZT+1.7)),V((HX,yb-.36,ZT+2.4))]
ribbon(lp,1.15,.15,TAN,None)
patch(3.6,ZT+1.45,ZT+4.0,.50,.20,TAN)
c2=box(-1.55,ZT+1.68,1.55,ZT+3.77).buffer(-.3).buffer(.3);stitches([off(BODY.front(HX+x,z),.745) for x,z in c2.exterior.segmentize(.1).coords],.2,.13,.028)
bpy.ops.mesh.primitive_uv_sphere_add(radius=.24,segments=32,ring_count=16);o=bpy.context.object;o.scale=(1,.45,1);o.location=off(BODY.front(HX,ZT+2.72),.72);o.data.materials.append(BRASS)
o.data.polygons.foreach_set('use_smooth',[True]*len(o.data.polygons))
# studio + motion
cyc(75)
area((-45,-60,70),(0,0,22),46,42000,(1,.975,.94));area((60,-40,40),(0,0,22),30,12000,(.93,.97,1),60);area((0,20,110),(0,0,20),60,16000)
flag((-30,-34,34),(0,-6,26),10,50)
RT=CH[NL+2]+RM
def pose(t,i):
    # damped pendulum about the ring's top
    s=t*2.5;a=.15*math.exp(-1.0*s)*math.cos(2*pi*1.05*s+.5);tw=.16*math.exp(-.8*s)*math.sin(2*pi*.55*s+.8)-.02
    piv=T(HX,YR-.02,ZT)
    hang(piv@R(a,'Y')@T(0,0,-RT)@T(0,-.12,0),lambda k:tw*(1-k/(NL+2)))
    e=lerp(t,smooth(t),.5);tgt=V((lerp(.5,1.75,e),-4,lerp(25.5,26.6,e)));an=lerp(-.52,-.20,e);d=lerp(112,66,e);el=lerp(.10,.04,e)
    loc=tgt+V((math.sin(an)*math.cos(el),-math.cos(an)*math.cos(el),math.sin(el)))*d;shoot(loc,tgt,lens=90,f=lerp(4,2.8,e),focus=V((HX,YR-.3,24)))
