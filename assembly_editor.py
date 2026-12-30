"""Temporary orthographic canvas for CPC profile assemblies."""
import math
from copy import deepcopy
from types import SimpleNamespace
import bpy, gpu, blf
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_point_line
from bpy.props import StringProperty, BoolProperty, FloatProperty, EnumProperty
from . import assemblies as model, user_profiles as lib, viewport_overlay as overlay

from . import semantic_gestures as gestures, dimension_tools, construction_snap, dimension_layout

session=None
V=Vector
WHITE=(.9,.94,1,1)
BLUE=(.22,.72,1,1)
MINT=(.22,1,.69,1)
GOLD=(1,.7,.25,1)
GREY=(.47,.55,.65,1)

def project(p,a,b):
    if (b-a).length<1e-12:return a
    _,t=intersect_point_line(p,a,b)
    return a+(b-a)*min(1,max(0,t))

def data(m):
    spl=model.shapes(m)
    paths=[[V(v) for v in path] for path in lib._sample_geometry({'splines':spl},32)]
    lo,hi=model.bounds(spl)
    corners=[lo,V((hi.x,lo.y)),hi,V((lo.x,hi.y)),lo]
    box=corners if m['role']=='PROFILE' else paths[0]
    ends=[]
    if m['role']=='PROFILE':
        mat=model.frame(m)
        for s in m["geometry"]["splines"]:
            if not s.get('cyclic'):
                pts=model.points(s)
                ends.extend((mat @ V(p['co'][:3])).to_2d() for p in (pts[0],pts[-1]))
    anchors=ends+box[:-1]+[(a+b)*.5 for a,b in zip(box,box[1:])]+[(hi+lo)*.5]
    return SimpleNamespace(paths=paths,lo=lo,hi=hi,box=box,ends=ends,anchors=anchors)

def hit(d,p):
    # Reject distant spans by their cached bounds before projecting the cursor.
    if not hasattr(d,'segments'):
        d.segments=[(a.x,a.y,b.x-a.x,b.y-a.y,(b-a).length_squared)
                    for path in d.paths for a,b in zip(path,path[1:])]
    best=math.inf
    for x,y,dx,dy,length in d.segments:
        u,v=p.x-x,p.y-y
        if min(u*u,(u-dx)**2)>best and u*(u-dx)>0:continue
        if min(v*v,(v-dy)**2)>best and v*(v-dy)>0:continue
        t=max(0.,min(1.,(u*dx+v*dy)/length)) if length else 0.
        best=min(best,(u-dx*t)**2+(v-dy*t)**2)
    return math.sqrt(best)

