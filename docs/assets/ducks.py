"""Duckline mascots. blender -b -P ducks.py -- <mode> <out> <w> <h> <samples> [frame_from frame_to n] [--nofur] [--only NAME]"""
import bpy, sys, math, random
from mathutils import Vector, Matrix
A = sys.argv[sys.argv.index("--")+1:]
FUR = "--nofur" not in A
ONLY = A[A.index("--only")+1] if "--only" in A else None
P = [a for a in A if not a.startswith("--") and a != ONLY]
mode, out, W, H, S = P[0], P[1], int(P[2]), int(P[3]), int(P[4])
f0, f1, N = (int(P[5]), int(P[6]), int(P[7])) if len(P) > 5 else (0, 0, 24)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; col = sc.collection
rad = math.radians

def lin(h):
    c = [int(h[i:i+2], 16)/255 for i in (1, 3, 5)]
    return tuple(x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4 for x in c) + (1,)
MATS = {}
def mat(name, hx, rough=.45, sss=0, metal=0, emit=0, coat=0):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]; c = lin(hx)
    b.inputs["Base Color"].default_value = c; b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Subsurface Weight"].default_value = sss
    b.inputs["Subsurface Radius"].default_value = (.12, .06, .02); b.inputs["Subsurface Scale"].default_value = .5
    b.inputs["Coat Weight"].default_value = coat
    if emit: b.inputs["Emission Color"].default_value = c; b.inputs["Emission Strength"].default_value = emit
    MATS[name] = m; return m

def finish(o, m, parent=None, smooth=True):
    if m: o.data.materials.clear(); o.data.materials.append(m)
    if smooth:
        for p in o.data.polygons: p.use_smooth = True
    if parent: o.parent = parent
    return o
def last(): return bpy.context.active_object
def ball(loc, scale, m, parent=None, rot=(0,0,0), seg=40):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg//2, radius=1, location=loc, rotation=rot)
    o = last(); o.scale = scale; return finish(o, m, parent)
def cyl(loc, r, d, m, parent=None, rot=(0,0,0), v=40, bevel=.012, r2=None):
    if r2 is None: bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=d, location=loc, rotation=rot)
    else: bpy.ops.mesh.primitive_cone_add(vertices=v, radius1=r, radius2=r2, depth=d, location=loc, rotation=rot)
    o = last(); finish(o, m, parent, smooth=v > 8)
    if bevel:
        b = o.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = 3; b.limit_method = 'ANGLE'
    return o
def box(loc, dim, m, parent=None, rot=(0,0,0), bevel=.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot); o = last(); o.scale = dim
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(o, m, parent, smooth=False)
    if bevel:
        b = o.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = 4
    return o
