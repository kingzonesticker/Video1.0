"""JULIANNA keychain ad. usage: python ad.py SHOT OUTDIR [--f a,b,c | all] [--pct 100] [--spp 96]   (units: cm)"""
import bpy,bmesh,sys,os,math,argparse,numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import shapes as S
from mathutils import Vector as V, Matrix as M, noise
ap=argparse.ArgumentParser();ap.add_argument('shot');ap.add_argument('out');ap.add_argument('--f',default='all');ap.add_argument('--pct',type=int,default=100);ap.add_argument('--spp',type=int,default=96);ap.add_argument('--step',default='0/1')
A=ap.parse_args();SHOT=A.shot;pi=math.pi
LEN=dict(A=60,B=80,C=60,D=64)[SHOT]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene;col=sc.collection
R=lambda a,ax:M.Rotation(a,4,ax);T=lambda *p:M.Translation(p)
smooth=lambda t:(lambda t:t*t*t*(t*(6*t-15)+10))(min(max(t,0),1))
lerp=lambda a,b,t:a+(b-a)*t
def lin(c): return tuple(((x/255)/12.92 if x<=10 else ((x/255+.055)/1.055)**2.4) for x in c)+(1,)
# ---------------------------------------------------------------- materials
class Mat:
    def __init__(s,name):
        s.m=bpy.data.materials.new(name);s.m.use_nodes=True;s.n=s.m.node_tree.nodes;s.l=s.m.node_tree.links
        s.b=next(n for n in s.n if n.type=='BSDF_PRINCIPLED')
    def node(s,t,**k):
        n=s.n.new(t)
        for a,b in k.items():
            if a in n.inputs: n.inputs[a].default_value=b
            else: setattr(n,a,b)
        return n
    def math(s,op,a,b=0.):
        n=s.n.new('ShaderNodeMath');n.operation=op
        for i,x in enumerate((a,b)):
            if isinstance(x,(int,float)): n.inputs[i].default_value=x
            else: s.l.new(x,n.inputs[i])
        return n.outputs[0]
    def set(s,**k):
        for a,b in k.items(): s.b.inputs[a.replace('_',' ')].default_value=b
        return s
def pla(name,rgb,ang):
    m=Mat(name).set(Base_Color=lin(rgb),Roughness=.4);m.b.inputs['Specular IOR Level'].default_value=.42
    tc=m.node('ShaderNodeTexCoord');sep=m.node('ShaderNodeSeparateXYZ');m.l.new(tc.outputs['Object'],sep.inputs[0])
    x,y,z=sep.outputs
    # wall layers (0.2 mm) on the sides, extrusion lines (0.42 mm) on top faces
    lay=m.math('ABSOLUTE',m.math('SINE',m.math('MULTIPLY',z,pi/.02)))
    d=m.math('ADD',m.math('MULTIPLY',x,math.cos(ang)),m.math('MULTIPLY',y,math.sin(ang)))
    top=m.math('ABSOLUTE',m.math('SINE',m.math('MULTIPLY',d,pi/.042)))
    ns=m.node('ShaderNodeTexNoise',Scale=9.,Detail=3.);m.l.new(tc.outputs['Object'],ns.inputs['Vector'])
    fn=m.node('ShaderNodeTexNoise',Scale=130.,Detail=2.);m.l.new(tc.outputs['Object'],fn.inputs['Vector'])
    ge=m.node('ShaderNodeNewGeometry');tr=m.node('ShaderNodeVectorTransform',vector_type='NORMAL',convert_from='WORLD',convert_to='OBJECT')
    m.l.new(ge.outputs['True Normal'],tr.inputs[0]);sn=m.node('ShaderNodeSeparateXYZ');m.l.new(tr.outputs[0],sn.inputs[0])
    side=m.math('LESS_THAN',m.math('ABSOLUTE',sn.outputs[2]),.6)
    h=m.math('ADD',m.math('MULTIPLY',m.math('MULTIPLY',lay,side),.0026),m.math('MULTIPLY',m.math('MULTIPLY',top,m.math('SUBTRACT',1.,side)),.0011))
    h=m.math('ADD',h,m.math('MULTIPLY',fn.outputs[0],.0005))
    b=m.node('ShaderNodeBump',Strength=1.,Distance=1.);m.l.new(h,b.inputs['Height']);m.l.new(b.outputs[0],m.b.inputs['Normal'])
    m.l.new(m.math('ADD',m.math('MULTIPLY',ns.outputs[0],.14),.24),m.b.inputs['Roughness'])
    return m.m