class Canvas:
    def __init__(self,c,target):
        self.hidden_dimensions=[]
        self.target=target
        self.doc=model.convert_units(model.read(target),c) if target else model.empty(c)
        self.members=self.doc['members']
        self.index=len(self.members)-1
        self.name=target.name if target else "CPC Assembly"
        self.area=c.area
        self.scene=c.scene
        self.region=next(r for r in c.area.regions if r.type=='WINDOW')
        self.scale=c.preferences.system.ui_scale or 1.0
        self.zoom=2200*c.scene.unit_settings.scale_length
        self.center=V((0,0))
        self.cache={}
        self.whole=False
        self.hover=-1
        self.left_pan=False
        self.last_click=None
        self.handle_drag=False
        self.preview=False
        self.snap=self.pan=self.move=None
        self.axis=None
        self.mode=''
        self.picker=False
        self.error=''
        self.history=[]
        self.dirty_drag=False
        self.fit()

    @property
    def active(self):
        return self.members[self.index] if 0<=self.index<len(self.members) else None

    def view(self,m):
        key=m['id']
        if key not in self.cache:self.cache[key]=data(m)
        return self.cache[key]

    def touch(self):
        self.hover=-1
        self.cache.clear()
        self.area.tag_redraw()

    def screen(self,p):
        return (V(p)-self.center)*self.zoom+V((self.region.width*.45,self.region.height*.5))

    def world(self,p):
        return (p-self.screen((0,0)))/self.zoom

    def fit(self):
        pts=[V(self.doc['origin'])]
        for m in self.members:
            d=self.view(m)
            pts.extend((d.lo,d.hi))
        a,b=[V((f(p.x for p in pts),f(p.y for p in pts))) for f in (min,max)]
        self.center=(a+b)*.5
        if (a-b).length>1e-8:
            self.zoom=.64*min(self.region.width/max(b.x-a.x,1e-9),self.region.height/max(b.y-a.y,1e-9))

    def extents(self,selection=False):
        """Assembly XY bounds include returns, independent of the render resolution."""
        if selection and not self.whole:
            d=self.view(self.active)
            return d.lo,d.hi
        boxes=[self.view(m) for m in self.members if m['role']=='PROFILE' or selection]
        if not boxes:return None
        return (V(tuple(min(d.lo[k] for d in boxes) for k in (0,1))),
                V(tuple(max(d.hi[k] for d in boxes) for k in (0,1))))

    def handles(self):
        if self.preview or self.mode or not (self.active or self.whole and self.members):
            return {}
        lo,hi=map(self.screen,self.extents(True))
        pad=29*self.scale
        return {'ROTATE':V(((lo.x+hi.x)*.5,hi.y+pad)),
                'SCALE':hi+V((pad*.8,pad*.8))}

    def pivot(self):
        if self.whole:return V(self.doc['origin'])
        d=self.view(self.active)
        return (d.lo+d.hi)*.5

    def capture(self):
        targets=self.members if self.whole else [self.active]
        self.base=[(m,m.copy()) for m in targets]
        self.center_of_action=self.pivot()

    def transform(self,angle=0.,factor=1.,flip=None,translation=None):
        origin=self.center_of_action
        rotation=Matrix.Rotation(angle,2)
        for m,b in self.base:
            pos=V((b['x'],b['y']))
            if translation is not None:
                pos+=translation
            else:
                rel=pos-origin
                if flip:
                    rel[0 if flip=='FX' else 1]*=-1
                    m[flip.lower()]=-b[flip.lower()]
                    m['angle']=-b['angle']
                else:
                    rel=(rotation @ rel)*factor
                    m['angle']=b['angle']+angle
                    m['scale']=b['scale']*factor
                pos=origin+rel
            m['x'],m['y']=pos
            self.cache.pop(m['id'],None)

    def begin_transform(self,kind,p,drag=False):
        self.record()
        self.capture()
        self.mode=kind
        self.handle_drag=drag
        self.numeric=''
        self.error=''
        self.last_vector=p-self.center_of_action
        self.radial=self.last_vector.length*self.zoom>=5
        self.distance=max(self.last_vector.length,1e-12)
        self.raw=0. if kind=='ROTATE' else 1.
        self.value=self.raw
        self.pointer=p.copy()

    def adjust(self,p,shift,ctrl):
        rotate=self.mode=='ROTATE'
        fine=gestures.FINE_FACTOR if shift else 1.
        if self.numeric:
            try:
                self.value=(gestures.parse_angle_degrees(self.numeric) if rotate
                            else gestures.parse_positive_factor(self.numeric))
                if abs(self.value)>1e6 or (not rotate and self.value<gestures.MIN_FACTOR):
                    raise ValueError
            except ValueError:
                self.error="Enter degrees" if rotate else "Enter a positive factor (min 0.001)"
                return
        else:
            if p is not None:
                v=p-self.center_of_action
                if self.radial:
                    if rotate:
                        if v.length*self.zoom>=2:
                            prev=self.last_vector
                            self.raw+=fine*math.atan2(prev.x*v.y-prev.y*v.x,prev.dot(v))
                            self.last_vector=v
                    else:
                        self.raw=max(gestures.MIN_FACTOR,self.raw+fine*(v.length-self.last_vector.length)/self.distance)
                        self.last_vector=v
                else:
                    # Starting on the pivot has no meaningful angle or radius.
                    self.raw+=fine*(p.x-self.pointer.x)*self.zoom*(.01 if rotate else .005)
                self.pointer=p.copy()
            if rotate:
                step=math.radians(self.scene.cpc_settings.rotation_snap_degrees)
                self.value=gestures.rotation_delta(self.raw,ctrl=ctrl,snap_radians=step*fine)
            else:
                step=gestures.SIZE_SNAP*fine
                self.value=max(gestures.MIN_FACTOR,round(self.raw/step)*step if ctrl else self.raw)
        self.error=''
        if rotate:self.transform(angle=self.value)
        else:self.transform(factor=self.value)

    def gesture_event(self,e,p):
        if e.type in {'ESC','RIGHTMOUSE'} and e.value=='PRESS':
            self.reset(True)
        elif e.type=='MOUSEMOVE' and not self.numeric:
            self.adjust(p,e.shift,e.ctrl)
        elif (e.type=='LEFTMOUSE' and e.value==('RELEASE' if self.handle_drag else 'PRESS')) or (
              e.type in {'RET','NUMPAD_ENTER'} and e.value=='PRESS'):
            if not self.error:self.reset()
        elif e.type in {'LEFT_CTRL','RIGHT_CTRL','LEFT_SHIFT','RIGHT_SHIFT'}:
            self.adjust(None,e.shift,e.ctrl)
        elif e.value=='PRESS':
            from .operators import CPC_OT_PlacePart
            ch=CPC_OT_PlacePart._numeric_char(e)
            if e.type=='BACK_SPACE':self.numeric=self.numeric[:-1]
            elif ch:self.numeric+=ch
            else:return
            self.adjust(None,e.shift,e.ctrl)

    def record(self):
        self.history.append((deepcopy(self.members),self.index,self.doc["origin"][:],self.whole))
        self.history=self.history[-30:]

    def undo(self):
        if self.history:
            items,self.index,self.doc['origin'],self.whole=self.history.pop()
            self.members[:]=items
            self.touch()

    def reset(self,revert=False):
        drag=self.mode=='DRAG'
        if revert and self.mode and (not drag or self.dirty_drag):self.undo()
        self.mode=''
        self.handle_drag=False
        self.base=[]
        self.axis=self.snap=self.move=None
        self.error=''
        if drag:
            self.hover=-1
            self.area.tag_redraw()
        else:self.touch()

    def start(self,pick=None,drag=False,pointer=None):
        self.inserting=False
        self.mode='DRAG' if drag else 'PLACE'
        self.dirty_drag=False
        m=self.active
        self.capture()
        start=V((m['x'],m['y']))
        self.last_move=pointer
        self.offset=V((0,0))
        self.move=(start,start.copy() if pick is None else pick.copy())

    def add(self,m):
        data(m)
        self.record()
        self.whole=False
        self.members.append(m)
        self.index=len(self.members)-1
        self.picker=False
        self.preview=False
        if len(self.members)==1:
            self.fit()
        self.start()
        self.inserting=True

    def nearest(self,p):
        candidates=[]
        for i,m in enumerate(self.members):
            if (self.whole or i==self.index) and self.mode!='ORIGIN':continue
            d=self.view(m)
            for j,v in enumerate(d.anchors):
                candidates.append(((v-p).length,0 if j<len(d.ends) else 1,i,v))
            for a,b in zip(d.box,d.box[1:]):
                v=project(p,a,b)
                candidates.append(((v-p).length,2,i,v))
        radius=12*self.scale/self.zoom
        near=[v for v in candidates if v[0]<radius]
        if not near:return None
        _,_,i,v=min(near,key=lambda t:(t[1]==2,round(t[0]*self.zoom,1),t[1]))
        return i,v

    def update(self,p,bypass=False,shift=False,ctrl=False):
        if self.mode=='ORIGIN':
            self.snap=None if bypass or ctrl else self.nearest(p)
            self.doc['origin']=list(self.snap[1] if self.snap else p)
        elif self.move:
            if self.mode=='DRAG' and not self.dirty_drag:self.record()
            self.dirty_drag=True
            _,pick=self.move
            if self.last_move is None:
                self.offset=p-pick
            else:
                self.offset+=(p-self.last_move)*(gestures.FINE_FACTOR if shift else 1.)
            self.last_move=p.copy()
            self.snap=None
            delta=self.offset.copy()
            if ctrl and not bypass:
                step=construction_snap.grid_step(self.scene.cpc_settings,SimpleNamespace(ctrl=True,shift=shift))
                delta=V(tuple(construction_snap.round_increment(q,step) for q in delta))
            elif not bypass and not shift:
                self.snap=self.nearest(pick+delta)
                if self.snap:delta=self.snap[1]-pick
            if self.axis:
                k=1 if self.axis=='X' else 0
                delta[k]=0
                if self.snap:self.snap=(self.snap[0],pick+delta)
            self.transform(translation=delta)

    def picks(self,p):
        radius=15*self.scale/self.zoom
        found=[]
        for i,m in enumerate(self.members):
            d=self.view(m)
            if not (d.lo.x-radius<=p.x<=d.hi.x+radius and d.lo.y-radius<=p.y<=d.hi.y+radius):continue
            dist=hit(d,p)
            q=min(d.anchors,key=lambda v:(p-v).length_squared)
            near=(q-p).length<=radius
            board=m['role']=='BOARD'
            if dist<=radius:
                rank=1 if board else 0
            elif near and not board:rank=2
            elif board:
                t=model.frame(m).inverted() @ p.to_3d()
                if not (0<=t.x<=m['width'] and 0<=t.y<=m['height']):continue
                rank=4
            elif d.lo.x<=p.x<=d.hi.x and d.lo.y<=p.y<=d.hi.y:rank=3
            else:continue
            found.append((rank,dist,-i,q if near else p))
        return [(-i,q) for _,_,i,q in sorted(found,key=lambda v:v[:3])]

    def click(self,p):
        for kind,position in self.handles().items():
            if (self.screen(p)-position).length<=12*self.scale:
                self.begin_transform(kind,p,True)
                return
        found=self.picks(p)
        if not found:
            self.whole=False
            self.index=-1
            self.last_click=None
            self.pan=p
            self.left_pan=True
            return
        ids=[i for i,_ in found]
        repeat=self.last_click is not None and (self.screen(p)-self.last_click).length<4*self.scale
        choice=(ids.index(self.index)+1)%len(ids) if repeat and self.index in ids else 0
        self.index,q=found[choice]
        self.last_click=self.screen(p)
        self.start(q,True,p)
        self.press=p

