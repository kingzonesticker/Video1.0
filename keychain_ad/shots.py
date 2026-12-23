key=1.0
if SHOT in 'AD':
    lay();cyc(60)
    area((-8,24,24) if SHOT=='A' else (-14,24,26),(4,0,0),13,2700*key,(1,.975,.94))      # big soft key from top-left (as in the photo)
    area((26,-6,20),(4,0,0),14,480,(.93,.97,1))
    area((4,-26,14),(4,0,0),12,350)
    flag((-10,-14,9),(0,0,0),9,12);flag((-22,4,10),(-2,2,0),10,8)
    if SHOT=='D': area((3,13,27),(4,0,0),4,800,(1,1,1),16)
    if SHOT=='A':
        def pose(t,i):
            e=lerp(t,smooth(t),.55);x=lerp(4.0,8.55,e)
            tgt=V((x,.12,.45));a=lerp(-.62,-.18,e);el=lerp(.62,.80,e);d=lerp(11,13.2,e)
            loc=tgt+V((math.sin(a)*math.cos(el),-math.cos(a)*math.cos(el),math.sin(el)))*d
            shoot(loc,tgt,roll=lerp(-.05,-.30,e),lens=100,f=5.6,focus=tgt+V((0,0,-.02)))
    else:
        def pose(t,i):
            e=1-(1-t)**2.2;a=lerp(-.50,-.12,e);el=lerp(.84,1.12,e);ro=lerp(-.66,-.90,e)
            rc=ring.matrix_world.translation
            pts=[V((x,y,.3)) for x in(0,10.1) for y in(-1.32,1.32)]+[V((rc.x+1.3*math.cos(k),rc.y+1.3*math.sin(k),.2)) for k in np.linspace(0,2*pi,240)]
            dr=V((math.sin(a)*math.cos(el),-math.cos(a)*math.cos(el),math.sin(el)))
            q=(-dr).to_track_quat('-Z','Y').to_matrix()@R(ro,'Z').to_3x3();X,Y=q.col[0],q.col[1];d=60;tgt=V((4,.7,.2))
            for _ in range(12):   # exact perspective fit of the whole product
                c=tgt+dr*d;u=[((p-c).dot(X)/-(p-c).dot(q.col[2]),(p-c).dot(Y)/-(p-c).dot(q.col[2])) for p in pts]
                xs,ys=zip(*u);tgt=tgt+X*(max(xs)+min(xs))/2*d+Y*(max(ys)+min(ys))/2*d
                d*=max((max(xs)-min(xs))/(.36*9/16),(max(ys)-min(ys))/.36)/lerp(.82,.93,e)
            shoot(tgt+dr*d,tgt,roll=ro,lens=100,f=2.8,focus=V((5.5,0,.4)))
elif SHOT=='B':
    cyc(26)
    area((-30,-22,34),(0,0,9),16,7800,(1,.975,.94))
    area((32,-14,16),(0,0,9),9,900,(.93,.97,1),30)
    area((0,10,46),(0,0,8),20,1800)
    flag((-15,-9,12),(0,0,11),7,30);flag((19,-14,12),(0,0,11),5,30)
    TOP=13.0
    ease=lambda t:lerp(t,smooth(t),.72)
    def pose(t,i):
        th=lambda u:lerp(-1.72,.10,ease(min(max(u/.8,0),1)))+.2*min(max(u,0),1)
        hang(T(0,0,TOP),lambda k:th(t-.012*k))
        e=ease(t);tgt=V((0,0,lerp(13.2,10.5,e)));d=lerp(28,45,e);a=lerp(.32,-.10,e)
        loc=tgt+V((math.sin(a)*d,-math.cos(a)*d,lerp(-1.5,2.5,e)));shoot(loc,tgt,lens=85,f=lerp(5.6,6.3,e),focus=V((0,0,tgt.z)))
elif SHOT=='C':
    exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'bag.py')).read())