def metal(name,c=(.80,.775,.73),r=.17):
    m=Mat(name).set(Base_Color=(*c,1),Metallic=1.,Roughness=r)
    tc=m.node('ShaderNodeTexCoord');n=m.node('ShaderNodeTexNoise',Scale=14.,Detail=6.);m.l.new(tc.outputs['Object'],n.inputs['Vector'])
    m.l.new(m.math('ADD',m.math('MULTIPLY',n.outputs[0],.05),r-.02),m.b.inputs['Roughness'])
    b=m.node('ShaderNodeBump',Strength=1.,Distance=.0004);m.l.new(n.outputs[0],b.inputs['Height']);m.l.new(b.outputs[0],m.b.inputs['Normal']);return m.m
BLUE=pla('blue',(104,172,224),.785);YEL=pla('yellow',(248,214,20),-.785);NI=metal('nickel')
# ---------------------------------------------------------------- mesh helpers
def link(me,mat=None,name='o',parent=None,ang=40):
    o=bpy.data.objects.new(name,me);col.objects.link(o)
    if mat: me.materials.append(mat)
    me.polygons.foreach_set('use_smooth',[True]*len(me.polygons))
    if ang: me.set_sharp_from_angle(angle=math.radians(ang))
    if parent: o.parent=parent
    return o
def mesh(v,f,**k):
    me=bpy.data.meshes.new('m');me.from_pydata([tuple(p) for p in v],[],f);me.update();return link(me,**k)
def extrude(g,z0,z1,mat,parent,bev=.013,name='ex'):
    """shapely polygon (mm) -> beveled solid; outline stays true to size"""
    cu=bpy.data.curves.new(name,'CURVE');cu.dimensions='2D';cu.fill_mode='BOTH'
    for r in [g.exterior,*g.interiors]:
        p=np.array(r.simplify(.004).coords)[:-1];s=cu.splines.new('POLY');s.points.add(len(p)-1);s.use_cyclic_u=True
        for q,(x,y) in zip(s.points,p): q.co=((x-S.W/2)/10,(S.H/2-y)/10,0,1)
    cu.bevel_depth=bev;cu.bevel_resolution=3;cu.offset=-bev;cu.extrude=(z1-z0)/2-bev
    o=bpy.data.objects.new(name,cu);col.objects.link(o);dg=bpy.context.evaluated_depsgraph_get()
    me=bpy.data.meshes.new_from_object(o.evaluated_get(dg));bpy.data.objects.remove(o)
    me.transform(T(0,0,(z0+z1)/2));me.materials.clear();return link(me,mat,name,parent,35)
def sweep(path,prof,closed=False,mat=None,up=None,**k):
    """path: Nx3 ; prof: list of (a,b) along (normal,binormal) or fn(i)->list"""
    P=[V(p) for p in path];N=len(P);vs=[];f=[]
    t0=((P[1]-P[-1]) if closed else (P[1]-P[0])).normalized();n=(up or V((0,0,1)));n=(n-t0*n.dot(t0));
    if n.length<1e-3:n=t0.orthogonal()
    n.normalize()
    for i in range(N):
        t=(P[(i+1)%N]-P[i-1] if closed or 0<i<N-1 else (P[1]-P[0] if i==0 else P[-1]-P[-2])).normalized()
        if up is not None: n=up-t*up.dot(t)
        else: n=n-t*n.dot(t)
        n.normalize();b=t.cross(n);pr=prof(i) if callable(prof) else prof
        vs+=[P[i]+n*a+b*c for a,c in pr]
    K=len(pr)
    for i in range(N if closed else N-1):
        j=(i+1)%N
        f+=[(i*K+a,i*K+(a+1)%K,j*K+(a+1)%K,j*K+a) for a in range(K)]
    if not closed: f+=[tuple(range(K))[::-1],tuple(range((N-1)*K,N*K))]
    return mesh(vs,f,mat=mat,**k)
circ=lambda r,n=16:[(r*math.cos(2*pi*i/n),r*math.sin(2*pi*i/n)) for i in range(n)]
def rrect(w,h,r,n=5):
    return [(sx*(w/2-r)+r*math.cos(a0+pi/2*i/n),sy*(h/2-r)+r*math.sin(a0+pi/2*i/n)) for sx,sy,a0 in((1,1,0),(-1,1,pi/2),(-1,-1,pi),(1,-1,1.5*pi)) for i in range(n+1)]
def empty(): e=bpy.data.objects.new('e',None);col.objects.link(e);return e
# ---------------------------------------------------------------- keychain
sh=S.allshapes()
tag=empty();TH=.36;ZB=.19
extrude(sh['plate'],0,ZB,YEL,tag,name='base')
extrude(sh['face'],ZB-.002,TH,BLUE,tag,name='face')
for i,g in enumerate(sh['letters']): extrude(g,ZB-.004,TH,BLUE,tag,name='JULIANNA'[i])
RJ,WJ=.395,.052;LL,LW,WL=.56,.40,.046
def oring(): # jump ring in XZ plane, tiny split gap at top hidden
    return sweep([(RJ*math.cos(a),0,RJ*math.sin(a)) for a in np.linspace(0,2*pi,96,endpoint=False)],circ(WJ),True,NI,name='jump',up=V((0,1,0)))