def text(x,y,value,color=WHITE):
    blf.position(0,x,y,0)
    blf.color(0,*color)
    blf.size(0,round(13*session.scale))
    blf.draw(0,value)

def lines(points,color,width=1.5):
    overlay._draw_lines([(p.x,p.y,0) for p in points],color,width)

def dotted(box):
    out=[]
    for a,b in zip(box,box[1:]):
        n=min(900,max(1,int((b-a).length/8)))
        for i in range(n):
            out.extend((a.lerp(b,i/n),a.lerp(b,(i+.48)/n)))
    return out

def arrow(origin,delta,label,color,scale):
    """Use the same labels and colors on the canvas and on the swept section."""
    if delta.length<1.e-5:return
    u=delta.normalized()
    side=V((-u.y,u.x))
    tip=origin+u*48*scale
    back=tip-u*9*scale
    lines([origin,tip,tip,back+side*4*scale,tip,back-side*4*scale],color,2.)
    blf.size(0,round(14*scale))
    blf.color(0,*color)
    pos=tip+u*17*scale
    blf.position(0,pos.x-9*scale,pos.y-5*scale,0)
    blf.draw(0,label)


def section_axes(obj):
    """Map the editor's original +X/+Y through current profile placement."""
    from . import geometry
    profile=geometry.sweep_profile(obj)
    if profile:
        if obj.data.dimensions!='2D':return None
        sp=obj.data.splines[0]
        pts=sp.bezier_points if sp.type=='BEZIER' else sp.points
        if len(pts)<2:return None
        p=pts[0].co.to_3d()
        t=pts[1].co.to_3d()-p
        if sp.type=='BEZIER' and pts[0].handle_right_type!='VECTOR':
            t=pts[0].handle_right-p
        if t.length<1.e-8:return None
        t.normalize()
        normal=V((0.,0.,1.))
        # Native 2D bevels orient outer closed rings clockwise and holes
        # counterclockwise independently of control point order.
        if sp.use_cyclic_u:
            def ring(s):
                points=s.bezier_points if s.type=='BEZIER' else s.points
                return [b.co.xy for b in points]
            poly=ring(sp)
            area=sum(a.cross(b) for a,b in zip(poly,poly[1:]+poly[:1]))
            inside=False
            for other in list(obj.data.splines)[1:]:
                if not other.use_cyclic_u:continue
                loop=ring(other)
                for a,b in zip(loop,loop[1:]+loop[:1]):
                    if (a.y>p.y)!=(b.y>p.y) and p.x<a.x+(p.y-a.y)*(b.x-a.x)/(b.y-a.y):
                        inside=not inside
            if (area>0)!=inside:t.negate()
        frame=Matrix((t.cross(normal),normal,t)).transposed().to_4x4()
        frame.translation=p
    elif obj and obj.type=='CURVE' and obj.get(model.KEY):
        profile=obj
        frame=Matrix.Identity(4)
    else:return None
    basis=obj.matrix_world @ frame @ model.transforms.build_profile_placement_matrix(
        model.transforms.profile_placement_state(profile))
    return basis.translation, basis.col[0].to_3d(),basis.col[1].to_3d()