def torus(loc, R, r, m, parent=None, rot=(0,0,0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=64, minor_segments=20, location=loc, rotation=rot)
    return finish(last(), m, parent)
def tube(pts, r, m, parent=None, cyclic=False):
    cu = bpy.data.curves.new("tube", 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 6; cu.use_fill_caps = True
    s = cu.splines.new('NURBS'); s.points.add(len(pts)-1)
    for p, q in zip(s.points, pts): p.co = (*q, 1)
    s.use_endpoint_u = True; s.order_u = 3; s.use_cyclic_u = cyclic
    o = bpy.data.objects.new("tube", cu); col.objects.link(o); cu.materials.append(m)
    if parent: o.parent = parent
    return o
def empty(name, loc=(0,0,0), parent=None):
    o = bpy.data.objects.new(name, None); o.location = loc; col.objects.link(o)
    if parent: o.parent = parent
    return o

ORANGE = mat("beak", "#FF8A1F", .32, .15, coat=.3)
EYE = mat("eye", "#15101C", .04, coat=1); WHITE = mat("white", "#FFFFFF", .4)
SHINE = mat("shine", "#FFFFFF", .3, emit=3); INK = mat("ink", "#2A2350", .45)
BLUSH = mat("blush", "#FF8E8A", .8)

def downmat(tint):
    """down that glows a little when light comes from behind"""
    k = "down"+tint
    if k in MATS: return MATS[k]
    m = bpy.data.materials.new(k); m.use_nodes = True; n = m.node_tree; n.nodes.clear()
    d = n.nodes.new("ShaderNodeBsdfDiffuse"); t = n.nodes.new("ShaderNodeBsdfTranslucent"); x = n.nodes.new("ShaderNodeMixShader"); o = n.nodes.new("ShaderNodeOutputMaterial")
    d.inputs[0].default_value = lin(tint); t.inputs[0].default_value = lin("#FFF07A"); x.inputs[0].default_value = .42
    n.links.new(d.outputs[0],x.inputs[1]); n.links.new(t.outputs[0],x.inputs[2]); em = n.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = lin("#FFD21F"); em.inputs[1].default_value = .13; ad = n.nodes.new("ShaderNodeAddShader"); n.links.new(x.outputs[0],ad.inputs[0]); n.links.new(em.outputs[0],ad.inputs[1]); n.links.new(ad.outputs[0],o.inputs[0])
    MATS[k] = m; return m
def fluff(o, count, length, tint, bare=()):
    """short down: hair particles in the body colour; bare = [(point, radius)] without hair"""
    o.data.materials.append(downmat(tint))
    if not FUR: return
    vg = o.vertex_groups.new(name="dens"); vl = o.vertex_groups.new(name="len")
    for v in o.data.vertices:
        q = min([1.0]+[(v.co-Vector(c)).length/r for c, r in bare])
        vg.add([v.index], 0 if q < .8 else 1, 'REPLACE'); vl.add([v.index], max(.25, min(1, (q-.6)/.4)) if bare else 1, 'REPLACE')
    ps = o.modifiers.new("fur", 'PARTICLE_SYSTEM').particle_system; s = ps.settings
    s.type = 'HAIR'; s.count = count; s.hair_length = length; s.hair_step = 3; s.render_step = 3
    s.use_advanced_hair = True; s.brownian_factor = .008; s.tangent_factor = -.004; s.normal_factor = .02
    s.child_type = 'INTERPOLATED'; s.rendered_child_count = 14; s.child_length = 1; s.roughness_2 = .035; s.roughness_endpoint = .02
    s.clump_factor = .25; s.root_radius = .5; s.tip_radius = .05; s.radius_scale = .009
    s.material = len(o.data.materials)
    ps.vertex_group_density = "dens"; ps.vertex_group_length = "len"
    ps.seed = random.randint(0, 999)

def blob(parts, name, parent, voxel=.028, smooth=14):
    obs = [ball(l, s, None, None, r, 32) for l, s, r in parts]
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]; bpy.ops.object.join(); o = last(); o.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    r = o.modifiers.new("r", 'REMESH'); r.mode = 'VOXEL'; r.voxel_size = voxel; r.use_smooth_shade = True
    s = o.modifiers.new("s", 'SMOOTH'); s.iterations = smooth; s.factor = .6
    bpy.ops.object.modifier_apply(modifier="r"); bpy.ops.object.modifier_apply(modifier="s")
    o.parent = parent; return o

HATS = {"Dab","Lolli","Zip","Tally","Echo"}
def duck(name, x, y=0, yaw=0, look=38, tilt=0, nod=0, tint="#FFE352", scale=1, props=None):
    root = empty(name, (x, y, 0)); root.rotation_euler.z = rad(yaw); root.scale = (scale,)*3
    body = empty(name+"_body", (0, 0, 0), root)
    b = blob([((0,0,.44),(.42,.35,.32),(0,0,0)), ((.15,0,.47),(.30,.31,.31),(0,0,0)), ((.17,0,.68),(.21,.21,.22),(0,0,0)),
              ((-.36,0,.56),(.19,.17,.11),(0,rad(32),0)), ((-.49,0,.67),(.10,.09,.055),(0,rad(48),0))], name+"_b", body)
    fluff(b, 3200, .024, tint)
    head = empty(name+"_head", (.20, 0, .98), body); head.rotation_euler = (rad(tilt), rad(nod), rad(look))
    h = blob([((0,0,0),(.375,.37,.355),(0,0,0)), ((.12,.12,-.09),(.23,.22,.20),(0,0,0)), ((.12,-.12,-.09),(.23,.22,.20),(0,0,0))], name+"_h", head)
    bare = [((.40,0,-.04),.17)]
    for s in (-1,1):
        e = Vector((.80,.60*s,.10)).normalized(); bare.append(((.375*e.x,.385*e.y,.36*e.z),.13)); k = Vector((.60,.80*s,-.26)).normalized(); bare.append(((.375*k.x,.385*k.y,.36*k.z),.085))
    fluff(h, 3200, .022, tint, bare)
    for k in (() if name in HATS else (-1, 0, 1)):   # a tuft
        tube([(-.02,.02*k,.33),(-.05,.05*k,.43),(-.10+.02*k,.09*k,.50)], .013, mat("tuft"+tint, tint, .7), head)
    # beak: a soft smile, wide and short
    ball((.415,0,-.045),(.135,.125,.042),ORANGE,head,(0,rad(8),0)); ball((.385,0,-.095),(.095,.092,.028),ORANGE,head,(0,rad(16),0))
    ball((.385,0,-.005),(.075,.07,.05),ORANGE,head,(0,rad(20),0))
    for s in (-1, 1):
        e = Vector((.80, .60*s, .10)).normalized()
        q = e.to_track_quat('X','Z').to_euler()
        ball(Vector((.375*e.x,.385*e.y,.36*e.z))*1.04,(.044,.086,.106),EYE,head,q)
        n = Vector((e.x, e.y, e.z)); side = Vector((-n.y, n.x, 0))
        c = Vector((.375*e.x,.385*e.y,.36*e.z)) + n*.052
        ball(c + side*(.024) + Vector((0,0,.038)),(.012,.026,.029),SHINE,head,q,16)
        ball(c - side*(.026) - Vector((0,0,.036)),(.008,.012,.013),SHINE,head,q,12)
        k = Vector((.60, .80*s, -.26)).normalized()
        ball(Vector((.375*k.x,.385*k.y,.36*k.z))*1.075,(.022,.066,.042),BLUSH,head,k.to_track_quat('X','Z').to_euler())
    wings = []
    for s in (-1, 1):
        w = empty(name+("_wl" if s > 0 else "_wr"), (.10, .30*s, .56), body)
        o = blob([((-.12,.045*s,-.07),(.22,.055,.13),(0,rad(-14),0)), ((-.28,.05*s,-.05),(.11,.04,.065),(0,rad(12),0))], name+"_w", w, .022, 6)
        fluff(o, 900, .020, tint); wings.append(w)
    feet = []
    for s in (-1, 1):
        f = empty(name+("_fl" if s > 0 else "_fr"), (.02, .14*s, 0), root)
        cyl((0,0,.10),.027,.2,ORANGE,f)
        for a in (-26, 0, 26):
            ball((.075*math.cos(rad(a))+.01,.075*math.sin(rad(a)),.022),(.085,.030,.020),ORANGE,f,(0,0,rad(a)))
        ball((.06,0,.017),(.075,.065,.014),ORANGE,f); feet.append(f)
    d = dict(root=root, body=body, head=head, wl=wings[1], wr=wings[0], fl=feet[1], fr=feet[0], name=name)
    if props: props(d)
    return d

# ---------- one prop each. wl = the wing on the camera side (+Y)
def lift(d, a=-40, out=22): d["wl"].rotation_euler = (rad(out), rad(a), 0)
def quill(d):
    lift(d, -58, 30); h = d["head"]; g = mat("glass", "#2A2350", .25, coat=1)
    for s in (-1, 1):
        e = Vector((.80,.60*s,.10)).normalized(); q = e.to_track_quat('Z','Y').to_euler()
        torus(Vector((.375*e.x,.385*e.y,.36*e.z))+e*.088,.132,.013,g,h,q)
    tube([(.447,-.125,.055),(.480,0,.085),(.447,.125,.055)],.012,g,h)
    p = empty("pencil",(-.16,.47,.66),d["body"]); p.rotation_euler = (rad(-16),rad(-24),0)
    cyl((0,0,.12),.062,.78,mat("pencil","#FF5D73",.35,coat=.4),p,v=6,bevel=.006); cyl((0,0,-.34),.062,.14,mat("wood","#F6CFA0",.6),p,(rad(180),0,0),v=24,r2=.016,bevel=0)
    cyl((0,0,-.415),.018,.035,INK,p,(rad(180),0,0),v=16,r2=.002,bevel=0); cyl((0,0,.535),.066,.07,mat("ferrule","#C9D2F2",.25,metal=.9),p); cyl((0,0,.61),.060,.09,mat("rubber","#FFA7C4",.6),p,bevel=.03)
def echo(d):
    h = d["head"]; m = mat("phones","#19B5A5",.3,coat=.6); c = mat("cushion","#0D5F63",.6)
    pts = [(0, .425*math.cos(rad(a)), .425*math.sin(rad(a))) for a in range(-2, 183, 12)]
    tube(pts,.042,m,h)
    for s in (-1,1):
        cyl((0,.425*s,-.02),.155,.10,m,h,(rad(90),0,0),bevel=.03); cyl((0,.375*s,-.02),.12,.06,c,h,(rad(90),0,0),bevel=.025)
        cyl((0,.478*s,-.02),.055,.012,mat("dot","#FFE9A8",.4),h,(rad(90),0,0),bevel=.004)
    lift(d,-52,30)
    p = empty("mic",(.40,.46,.60),d["body"]); p.rotation_euler = (rad(-10),rad(18),0)
    cyl((0,0,-.02),.045,.30,INK,p,r2=.058); ball((0,0,.19),(.098,.098,.105),mat("grille","#C9D2F2",.35,metal=.85),p); torus((0,0,.15),.092,.016,m,p)
def clap(d):
    lift(d,-50,34); p = empty("clapper",(.36,.50,.44),d["body"]); p.scale = (.86,)*3; p.rotation_euler = (rad(-6),rad(-6),rad(12))
    m = mat("slate","#3B2F7A",.4,coat=.3)
    box((0,0,-.02),(.56,.05,.38),m,p); t = empty("t",(-.27,0,.20),p); t.rotation_euler.y = rad(-24)
    for par, z in ((p,.205),(t,.04)):
        x0 = 0 if par is p else .27
        box((x0,0,z),(.56,.052,.085),WHITE,par,bevel=.012)
        for i in range(4): 
            o = box((x0-.20+.14*i,0,z),(.062,.0545,.0855),m,par,bevel=.004)
            for v in o.data.vertices: v.co.x += (v.co.z)*.55*(1 if par is p else -1)
    y = mat("lines","#C8BEFF",.5)
    for z,w in ((.06,.40),(-.03,.40),(-.12,.24)): box((-.20+w/2,.028,z),(w,.006,.022),y,p,bevel=.003)
    tri = cyl((.17,.028,-.12),.055,.008,mat("play","#FF5D73",.4),p,(rad(90),rad(90),0),v=3,bevel=.004)
def dab(d):
    h = d["head"]; m = mat("beret","#E8437F",.75); g = empty("beret",(-.06,.05,.335),h); g.scale = (1.12,)*3; g.rotation_euler = (rad(-16),rad(-10),0)
    ball((0,0,.045),(.34,.34,.10),m,g); torus((.02,0,-.01),.245,.03,m,g); tube([(0,0,.13),(.01,0,.18),(-.02,0,.215)],.016,m,g)
    lift(d,-60,30); p = empty("brush",(-.14,.48,.74),d["body"]); p.rotation_euler = (rad(-14),rad(-22),0); p.scale = (1.15,)*3
    cyl((0,0,-.08),.022,.62,mat("handle","#4C6FFF",.3,coat=.6),p,r2=.036); cyl((0,0,.27),.044,.11,mat("ferrule","#C9D2F2",.25,metal=.9),p)
    ball((0,0,.37),(.052,.052,.10),mat("bristle","#F6CFA0",.8),p); ball((0,0,.43),(.055,.055,.075),mat("paint","#E8437F",.12,coat=1),p)
def lolli(d):
    h = d["head"]; m = mat("cap","#1E2A78",.55); c = empty("cap",(-.03,0,.315),h); c.rotation_euler.y = rad(-9); c.scale = (1.12,1.12,1.25)
    cyl((0,0,.03),.26,.10,m,c,r2=.275,bevel=.02); ball((0,0,.10),(.315,.315,.085),m,c); ball((.22,0,-.005),(.20,.20,.018),EYE,c,(0,rad(10),0))
    ball((.268,0,.055),(.02,.045,.045),mat("badge","#FFC21A",.25,metal=.6),c)
    # sash
    sa = mat("sash","#FF6A2B",.5)
    torus((.10,0,.52),.375,.030,sa,d["body"],(rad(38),rad(6),0)).scale = (1.09,1.06,1.5)
    lift(d,-86,34); p = empty("paddle",(-.20,.50,.66),d["body"]); p.rotation_euler = (rad(-5),rad(-9),0)
    cyl((0,0,.25),.028,1.25,WHITE,p)
    for i in range(3): cyl((0,0,-.18+.3*i),.0285,.10,mat("green","#12B76A",.35,coat=.4),p,bevel=0)
    f = empty("disc",(0,0,1.06),p); f.rotation_euler = (rad(4),0,rad(12))
    cyl((0,0,0),.33,.055,mat("green","#12B76A",.35),f,(rad(90),0,0),bevel=.02); cyl((0,.006,0),.275,.058,WHITE,f,(rad(90),0,0),bevel=.012)
    tube([(.125,.045,.02),(.035,.045,-.095),(-.14,.045,.115)],.036,mat("green","#12B76A",.35),f).data.splines[0].type='POLY'
def zipp(d):
    m = mat("bag","#2F6BFF",.5); h = d["head"]
    torus((.08,0,.56),.36,.022,m,d["body"],(rad(-40),rad(0),0)).scale = (1,1,1.6)
    b = empty("bag",(-.10,.44,.40),d["body"]); b.rotation_euler = (rad(-8),0,0)
    box((0,0,0),(.40,.13,.27),m,b,bevel=.035); box((0,.06,.05),(.41,.035,.18),mat("flap","#1E4FD6",.5),b,bevel=.016); ball((0,.085,-.025),(.022,.012,.022),mat("badge","#FFC21A",.25,metal=.6),b)
    box((.05,-.01,.17),(.22,.012,.16),WHITE,b,(0,rad(12),0),.004); 
    c = empty("vis",(-.03,0,.32),h); c.scale = (1.15,1.15,1.35); c.rotation_euler.y = rad(-8); cyl((0,0,.04),.265,.13,m,c,r2=.24,bevel=.03); ball((.24,0,-.01),(.17,.19,.018),mat("flap","#1E4FD6",.5),c,(0,rad(10),0))
    box((.262,0,.05),(.008,.12,.08),WHITE,c,(0,rad(-8),0),.003)
    # paper plane
    me = bpy.data.meshes.new("plane"); me.from_pydata([(.34,0,0),(-.24,.25,.05),(-.17,.035,0),(-.24,-.25,.05),(-.17,-.035,0),(-.20,0,-.13)],[],[(0,1,2),(0,4,3),(0,2,5),(0,5,4)])
    o = bpy.data.objects.new("plane",me); col.objects.link(o); o.parent = d["root"]; o.scale = (1.35,)*3; o.location = (-.10,.10,1.86); o.rotation_euler = (rad(-32),rad(-16),rad(8)); me.materials.append(mat("paper","#FFFFFF",.5,emit=.35))
    s = o.modifiers.new("s",'SOLIDIFY'); s.thickness = .008; d["plane"] = o
def tally(d):
    h = d["head"]; b = empty("chart",(-.02,0,.375),h); b.scale = (1.15,)*3; b.rotation_euler = (rad(-3),rad(0),rad(-look_of["Tally"]+6))
    box((0,0,.015),(.56,.22,.035),mat("tray","#3B2F7A",.4,coat=.3),b)
    for i,(z,c) in enumerate(((.38,"#FF5D73"),(.27,"#19B5A5"),(.16,"#4C6FFF"))): box((-.17+.17*i,0,.035+z/2),(.125,.14,z),mat("bar%d"%i,c,.3,coat=.6),b,bevel=.025)
    d["wl"].rotation_euler = (rad(26),rad(8),0); d["wr"].rotation_euler = (rad(-26),rad(8),0)

look_of = {"Quill":46,"Echo":52,"Clap":40,"Dab":56,"Lolli":44,"Zip":50,"Tally":48}
CREW = [("Quill",quill,3,0),("Echo",echo,-7,-4),("Clap",clap,4,0),("Dab",dab,8,2),("Lolli",lolli,-3,-2),("Zip",zipp,5,-8),("Tally",tally,0,0)]
random.seed(7); GAP = 1.36; ducks = []
for i,(n,fn,tilt,nod) in enumerate(CREW):
    if ONLY and n != ONLY: continue
    ducks.append((i, duck(n, 0 if ONLY else (3-i)*GAP, 0, yaw=10, look=look_of[n], tilt=tilt, nod=nod, props=fn)))

# ---------- the film strip they walk on
STEP = .40
def strip():
    root = empty("strip"); film = mat("film","#2B2059",.28,coat=.5); L = 15
    e = .70
    box((0,0,-.045),(L*2,1.72-.44,.05),film,root,bevel=.006)
    for s in (-1,1):
        box((0,s*.86,-.045),(L*2,.05,.05),film,root,bevel=.006); box((0,s*.655,-.045),(L*2,.05,.05),film,root,bevel=.006)
        n = int(L*2/STEP)
        for k in range(-n//2,n//2+1): box((k*STEP,s*.757,-.045),(STEP-.22,.17,.05),film,root,bevel=.006)
    fr = [mat("f%d"%i,c,.35,coat=.4) for i,c in enumerate(("#FF93AC",))]
    for k in range(-18,19): box((k*STEP*2,0,-.024),(STEP*2-.10,1.10,.02),fr[0],root,bevel=.03)
    return root
if mode != "solo": st = strip(); st.location.z = 0

# ---------- world, water, sun
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; nt = w.node_tree; nd = nt.nodes; nd.clear()
tc = nd.new("ShaderNodeTexCoord"); sp = nd.new("ShaderNodeSeparateXYZ"); rp = nd.new("ShaderNodeValToRGB"); bg = nd.new("ShaderNodeBackground"); o_ = nd.new("ShaderNodeOutputWorld")
nt.links.new(tc.outputs["Generated"],sp.inputs[0]); nt.links.new(sp.outputs["Z"],rp.inputs[0]); nt.links.new(rp.outputs[0],bg.inputs[0]); nt.links.new(bg.outputs[0],o_.inputs[0])
cr = rp.color_ramp; cr.elements[0].position = 0; cr.elements[0].color = lin("#FFC9B8"); cr.elements[1].position = 1; cr.elements[1].color = lin("#6C7BFF")
for p_, c_ in ((.05,"#FFB9C6"),(.13,"#D9B4FF"),(.30,"#A3A8FF")): e_ = cr.elements.new(p_); e_.color = lin(c_)
bg.inputs[1].default_value = .95
def area(loc, tgt, e, size, c):
    l = bpy.data.lights.new("a",'AREA'); l.energy = e; l.size = size; l.color = lin(c)[:3]
    o = bpy.data.objects.new("a",l); col.objects.link(o); o.location = loc; o.rotation_euler = (Vector(tgt)-Vector(loc)).to_track_quat('-Z','Y').to_euler(); return o
if mode == "solo":
    fl = mat("floor","#B9B2FF",.7); bpy.ops.mesh.primitive_plane_add(size=60); finish(last(), fl)
    bpy.ops.mesh.primitive_plane_add(size=60, location=(0,-9,0), rotation=(rad(90),0,0)); finish(last(), fl)
    area((3,5,5),(0,0,.7),420,3,"#FFF0DC"); area((-4,2,3),(0,0,.7),120,4,"#C9CFFF"); area((-2,-4,4),(0,0,1),360,2,"#FFD0E0")
else:
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0,0,-.16)); wa = last()
    m = mat("water","#8E8BFF",.06); n = m.node_tree; b = n.nodes["Principled BSDF"]; b.inputs["Specular IOR Level"].default_value = 1; b.inputs["IOR"].default_value = 1.9
    ns = n.nodes.new("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 1.1; mp = n.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.5,1.6,1); t2 = n.nodes.new("ShaderNodeTexCoord")
    bp = n.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .10; bp.inputs["Distance"].default_value = .2
    n.links.new(t2.outputs["Object"],mp.inputs[0]); n.links.new(mp.outputs[0],ns.inputs[0]); n.links.new(ns.outputs[0],bp.inputs["Height"]); n.links.new(bp.outputs[0],b.inputs["Normal"]); finish(wa,m)
    # the sun, behind the line
    cyl((-6.8,-46,.8),8.6,.1,mat("sun","#FFE3B0",1,emit=1.25),None,(rad(90),0,0),v=128,bevel=0)
    # clouds resting on the horizon
    cm = mat("cloud","#FFE9F4",.9,0,emit=.28)
    for cx,cy,cs in ((11,-40,1.7),(-24.5,-40,2.1),(3.6,-44,1.0),(-17.6,-44,.9)):
        for dx,dz,r in ((0,0,1),(-1.1,-.2,.75),(1.15,-.15,.8),(.5,.55,.75),(-2,-.42,.5),(2.05,-.38,.55)): ball((cx+dx*cs,cy,.55*cs+dz*cs),(r*cs,r*cs*.6,r*cs*.86),cm)
    area((7,9,8),(0,0,.6),2300,5,"#FFF3DC"); area((-9,6,5),(0,0,.6),420,6,"#CFD3FF"); area((-3,-9,5),(0,0,.8),1500,5,"#FFC7B0")

cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c",cam); col.objects.link(co); sc.camera = co
def aim(loc, tgt, lens): co.location = loc; co.rotation_euler = (Vector(tgt)-Vector(loc)).to_track_quat('-Z','Y').to_euler(); cam.lens = lens
if mode == "solo": aim((2.6,6.2,1.55),(-.03,.05,.80 if ONLY not in ("Lolli","Zip") else (.98 if ONLY=="Lolli" else 1.02)),108 if ONLY not in ("Lolli","Zip") else 84)
elif mode == "banner": aim((2.6,17.5,2.55),(.0,0,1.18),62)
elif mode == "social": aim((2.6,17.5,2.75),(.0,0,1.86),59)
cam.dof.use_dof = mode != "solo"; cam.dof.focus_distance = 17.5; cam.dof.aperture_fstop = .9

r = sc.render; r.engine = 'CYCLES'; sc.cycles.samples = S; sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.max_bounces = 6; sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = .03
r.resolution_x, r.resolution_y = W, H; r.use_persistent_data = True; r.film_transparent = "--alpha" in A
sc.view_settings.view_transform = 'Standard' if "--std" in A else 'Khronos PBR Neutral'
if sc.view_settings.view_transform == 'AgX': sc.view_settings.look = 'AgX - Medium High Contrast'
sc.view_settings.exposure = .35
r.image_settings.file_format = 'PNG'

base = {d["name"]: (d["head"].rotation_euler.copy(), d["wl"].rotation_euler.copy()) for _, d in ducks}
def pose(t):
    """one loop = two steps; the strip slides back one frame picture (4 holes) under them"""
    for i, d in ducks:
        a = 2*math.pi*(t + i*.31); s, c = math.sin(a), math.cos(a)
        d["body"].location.z = .035*abs(s); d["body"].rotation_euler = (rad(4.5)*c, rad(1.5)*math.sin(2*a), 0)
        h, wl = base[d["name"]]; d["head"].rotation_euler = (h.x - rad(3.5)*c, h.y + rad(2.5)*math.cos(2*a), h.z)
        for f, q in (("fl", a), ("fr", a+math.pi)):
            d[f].location.x = .02 + .15*math.cos(q); d[f].location.z = max(0, .10*math.sin(q)); d[f].rotation_euler.y = rad(22)*max(0, math.sin(q))
        if "plane" in d: d["plane"].location.z = 1.86 + .06*math.sin(a+1); d["plane"].rotation_euler.x = rad(-32+5*c)
if mode == "solo" and f1 == f0: r.filepath = out; bpy.ops.render.render(write_still=True)
elif len(P) <= 5: pose(.12); r.filepath = out; bpy.ops.render.render(write_still=True)
else:
    for f in range(f0, f1):
        t = f/N; pose(t); st.location.x = -STEP*2*t
        r.filepath = f"{out}{f:03d}.png"; bpy.ops.render.render(write_still=True)