def curb():  # twisted oval link, long axis Z
    h=(LL-2*WL)/2;w=(LW-2*WL)/2;c=h-w;p=[]
    for a in np.linspace(0,2*pi,72,endpoint=False):
        x,z=w*math.cos(a),w*math.sin(a)+math.copysign(min(1,abs(math.sin(a))*4)*c,math.sin(a))
        tw=.75*z/h;p.append((x*math.cos(tw),x*math.sin(tw),z))
    return sweep(p,circ(WL,14),True,NI,name='link')
def split():
    ro,ri,h=1.3,1.05,.095;prof=rrect(ro-ri,h,.03,4);p=[]
    ts=np.linspace(.10,4*pi-.10,420)
    for t in ts:
        z=lerp(-.049,.049,smooth((t-2*pi+.3)/.6));r=(ro+ri)/2;p.append((r*math.cos(t),r*math.sin(t),z))
    # keep profile radial/vertical exact
    vs=[];K=len(prof)
    for (x,y,z) in p:
        r=math.hypot(x,y)
        for a,b in prof: vs.append((x*(r+a)/r,y*(r+a)/r,z+b))
    f=[(i*K+a,(i+1)*K+a,(i+1)*K+(a+1)%K,i*K+(a+1)%K) for i in range(len(p)-1) for a in range(K)]
    f+=[tuple(range(K)),tuple(range((len(p)-1)*K,len(p)*K))[::-1]]
    return mesh(vs,f,mat=NI,name='split')
NL=5;jump=oring();links=[curb() for _ in range(NL)];conn=oring();ring=split()
P1=RJ-WJ+(LL-2*WL)/2-WL   # jump centre -> first link centre
PL=LL-2*WL-2*WL;RM=1.175
CH=[0,P1]+[P1+PL*i for i in range(1,NL)];CH.append(CH[-1]+P1);CH.append(CH[-1]+RJ-WJ-.13+RM)  # distances from tag end
def hang(base,ang,sway=0,lag=0):
    """vertical pose: base=world matrix at tag top end; ang(i) rotation about Z for element i"""
    F=M(((0,1,0,0),(0,0,-1,0),(-1,0,0,0),(0,0,0,1)))  # local x->-Z, y->+X, z->-Y
    tag.matrix_world=base@R(ang(0),'Z')@F@T(S.W/20,0,-TH/2)
    jump.matrix_world=base@R(ang(0)+pi/2,'Z')
    for i,l in enumerate(links): l.matrix_world=base@R(ang(i+1)+(pi/2 if i%2 else 0),'Z')@T(0,0,CH[i+1])
    conn.matrix_world=base@R(ang(NL+1)+pi/2,'Z')@T(0,0,CH[NL+1])
    ring.matrix_world=base@R(ang(NL+2),'Z')@T(0,0,CH[NL+2])@R(pi/2,'X')@R(-1.0,'Z')
def lay():
    """resting pose on the table: tag along +X, chain curving off to upper-left"""
    h=.15;t=h/9.6
    tag.matrix_world=T(S.W/20,0,0)@R(t,'Y')
    # path from tag end (0,0) heading -X and bending towards +Y
    def pt(s):
        k=.85;L=1.0
        if s<L: return V((-s,0,0)),0.
        u=(s-L)*k;u=min(u,2.0);e=max(0,(s-L)-2.0/k)
        return V((-L-math.sin(u)/k-e*math.cos(u),(1-math.cos(u))/k+e*math.sin(u),0)),u
    def place(o,s,z,roll,pre=M.Identity(4)):
        p,u=pt(s);d=V((-math.cos(u),math.sin(u),0));y=V((0,0,1)).cross(d)
        B=M((( d.x,y.x,0,p.x),(d.y,y.y,0,p.y),(0,0,1,z),(0,0,0,1)))
        o.matrix_world=B@R(roll,'X')@pre
    Z2X=R(pi/2,'Y')
    place(jump,CH[0],h+TH/2,.80,Z2X)
    for i,l in enumerate(links): place(l,CH[i+1],[.27,.2,.18,.19,.25][i],.85+(pi/2 if i%2 else 0),Z2X)
    place(conn,CH[NL+1],.31,.80,Z2X)
    p,u=pt(CH[NL+2]);d=V((-math.cos(u),math.sin(u),0));ax=V((0,0,1)).cross(d)
    ring.matrix_world=T(p.x,p.y,.17)@M.Rotation(.055,4,ax)@R(-.35,'Z')