def object_axes(c):
    if not c.scene.cpc_settings.viewport_guides:return
    if session or c.mode!='OBJECT' or not c.object or not c.object.select_get():return
    settings=c.scene.cpc_settings
    addon=c.preferences.addons.get(__package__)
    if getattr(getattr(addon,'preferences',None),'ui_tab',settings.ui_tab) not in {'SWEEP','ASSEMBLY'}:return
    axes=section_axes(c.object)
    if not axes:return
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    rv=c.region_data
    if not rv:return
    project=lambda q:location_3d_to_region_2d(c.region,rv,q)
    p,x,y=axes
    o=project(p)
    if o is None:return
    scale=overlay._ui_scale(c)
    for axis,label,color in ((x,'+X',GOLD),(y,'+Y',MINT)):
        unit=axis.normalized()
        b=project(p+unit*max(.0001,rv.view_distance*.02))
        if b is None:continue
        if (b-o).length<1.5*scale:
            # The depth direction is nearly end-on.
            mark='⊙' if (rv.view_matrix.to_3x3() @ unit).z>0 else '⊗'
            blf.size(0,round(14*scale))
            blf.color(0,*color)
            blf.position(0,o.x+8*scale,o.y+9*scale,0)
            blf.draw(0,mark+' '+label)
        else:arrow(o,b-o,label,color,scale)


def draw_controls(s):
    for kind,p in s.handles().items():
        lo,hi=map(s.screen,s.extents(True))
        r=8*s.scale
        if kind=='ROTATE':
            start=V((p.x,hi.y))
            color=GOLD
            outline=[p+r*V((math.cos(i*math.pi/12),math.sin(i*math.pi/12))) for i in range(25)]
        else:
            start=hi
            color=MINT
            outline=[p+r*V(v) for v in ((-1,-1),(1,-1),(1,1),(-1,1),(-1,-1))]
        lines([start,p+(start-p).normalized()*r],color,1.4)
        lines([v for a,b in zip(outline,outline[1:]) for v in (a,b)],color,2.)
        text(p.x+12*s.scale,p.y-5*s.scale,kind[0],color)
    if s.mode in ('ROTATE','SCALE'):
        anchor=s.screen(s.center_of_action)
        lines(dotted([anchor,s.screen(s.pointer)]),MINT,1.5)
        overlay._draw_points([(*anchor,0)],MINT,8*s.scale)

def draw_size(s,c):
    box=s.extents() if c.scene.cpc_settings.assembly_dimensions else None
    missing=[] if box is None else draw_measurements(s,c,box)
    if s.hidden_dimensions!=missing:
        s.hidden_dimensions=missing
        s.area.tag_redraw()

def draw_measurements(s,c,box):
    scale=s.scale
    bounds=(*s.screen(box[0]),*s.screen(box[1]))
    size=box[1]-box[0]
    left,right,bottom=overlay._hud_available(c) if getattr(c,'region',None) else (14,s.region.width-14,14)
    view=(left,bottom,right,s.region.height-90-20*scale)
    x,y=s.screen(s.doc['origin'])
    obstacles=[(x-10,y-10,x+10,y+10)]
    for x,y in s.handles().values():
        obstacles.append((x-12*scale,y-12*scale,x+26*scale,y+12*scale))
    if not s.preview:
        for m in s.members:
            if m['role']=='BOARD':
                d=s.view(m)
                obstacles.append((*s.screen(d.lo),*s.screen(d.hi)))
                x,y=s.screen((d.lo+d.hi)*.5)
                obstacles.append((x,y-4*scale,x+52*scale,y+15*scale))
    missing=[]
    blf.size(0,round(13*scale))
    for axis,prefix in enumerate(('W ','H ')):
        value=prefix+dimension_tools.format_context(c,size[axis])
        width,height=blf.dimensions(0,value)
        dims=(width+6*scale,max(18*scale,height+6*scale))
        result=dimension_layout.assembly_rail(axis,bounds,dims,view,obstacles,scale)
        if result is None:
            missing.append(value)
            continue
        start,end,label=result
        a,b=V(start),V(end)
        tick=V((4,4))*scale
        lines([a,b,a-tick,a+tick,b-tick,b+tick],GREY,1.2)
        text(label[0]+3*scale,label[1]+4*scale,value,WHITE)
        obstacles.extend([label,(*(a-tick),*(b+tick))])
    return missing

def paint():
    s=session
    context=bpy.context
    if not s or context.area!=s.area or context.region!=s.region:return
    w,h=s.region.width,s.region.height
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    batch=batch_for_shader(shader,'TRIS',{'pos':[(0,0,0),(w,0,0),(w,h,0),(0,h,0)]},indices=[(0,1,2),(0,2,3)])
    shader.bind()
    shader.uniform_float('color',(.055,.067,.085,1))
    batch.draw(shader)
    o=s.screen(s.doc['origin'])
    if not s.preview:
        spacing=10**math.ceil(math.log10(32/s.zoom))*s.zoom
        grid=[]
        for axis,size in enumerate((w,h)):
            v=o[axis]%spacing
            while v<size:
                grid.extend([V((0,v)),V((w,v))] if axis else [V((v,0)),V((v,h))])
                v+=spacing
        lines(grid,(.1,.12,.15,1),1)
        lines([V((0,o.y)),V((w,o.y)),V((o.x,0)),V((o.x,h))],(.22,.27,.32,1),1)
    for i,m in sorted(enumerate(s.members),key=lambda pair:pair[1]['role']):
        board=m['role']=='BOARD'
        if board and s.preview:continue
        d=s.view(m)
        active=(s.whole or i==s.index) and not s.preview
        hovered=s.hover==i and not s.preview and not s.mode
        color=BLUE if active else GOLD if hovered else GREY if board else WHITE
        for path in d.paths:
            pts=[s.screen(p) for p in path]
            lines([v for a,b in zip(pts,pts[1:]) for v in (a,b)],color,2.5 if active or hovered else 1.6)
            if board:
                a,b,c,e=pts[:4]
                lines([p for j in range(1,13) for p in (a.lerp(b,j/13),e.lerp(c,j/13))],(.23,.27,.32,1),1)
                text(*s.screen((d.lo+d.hi)*.5),"GUIDE",GREY)
        if active or (s.snap and s.snap[0]==i):
            lines(dotted([s.screen(v) for v in d.box]),GREY,1)
            overlay._draw_points([(*s.screen(v),0) for v in d.anchors],color,6*s.scale)
            overlay._draw_points([(*s.screen(v),0) for v in d.ends],GOLD,10*s.scale)
    if s.snap:
        overlay._draw_points([(*s.screen(s.snap[1]),0)],MINT,13*s.scale)
    lines([o+V(t) for t in ((-10,0),(10,0),(0,-10),(0,10))],GOLD,2)
    if context.scene.cpc_settings.viewport_guides and not s.preview:
        arrow(o,V((1,0)),'+X',GOLD,s.scale)
        arrow(o,V((0,1)),'+Y',MINT,s.scale)
    draw_controls(s)
    draw_size(s,context)
    title="OUTPUT PREVIEW" if s.preview else "WHOLE ASSEMBLY" if s.whole else "ASSEMBLY"
    text(20,h-65,title+"    "+s.name,MINT)
    tips={'ORIGIN':'Pick origin • Alt free','BACK':'Pick a parallel board edge',
          'PLACE':'Click to place','DRAG':'Release to place'}
    if s.mode in ('ROTATE','SCALE'):
        value=f"{math.degrees(s.value):.2f}°" if s.mode=='ROTATE' else f"{s.value:.4g}×"
        hint=f"{s.mode.title()}  {s.numeric or value}    Shift Fine   Ctrl Snap   Esc Cancel"
    elif s.move:
        axis="Flip" if s.inserting else "Axis"
        hint=tips[s.mode]+f"   X/Y {axis}   Shift Fine   Ctrl Grid   Alt Free"
    else:
        hint=tips.get(s.mode,"G Move    R Rotate    S Scale    X/Y Flip    A Whole    Del Delete")
    text(20,h-89,s.error or hint,GOLD if s.error else WHITE)

def draw():
    size=gpu.state.point_size_get() if hasattr(gpu.state,"point_size_get") else 1
    depth=gpu.state.depth_test_get()
    try:
        gpu.state.depth_test_set('NONE')
        paint()
    finally:
        gpu.state.depth_test_set(depth)
        gpu.state.point_size_set(size)

def board_pick(s,p):
    m=s.active
    inv=model.frame(m).inverted()
    candidates=[]
    for item in s.members:
        if item['role']!='BOARD':continue
        box=s.view(item).box
        for a,b in zip(box,box[1:]):
            candidates.append(((project(p,a,b)-p).length,a,b))
    if not candidates:raise ValueError("Add a guide board first")
    distance,a,b=min(candidates,key=lambda x:x[0])
    if distance*s.zoom>18*s.scale:raise ValueError("Click closer to a board edge")
    a,b=[(inv @ v.to_3d()).to_2d() for v in (a,b)]
    k=0 if abs(a.x-b.x)<abs(a.y-b.y) else 1
    if abs(a[k]-b[k])>1e-6*(a-b).length:raise ValueError("Board edge must align with profile axes")
    lo,hi=model.bounds(model.shapes(dict(m,close='OPEN'),local=True))
    pos=a[k]>=hi[k]-1e-8
    depth=a[k]-hi[k] if pos else lo[k]-a[k]
    if depth< -1e-8:raise ValueError("Pick an edge outside the profile")
    trial=dict(m,close='BACK',direction=(('LEFT','RIGHT'),('DOWN','UP'))[k][pos],depth=max(0.,depth))
    model.shapes(trial)
    m.update(trial)
    s.reset()

def action(s,cmd):
    if cmd=='UNDO':s.undo()
    elif cmd=='FRAME':s.fit()
    elif cmd=='WHOLE' and s.members:
        s.whole=not s.whole
        if s.index<0:s.index=0
    elif cmd=='PICKER':s.picker=not s.picker
    elif cmd=='PREVIEW':s.preview=not s.preview
    elif cmd=='ABORT':s.reset(True)
    elif cmd in ('ORIGIN','BACK'):
        s.record()
        s.mode=cmd
    elif s.active:
        m=s.active
        if cmd=='COPY':
            s.add(dict(deepcopy(m),id=model.uid()))
        elif cmd=='MOVE':
            s.record()
            s.start()
        elif cmd in ('DELETE','FX','FY'):
            s.record()
            if cmd=='DELETE':
                s.members.pop(s.index)
                s.index=len(s.members)-1
            else:
                s.capture()
                s.transform(flip=cmd)
    s.touch()

def finish():
    global session
    s=session
    if not s:return
    session=None
    bpy.types.SpaceView3D.draw_handler_remove(s.handler,'WINDOW')
    try:
        s.wm.event_timer_remove(s.timer)
        settings=s.scene.cpc_settings
        settings.library_kind=s.old_kind
        settings.user_profile_search=s.old_search
        if s.old_category in {item[0] for item in lib.category_enum_items(settings,None)}:
            settings.user_profile_category_filter=s.old_category
        if s.old_selected in {item[0] for item in lib.enum_items(settings,None)}:
            settings.user_profile_selected=s.old_selected
        s.area.tag_redraw()
    except (ReferenceError,RuntimeError):pass