# ---------------------------------------------------------------- studio
def simple(name,rgb,r=.6): return Mat(name).set(Base_Color=(*rgb,1),Roughness=r).m
def cyc(y=30,w=260,mat=None):
    prof=[(-160,0)]+[(y-16+16*math.sin(a),16-16*math.cos(a)) for a in np.linspace(0,pi/2,32)]+[(y,220)]
    v=[(x,a,b) for a,b in prof for x in(-w,w)];f=[(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(prof)-1)]
    return mesh(v,f,mat=mat or simple('white',(.9,.9,.9),.55),name='cyc',ang=60)
def area(loc,to,size,watt,c=(1,1,1),sy=None):
    l=bpy.data.lights.new('a','AREA');l.energy=watt;l.color=c;l.size=size
    if sy: l.shape='RECTANGLE';l.size_y=sy
    o=bpy.data.objects.new('a',l);col.objects.link(o);o.location=loc;o.rotation_euler=(V(to)-V(loc)).to_track_quat('-Z','Y').to_euler();o.visible_camera=False;return o
def flag(loc,to,w,h):
    o=mesh([(-w/2,-h/2,0),(w/2,-h/2,0),(w/2,h/2,0),(-w/2,h/2,0)],[(0,1,2,3)],mat=simple('flag',(.015,.015,.018),.9),name='flag')
    o.matrix_world=T(*loc)@(V(to)-V(loc)).to_track_quat('-Z','Y').to_matrix().to_4x4();o.visible_camera=o.visible_diffuse=o.visible_shadow=False
w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;bg=next(n for n in w.node_tree.nodes if n.type=='BACKGROUND');bg.inputs[0].default_value=(.93,.96,1,1);bg.inputs[1].default_value=.42
cam=bpy.data.cameras.new('c');co=bpy.data.objects.new('c',cam);col.objects.link(co);sc.camera=co;cam.sensor_fit='VERTICAL';cam.sensor_height=36;cam.clip_end=2000;cam.clip_start=.5;cam.dof.use_dof=True;cam.dof.aperture_blades=9
def shoot(loc,to,roll=0,lens=85,f=4,focus=None):
    q=(V(to)-V(loc)).to_track_quat('-Z','Y').to_matrix().to_4x4();co.matrix_world=T(*loc)@q@R(roll,'Z');cam.lens=lens
    cam.dof.focus_distance=(V(focus or to)-V(loc)).dot(q.to_3x3()@V((0,0,-1)));cam.dof.aperture_fstop=f
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'shots.py')).read())
# ---------------------------------------------------------------- render
r=sc.render;r.engine='CYCLES';r.resolution_x,r.resolution_y=1080,1920;r.resolution_percentage=A.pct;r.use_persistent_data=True;r.image_settings.file_format='PNG'
c=sc.cycles;c.device='CPU';c.samples=A.spp;c.use_adaptive_sampling=True;c.adaptive_threshold=.03;c.use_denoising=True;c.denoiser='OPENIMAGEDENOISE';c.denoising_input_passes='RGB_ALBEDO_NORMAL'
c.max_bounces=5;c.diffuse_bounces=3;c.glossy_bounces=3;c.transmission_bounces=2;c.caustics_reflective=False;c.caustics_refractive=False;c.sample_clamp_indirect=3;c.denoising_prefilter='FAST' if os.environ.get('FAST') else 'ACCURATE'
sc.view_settings.view_transform='Khronos PBR Neutral';sc.view_settings.look='None';sc.view_settings.exposure=dict(A=.72,B=.42,C=.30,D=.72)[SHOT]
os.makedirs(A.out,exist_ok=True)
fr=range(LEN) if A.f=='all' else [int(x) for x in A.f.split(',')]
a,b=map(int,A.step.split('/'));fr=[x for i,x in enumerate(fr) if i%b==a]
if os.environ.get('MOT'):
    q=[]
    for i in range(LEN):
        pose(i/(LEN-1),i);m=co.matrix_world.inverted()
        pp=[m@(tag.matrix_world@V((x,0,TH))) for x in(-5,5)];q.append([v for p in pp for v in(p.x/-p.z*cam.lens/20.25*540+540,960-p.y/-p.z*cam.lens/20.25*540)])
    q=np.array(q);d2=np.abs(np.diff(q,2,axis=0));print('MOT',SHOT,'max px/frame',np.abs(np.diff(q,axis=0)).max().round(1),'max accel',d2.max().round(2),'at',np.unravel_index(d2.argmax(),d2.shape));sys.exit()
for i in fr:
    p=f'{A.out}/{SHOT}_{i:03d}.png'
    if os.path.exists(p) and A.f=='all': continue
    pose(i/(LEN-1),i);r.filepath=p;bpy.ops.render.render(write_still=True)