class CPC_OT_Assembly(bpy.types.Operator):
    bl_idname="cpc.assembly"
    bl_label="Assembly Editor"
    edit:BoolProperty(default=False)

    @classmethod
    def poll(cls,c):
        return session is None and c.mode=='OBJECT' and c.area and c.area.type=='VIEW_3D' and not overlay.interaction_active()

    def invoke(self,c,e):
        return self.execute(c)

    def execute(self,c):
        global session
        settings=c.scene.cpc_settings
        target=current(c) if self.edit else None
        if self.edit and not target:return {'CANCELLED'}
        try:s=Canvas(c,target)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        s.old_kind=settings.library_kind
        lib.refresh_library(settings)
        s.old_selected=settings.user_profile_selected
        s.old_search=settings.user_profile_search
        s.old_category=settings.user_profile_category_filter
        settings.user_profile_search=''
        settings.user_profile_category_filter=lib.CATEGORY_ALL
        settings.library_kind='PROFILE'
        s.wm=c.window_manager
        s.window=c.window
        s.timer=s.wm.event_timer_add(.15,window=c.window)
        s.handler=bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_PIXEL')
        self.state=session=s
        c.window_manager.modal_handler_add(self)
        c.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def cancel(self,c):
        if session is self.state:finish()

    def modal(self,c,e):
        s=session
        if s is not self.state:return {'FINISHED'}
        if c.mode!="OBJECT" or c.scene!=s.scene or s.area not in list(s.window.screen.areas) or s.area.type!='VIEW_3D':
            finish()
            return {'CANCELLED'}
        if e.type=='TIMER':return {'PASS_THROUGH'}
        r=s.region
        mouse=V((e.mouse_x-r.x,e.mouse_y-r.y))
        outside=not (0<=mouse.x<r.width and 0<=mouse.y<r.height)
        if not outside:
            outside=any(v.type!='WINDOW' and v.width>2 and v.height>2 and
                        v.x<=e.mouse_x<v.x+v.width and v.y<=e.mouse_y<v.y+v.height for v in s.area.regions)
        if e.value=='RELEASE' and (e.type=='MIDDLEMOUSE' or e.type=='LEFTMOUSE' and s.left_pan):
            s.pan=None
            s.left_pan=False
            return {'RUNNING_MODAL'}
        if outside and not ((s.mode=='DRAG' or s.handle_drag) and e.type=='LEFTMOUSE' and e.value=='RELEASE'):
            return {'PASS_THROUGH'}
        p=s.world(mouse)
        key=e.type
        s.area.tag_redraw()
        if key=='MIDDLEMOUSE' and e.value=='PRESS':
            s.pan=p
            s.left_pan=False
            return {'RUNNING_MODAL'}
        if key=='MOUSEMOVE' and s.pan is not None:
            s.center+=s.pan-p
            return {'RUNNING_MODAL'}
        if key=='TRACKPADPAN':
            s.center-=V((e.mouse_x-e.mouse_prev_x,e.mouse_y-e.mouse_prev_y))/s.zoom
            return {'RUNNING_MODAL'}
        if s.mode in {'ROTATE','SCALE'} and key not in {'WHEELUPMOUSE','WHEELDOWNMOUSE'}:
            s.gesture_event(e,p)
            return {'RUNNING_MODAL'}
        if key in {'WHEELUPMOUSE','WHEELDOWNMOUSE'}:
            s.zoom=max(1,min(1e9,s.zoom*(1.18 if key=='WHEELUPMOUSE' else 1/1.18)))
            s.center+=p-s.world(mouse)
        elif key=='MOUSEMOVE':
            if not s.mode and not s.preview:
                hits=s.picks(p)
                s.hover=hits[0][0] if hits else -1
            elif s.mode!='DRAG' or s.dirty_drag or (s.press-p).length*s.zoom>3:
                s.update(p,getattr(e,"alt",False),e.shift,e.ctrl)
        elif s.move and key in {'LEFT_CTRL','RIGHT_CTRL','LEFT_SHIFT','RIGHT_SHIFT','LEFT_ALT','RIGHT_ALT'}:
            if s.dirty_drag:s.update(p,getattr(e,"alt",False),e.shift,e.ctrl)
        elif key=='LEFTMOUSE' and e.value=='RELEASE' and s.mode=='DRAG':
            s.reset()
        elif e.value=='PRESS':
            if key in {'RIGHTMOUSE','ESC'}:
                if s.mode:s.reset(True)
                elif s.preview:s.preview=False
                elif s.picker:s.picker=False
                else:s.index=-1;s.whole=False
            elif key=='HOME':s.fit()
            elif key=='N':return {'PASS_THROUGH'}
            elif not s.preview:
                if key in {'G','R','S'} and not s.mode and not s.active and s.members:
                    hits=s.picks(p)
                    s.index=hits[0][0] if hits else 0
                    s.whole=not hits
                if key=='LEFTMOUSE':
                    if s.mode=='BACK':
                        try:board_pick(s,p)
                        except ValueError as exc:s.error=str(exc)
                    elif s.mode:
                        s.update(p,getattr(e,"alt",False),e.shift,e.ctrl)
                        s.reset()
                    else:s.click(p)
                elif key in {'X','Y'} and s.move:
                    if s.inserting:
                        m=s.active
                        m['f'+key.lower()]*=-1
                        m['angle']=-m['angle']
                    else:
                        s.axis=None if s.axis==key else key
                    s.update(p,getattr(e,"alt",False),e.shift,e.ctrl)
                elif key in {'RET','NUMPAD_ENTER'} and s.move:s.reset()
                elif not s.mode:
                    if key=='Z' and e.ctrl:action(s,'UNDO')
                    elif key=='A':action(s,'WHOLE')
                    elif key in {'R','S'} and s.active:
                        s.begin_transform('ROTATE' if key=='R' else 'SCALE',p)
                    elif key in {'X','Y'}:action(s,'F'+key)
                    elif key=='G' and s.active:
                        s.record()
                        s.start(p,False,p)
                    elif s.whole:pass
                    elif key=='D' and e.shift:action(s,'COPY')
                    elif key=='DEL':action(s,'DELETE')
        return {'RUNNING_MODAL'}

def current(c):
    from . import geometry
    for obj in (c.object,geometry.sweep_profile(c.object),c.scene.cpc_settings.active_profile):
        if obj and obj.get(model.KEY):return obj
    only=[o for o in c.scene.objects if o.type=='CURVE' and o.get(model.KEY)]
    if len(only)==1:return only[0]
    return None

class CPC_OT_AssemblyAction(bpy.types.Operator):
    bl_idname="cpc.assembly_action"
    bl_label="Adjust Assembly"
    cmd:StringProperty()
    @classmethod
    def poll(cls,c):
        return session is not None and session.area==c.area

    def execute(self,c):
        s=session
        if not s:return {'CANCELLED'}
        try:
            if self.cmd=='CANCEL':finish()
            elif self.cmd=='ADD':
                settings=c.scene.cpc_settings
                meta=lib.selected_metadata(settings)
                if not meta or meta['profile_type']=='ASSEMBLY':raise ValueError("Select a profile")
                s.add(model.member(lib.load_document(meta['preset_path'])))
            else:action(s,self.cmd)
        except Exception as exc:
            self.report({'WARNING'},str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}

class CPC_OT_AssemblyCommit(bpy.types.Operator):
    bl_idname="cpc.assembly_commit"
    bl_label="Commit Assembly"
    @classmethod
    def poll(cls,c):
        return session is not None and session.area==c.area and not session.mode
    bl_options={'UNDO'}
    def execute(self,c):
        s=session
        if not s:return {'CANCELLED'}
        try:model.commit(c,s.doc,s.name,s.target)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        finish()
        return {'FINISHED'}

class CPC_OT_AssemblyAdjust(bpy.types.Operator):
    bl_idname="cpc.assembly_adjust"
    bl_label="Assembly Member"
    @classmethod
    def poll(cls,c):
        return session is not None and session.area==c.area and not session.mode
    kind:StringProperty()
    x:FloatProperty(name="Move X",subtype='DISTANCE',unit='LENGTH',precision=5)
    y:FloatProperty(name="Move Y",subtype='DISTANCE',unit='LENGTH',precision=5)
    angle:FloatProperty(name="Rotation",subtype='ANGLE')
    factor:FloatProperty(name="Scale by",default=1.,min=.001,max=1e6,precision=4)
    width:FloatProperty(name="Width",subtype='DISTANCE',unit='LENGTH',default=.1,min=1e-6,precision=5)
    height:FloatProperty(name="Thickness",subtype='DISTANCE',unit='LENGTH',default=.018,min=1e-6,precision=5)
    close:EnumProperty(name="Closure",items=[(k,l,"") for k,l in [('OPEN','Open'),('CORNER','Corner'),('BACK','Backing'),('DIRECT','Straight')]])
    flip:BoolProperty(name="Flip corner")
    direction:EnumProperty(name="Direction",items=[(v,v.title(),"") for v in ('LEFT','RIGHT','UP','DOWN')])
    depth:FloatProperty(name="Depth",subtype='DISTANCE',unit='LENGTH',min=0,precision=5)

    def invoke(self,c,e):
        s=session
        if not s:return {'CANCELLED'}
        self.error=''
        if self.kind!='NEW':
            self.x=self.y=0.
            m=s.active
            if not m:return {'CANCELLED'}
            self.before=deepcopy(m)
            self.angle=m['angle']
            self.factor=1.
            self.pivot=s.pivot()
            for k in ('width','height','depth'):
                if k in m:setattr(self,k,m[k]*m['scale'])
            if self.kind=='CLOSE':
                for k in ('close','flip','direction'):setattr(self,k,m[k])
        return c.window_manager.invoke_props_dialog(self,width=310)

    def draw(self,c):
        box=self.layout
        if self.kind=='CLOSE':
            box.prop(self,'close')
            if self.close=='CORNER':box.prop(self,'flip')
            if self.close=='BACK':
                box.prop(self,'direction')
                box.prop(self,'depth')
        else:
            if self.kind!='NEW':
                box.prop(self,'x')
                box.prop(self,'y')
                box.prop(self,'angle')
                box.prop(self,'factor')
            if self.kind=='NEW' or self.before['role']=='BOARD':
                box.prop(self,'width')
                box.prop(self,'height')
        if self.error:box.label(text=self.error,icon='ERROR')

    def trial(self):
        m=self.before.copy()
        if self.kind=='CLOSE':
            m.update(close=self.close,flip=self.flip,direction=self.direction,depth=self.depth/m['scale'])
        else:
            delta=self.angle-m['angle']
            rel=V((m['x'],m['y']))-self.pivot
            pos=self.pivot+(Matrix.Rotation(delta,2) @ rel)*self.factor+V((self.x,self.y))
            if m['role']=='BOARD':m.update(width=self.width/m['scale'],height=self.height/m['scale'])
            m.update(x=pos.x,y=pos.y,angle=self.angle,scale=m['scale']*self.factor)
        model.shapes(m)
        return m

    def check(self,c):
        if session and self.kind!='NEW' and hasattr(self,'before'):
            try:
                if self.kind=="CLOSE" and self.close=="CORNER" and not getattr(self,"corner_seen",False):
                    self.corner_seen=True
                    try:self.trial()
                    except ValueError:self.flip=not self.flip
                session.members[session.index]=self.trial()
                self.error=''
            except ValueError as exc:self.error=str(exc)
            session.touch()
        return True

    def cancel(self,c):
        if session and self.kind!='NEW':
            session.members[session.index]=self.before
            session.touch()

    def execute(self,c):
        s=session
        if not s:return {'CANCELLED'}
        if self.kind=='NEW':
            s.add(model.board(self.width,self.height))
        else:
            self.cancel(c)
            try:m=self.trial()
            except ValueError as exc:
                self.report({'WARNING'},str(exc))
                return {'CANCELLED'}
            s.record()
            s.members[s.index]=m
            s.touch()
        return {'FINISHED'}

class CPC_OT_SaveAssembly(bpy.types.Operator):
    bl_idname="cpc.save_assembly"
    bl_label="Save Assembly to Library"
    name:StringProperty(name="Name")
    category:StringProperty(name="Category")
    tags:StringProperty(name="Tags")
    update_existing:BoolProperty(name="Overwrite original assembly preset",default=False)

    def invoke(self,c,e):
        obj=current(c)
        if not obj:return {'CANCELLED'}
        self.name=obj.name
        self.category=self.tags=""
        src=lib._source_preset(c.scene.cpc_settings,obj.get('cpc_assembly_preset'))
        self.can_update=bool(src)
        if src:
            self.category,tags=lib._classification_metadata(src[1])
            self.tags=', '.join(tags)
        self.update_existing=False
        return c.window_manager.invoke_props_dialog(self)
    def draw(self,c):
        for k in ('name','category','tags'):self.layout.prop(self,k)
        if self.can_update:self.layout.prop(self,'update_existing')
    def execute(self,c):
        settings=c.scene.cpc_settings
        try:
            key=model.save(settings,current(c),self.name,self.category,self.tags,self.update_existing)
            settings.library_kind='ASSEMBLY'
            settings.user_profile_search=''
            settings.user_profile_category_filter=lib.CATEGORY_ALL
            settings.user_profile_selected=key
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        self.report({'INFO'},"Assembly saved")
        return {'FINISHED'}

def button(row,cmd,label):
    row.operator("cpc.assembly_action",text=label).cmd=cmd

def panel(layout,c):
    s=session
    settings=c.scene.cpc_settings
    if not s:
        layout.operator_context="INVOKE_DEFAULT"
        layout.operator("cpc.assembly",text="New Assembly",icon='ADD').edit=False
        obj=current(c)
        if not obj or not (c.object and (c.object==obj or getattr(c.object.data,"bevel_object",None)==obj)):
            layout.prop(settings,"active_profile",text="Profile / Assembly")
        if obj:
            box=layout.box()
            box.label(text=obj.name)
            box.operator("cpc.assembly",text="Edit Assembly").edit=True
            box.operator("cpc.save_assembly",text="Save to Library")
        layout.label(text="Load saved assemblies in Library")
        return
    if c.area!=s.area:
        layout.label(text="Editing in another viewport")
        return
    layout.operator_context='INVOKE_DEFAULT'
    header=layout.row(align=True)
    header.label(text=f"{s.name}   •   {len(s.members)} members")
    header.prop(settings,"assembly_dimensions",text="",icon='DRIVER_DISTANCE',toggle=True)
    if settings.assembly_dimensions:
        layout.prop(settings,"measure_units",text="Units")
        for value in s.hidden_dimensions:
            layout.label(text=value)
        if settings.measure_units in {'ARCH','FRACTION'}:
            row=layout.row(align=True)
            row.prop(settings,"measure_fraction_mode",text="")
            row.prop(settings,"measure_denominator",text="Den")
    if not s.mode:
        layout.label(text="Pan with MMB • Click again to cycle")
    if s.mode:
        layout.label(text={"ROTATE":"Rotate • Shift fine, Ctrl snap","SCALE":"Scale • Shift fine, Ctrl snap","BACK":"Click a guide board edge","ORIGIN":"Pick the sweep origin","PLACE":"Click in viewport to place","DRAG":"Drag to move"}[s.mode])
        button(layout,'ABORT','Cancel action')
        return
    if not s.preview:
        row=layout.row(align=True)
        button(row,'PICKER','Add Profile')
        row.operator("cpc.assembly_adjust",text="Add Board").kind='NEW'
        if s.picker:
            box=layout.box()
            box.prop(settings,"user_profile_category_filter",text="")
            box.prop(settings,"user_profile_search",text="",icon='VIEWZOOM')
            box.prop(settings,"user_profile_selected",text="")
            box.template_icon_view(settings,"user_profile_selected",show_labels=True,scale=4)
            row=box.row()
            button(row,"ADD","Place Profile")
            row.operator("cpc.refresh_user_profiles",text="",icon='FILE_REFRESH')
        m=s.active
        if s.members:
            layout.operator("cpc.assembly_action",text="Whole Assembly (A)",depress=s.whole).cmd="WHOLE"
        if s.whole:
            row=layout.row(align=True)
            button(row,'MOVE','Move')
            button(row,'FX','Flip X')
            button(row,'FY','Flip Y')
        elif m:
            box=layout.box()
            box.label(text=m['name'])
            if settings.assembly_dimensions:
                d=s.view(m)
                box.label(text=" × ".join(dimension_tools.format_context(c,v) for v in d.hi-d.lo))
            row=box.row(align=True)
            button(row,'MOVE','Move')
            row.operator("cpc.assembly_adjust",text="Transform").kind="EDIT"
            row=box.row(align=True)
            for k,l in [('FX','Flip X'),('FY','Flip Y'),('COPY','Copy'),('DELETE','Delete')]:button(row,k,l)
            spl=m.get("geometry",{}).get("splines",[])
            if len(spl)==1 and not spl[0].get('cyclic'):
                box.operator("cpc.assembly_adjust",text="Close Profile • "+m["close"].title()).kind="CLOSE"
                if any(item["role"]=="BOARD" for item in s.members):
                    button(box,'BACK','Close to Board Edge')
        row=layout.row(align=True)
        button(row,'ORIGIN','Set Origin')
        button(row,'FRAME','Frame')
        button(row,'UNDO','Undo')
    button(layout,'PREVIEW','Return to Layout' if s.preview else 'Preview Output')
    row=layout.row(align=True)
    row.operator("cpc.assembly_commit",text="Commit",icon='CHECKMARK')
    button(row,'CANCEL','Cancel')

classes=(CPC_OT_Assembly,CPC_OT_AssemblyAction,CPC_OT_AssemblyCommit,CPC_OT_AssemblyAdjust,CPC_OT_SaveAssembly)

@bpy.app.handlers.persistent
def cleanup(*_):
    finish()

def register():
    for cls in classes:bpy.utils.register_class(cls)
    bpy.app.handlers.load_pre.append(cleanup)

def unregister():
    finish()
    if cleanup in bpy.app.handlers.load_pre:bpy.app.handlers.load_pre.remove(cleanup)
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
