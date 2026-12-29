"""Direct editing of single-path architectural components."""
import math
import bpy
from bpy_extras import view3d_utils as view
from mathutils import Matrix, Vector as V
from . import (architectural_components as arch, architectural_recipes as recipes,
               compound_geometry as compound, construction_snap as snap, geometry,
               library, primitives, semantic_paths, viewport_overlay as hud)
from .bezier_handle_tools import local_mouse

CYMA = {'CYMA_RECTA_PROFILE', 'CYMA_REVERSA_PROFILE'}
ROUND = {'OVOLO_PROFILE', 'CAVETTO_PROFILE', 'TORUS_PROFILE'}
NOSE='NOSE_COVE_PROFILE'
REBATE='REBATE_PROFILE'
STEP, GROOVE, BEAD = 'STEP_PROFILE', 'V_GROOVE_PROFILE', 'QUIRK_BEAD'
KINDS = ROUND | CYMA | {STEP,GROOVE,BEAD,NOSE,REBATE,'LINE_PROFILE', 'CHAMFER_PROFILE', 'SCOTIA_PROFILE'}
OWNER = 'COMPONENT_HANDLES'
active = None


def project(region, rv, point):
    return view.location_3d_to_region_2d(region, rv, point)


def guides(context, refs, point):
    for ref in refs:
        a, b = (project(context.region, context.space_data.region_3d, q) for q in (ref,point))
        if a is None or b is None:
            continue
        count = min(300, max(1, int((b-a).length / (9*hud._ui_scale(context)))))
        coords = [(*a.lerp(b,(i+j)/count),0) for i in range(count) for j in (0,.52)]
        hud._draw_lines(coords, hud._COLOR_ACTIVE, 1.4)


def size_vector(kind,p,anchor):
    spans=semantic_paths.generate(kind,p).segments
    fixed=V(spans[-1].p1 if anchor else spans[0].p0)
    free=V(spans[int(p['start_enabled'])].p0 if anchor else spans[-1-int(p['end_enabled'])].p1)
    return free-fixed


def endpoint_fit(kind,p,anchor,delta):
    """Solve in the captured local frame, including any fixed-side fillet."""
    v=size_vector(kind,p,anchor)
    target=v+delta
    if target.length<.0001 or v.length<1.e-7:
        return p,0.
    def proportional():
        return recipes.scale_length_parameters(kind,p,target.length/v.length)
    two_axes=(kind in CYMA|{'SCOTIA_PROFILE','CHAMFER_PROFILE'} or
              kind in ROUND-{'TORUS_PROFILE'} and p['arc_construction_mode']=='FULLNESS'
              and p['shape_mode']=='ELLIPSE')
    if two_axes:
        dx,dy=delta*(-1 if anchor else 1)
        w=p['width']+(-dx if kind=='SCOTIA_PROFILE' else dx)
        height=p['height']+dy
        # Crossing either axis must not flatten a lobe into a straight line.
        if min(w,height)<.0001 or (kind in CYMA and min(w,height)<.015*max(w,height)):
            q=proportional()
        else:
            q=reshape(kind,p,'Size',delta,anchor)
    elif kind in {NOSE,STEP,BEAD}:
        q=proportional()
    else:
        axis=V((1,1 if kind in {'OVOLO_PROFILE','CAVETTO_PROFILE'} and
                         p['arc_construction_mode']=='FULLNESS' else 0))
        if anchor:
            axis.negate()
        offset=v-axis*p['width']
        b=axis.dot(offset)
        disc=b*b+axis.length_squared*(target.length_squared-offset.length_squared)
        width=(math.copysign(math.sqrt(max(0.,disc)),axis.dot(v))-b)/axis.length_squared
        if width<.0001 or disc<0:
            q=proportional()
        else:
            q=recipes.normalize_parameters(kind,dict(p,width=width))
    result=size_vector(kind,q,anchor)
    if abs(result.length-target.length)>1.e-6:
        q=proportional()
        result=size_vector(kind,q,anchor)
    return q,math.atan2(result.cross(target),result.dot(target))


def rotation_value(obj,op):
    return op._rotation_offset if op else obj.cpc_part_rotation


def rotate_to(obj,op,anchor,angle):
    """Use CPC's junction-aware rotation on placed parts and pivot previews directly."""
    if not op:
        obj.cpc_part_rotation=angle
        return
    pivot=library.object_endpoint_world(obj,anchor)
    delta=angle-op._rotation_offset
    obj.matrix_world=(Matrix.Translation(pivot) @ Matrix.Rotation(delta,4,'Z')
                      @ Matrix.Translation(-pivot) @ obj.matrix_world)
    op._rotation_offset=angle


def transform_amount(c,key,pixels,e):
    if key=='Rotate':
        angle=math.radians(pixels*.5)
        if e.ctrl:
            step=math.radians(c.scene.cpc_settings.rotation_snap_degrees)*(.1 if e.shift else 1)
            angle=round(angle/step)*step
        return angle
    factor=2**max(-9.,min(9.,pixels/150.))
    if e.ctrl:
        step=.01 if e.shift else .1
        factor=max(step,round(factor/step)*step)
    return factor


def markers(kind, p, anchor):
    """Return local controls with the snapped end of the component pinned."""
    spans = semantic_paths.generate(kind,p).segments
    core = spans[int(p['start_enabled']):len(spans)-int(p['end_enabled'])]
    a,b = V(core[0].p0), V(core[-1].p1)
    result = {'Size': a if anchor else b}
    if p['start_enabled']:
        result['Start fillet'] = V(spans[0].p0)
    if p['end_enabled']:
        result['End fillet'] = V(spans[-1].p1)
    if kind==GROOVE:
        result['Groove depth']=V(core[0].p1)
    if kind==BEAD:
        start=p['quirk_start_width'] if p['quirk_mode'] in {'START','BOTH'} else 0.
        result['Bead depth']=a+V((p['arc_depth'],start+p['width']/2))
    if kind==STEP:
        i=p['step_index']
        foot=a.copy()
        for j in range(1,i):
            foot+=V(semantic_paths.step_size(p,j))
        tread,rise=semantic_paths.step_size(p)
        result['Tread']=foot+V((tread*.5,rise))
        result['Rise']=foot+V((0,rise*.5))
    if kind==REBATE:
        result['Rebate depth']=V(core[0].p1).lerp(V(core[1].p1),.5)
    if kind==NOSE:
        join=a+V((p['width'],0))
        result['Nose width']=join
        if p['arc_construction_mode']=='ARC_DEPTH':
            result['Nose depth']=a+V((p['width']/2,p['arc_depth']))
            chord=(b-join).normalized()
            result['Cove depth']=join.lerp(b,.5)+V((chord.y,-chord.x))*p['secondary_arc_depth']

    if kind in CYMA:
        if p['arc_construction_mode']=='ARC_DEPTH':
            solver = compound.solve_cyma_recta if kind=='CYMA_RECTA_PROFILE' else compound.solve_cyma_reversa
            result['Bias'] = a+V(solver(p['width'],p['height'],p['bias']).join)
        else:
            result['Bias'] = a.lerp(b,p['bias'])
    if kind in ROUND:
        if p['arc_construction_mode']=='ARC_DEPTH':
            sign = -1 if kind=='CAVETTO_PROFILE' else 1
            result['Depth'] = a+V((p['width']/2,sign*p['arc_depth']))
        elif kind=='TORUS_PROFILE':
            result['Height'] = V(core[len(core)//2-1].p1)
        else:
            s=core[0]
            result['Fullness'] = V(s.p1) if len(core)>1 else (V(s.p0)+3*V(s.h0)+3*V(s.h1)+V(s.p1))/8
    if kind=='SCOTIA_PROFILE' and p['scotia_mode']!='OPTICAL':
        result['Transition'] = a+V(((p['height']-p['width'])/2,)*2)
    elif kind=='SCOTIA_PROFILE':
        for key in ('p1','p2'):
            result[key.upper()]=a+V((p['scotia_'+key+'_x'],p['scotia_'+key+'_y']))
    return result


def reshape(kind, source, control, delta, anchor):
    p = dict(source)
    dx,dy = delta
    if control=='Size':
        if anchor:
            dx,dy = -dx,-dy
        p['width'] = max(.0001,p['width']+(-dx if kind=='SCOTIA_PROFILE' else dx))
        if kind in CYMA or kind in {'SCOTIA_PROFILE','CHAMFER_PROFILE'} or (
                kind in ROUND and kind!='TORUS_PROFILE' and p['arc_construction_mode']=='FULLNESS'
                and p['shape_mode']=='ELLIPSE'):
            p['height'] = max(.0001,p['height']+dy)
    elif control.endswith('fillet'):
        start = control=='Start fillet'
        side = 'start' if start else 'end'
        key = 'fillet_a' if start else 'fillet_b'
        angle = recipes.extension_angle(kind,p,side)
        vec = V((math.cos(angle),math.sin(angle)))*p[key]+delta
        if vec.length < .0001:
            return source
        p.update(equal_fillets=False)
        p[key] = vec.length
        p = recipes.edit_extension_angle(kind,p,side,math.atan2(vec.y,vec.x))
    elif control=='Bias':
        chord = V((p['width'],p['height']))
        p['bias'] = min(1.,max(0.,p['bias']+delta.dot(chord)/chord.length_squared))
        p.pop('arc_depth',None)
    elif control in {'Tread','Rise'}:
        j=int(control=='Rise')
        # Midpoints travel half of their own change, plus preceding
        # equal steps (following steps when the far end is anchored).
        travel=.5
        if p['equal_steps']:
            travel+=p['step_count']-p['step_index'] if anchor else p['step_index']-1
        value=semantic_paths.step_size(p)[j]+delta[j]/(-travel if anchor else travel)
        p=semantic_paths.edit(p,('step_tread','step_rise')[j],max(.0001,value))
    elif control=='Bead depth':
        p['arc_depth']=max(.0001,p['arc_depth']+dx)
    elif control in {'Rebate depth','Groove depth'}:
        p['height']=max(.0001,p['height']-dy)
    elif control=='Nose width':
        p['width']=max(.0001,p['width']+dx)
    elif control=='Nose depth':
        p['arc_depth']=max(.0001,p['arc_depth']+dy)
    elif control=='Cove depth':
        pts=markers(kind,p,anchor)
        end=V(semantic_paths.generate(kind,p).segments[-1-int(p['end_enabled'])].p1)
        chord=(end-pts['Nose width']).normalized()
        p['secondary_arc_depth']=max(.0001,p['secondary_arc_depth']+delta.dot(V((chord.y,-chord.x))))
    elif control=='Depth':
        p['arc_depth'] = max(.0001,p['arc_depth']+(-dy if kind=='CAVETTO_PROFILE' else dy))
    elif control=='Height':
        p['height'] = max(.0001,(p['width']/2 if p['shape_mode']=='CIRCLE' else p['height'])+dy)
        p['shape_mode']='ELLIPSE'
    elif control in {'P1','P2'}:
        key='scotia_'+control.lower()
        p[key+'_x']+=dx
        p[key+'_y']+=dy
    elif control=='Transition':
        p['width'] = max(.0001,p['width']-dx-dy)
    elif control=='Fullness':
        # Invert the rational midpoint's displacement toward the corner.
        height=p['width'] if p['shape_mode']=='CIRCLE' else p['height']
        direction=V((p['width'],-height))*(1 if kind=='OVOLO_PROFILE' else -1)
        f=p['fullness']
        fraction=f/(math.sqrt(2)+f)+2*delta.dot(direction)/direction.length_squared
        p['fullness']=math.sqrt(2)*fraction/max(1.e-6,1.-fraction)
    return recipes.normalize_parameters(kind,p)


def option_rows(kind,p,expanded):
    rows=[('Start fillet  '+('On' if p['start_enabled'] else 'Off'),'start_enabled'),
          ('End fillet  '+('On' if p['end_enabled'] else 'Off'),'end_enabled')]
    if kind==STEP:
        rows.append(('Equal steps   '+('On' if p['equal_steps'] else 'Off'),'equal_steps'))
        if not p['equal_steps']:
            rows.append((f"Step   {p['step_index']} / {p['step_count']}   ›",'step_index'))
    if kind not in ROUND|CYMA|{'SCOTIA_PROFILE',NOSE}:
        return rows
    rows.append((('−' if expanded else '+')+'  Curve Options','options'))
    if not expanded:
        return rows
    if kind=='SCOTIA_PROFILE':
        rows.append(('Scotia   '+p['scotia_mode'].title(),'scotia_mode'))
        if p['scotia_mode']=='OPTICAL':
            return rows
    depth=p['arc_construction_mode']=='ARC_DEPTH'
    rows.append(('Mode   '+('Circular' if depth and kind=='SCOTIA_PROFILE' else
                            'Arc Depth' if depth else 'Fullness'),'arc_construction_mode'))
    if not depth:
        if kind in ROUND:
            rows.append(('Shape   '+('Circle' if p['shape_mode']=='CIRCLE' else 'Ellipse'),'shape_mode'))
            keys=['fullness']
        elif kind in {'SCOTIA_PROFILE',NOSE}:
            keys=['fullness','secondary_fullness']
        else:
            keys=['concave_fullness','convex_fullness']
        rows.extend((key.replace('_',' ').title()+f"   {p[key]:.3f}   ↔",key) for key in keys)
    if kind in CYMA:
        rows.append((f"Bias   {p['bias']:.3f}   ↔",'bias'))
    return rows


def toggle(p,key):
    q=dict(p)
    if key=='arc_construction_mode':
        q[key]='FULLNESS' if p[key]=='ARC_DEPTH' else 'ARC_DEPTH'
        if q[key]=='ARC_DEPTH' and p.get('path_kind') in CYMA:
            q.pop('arc_depth',None)
    elif key=='step_index':
        q[key]=p[key]%p['step_count']+1
    elif key=='scotia_mode':
        q[key]='OPTICAL' if p[key]=='CLASSICAL' else 'CLASSICAL'
    elif key=='shape_mode':
        q[key]='ELLIPSE' if p[key]=='CIRCLE' else 'CIRCLE'
    else:
        q[key]=not p[key]
    return q


class Session:
    def __init__(self,c,obj,op=None):
        from .operators import _active_builder_parts, _placement_window_region
        self.op,self.obj=op,obj
        self.region=_placement_window_region(c)
        self.rv=c.space_data.region_3d
        self.area=c.area
        self.view_key=(c.area.as_pointer(),self.region.as_pointer())
        self.kind=op._component_id if op else obj['cpc_arch_component_id']
        self.anchor=op.anchor_index if op else int(obj.get('cpc_anchor_index',0))
        self.original=dict(op._arch_params if op else arch.controller_parameters(obj))
        self.p=recipes.normalize_parameters(self.kind,self.original)
        self.rotation_start=rotation_value(obj,op)
        self.expanded=not op and self.kind in ROUND|CYMA|{NOSE,'SCOTIA_PROFILE'}
        self.drag=None
        self.refs=[]
        self.label=''
        self.snapshot=[(o,o.matrix_world.copy()) for o in _active_builder_parts(c.scene,c.scene.cpc_settings)]
        self.rebuild()
        global active
        active=self

    def rebuild(self):
        self.points=markers(self.kind,self.p,self.anchor)
        self.pinned=None
        if self.op and self.op._snap_hit is not None:
            self.pinned='End fillet' if self.anchor else 'Start fillet'
            if self.pinned in self.points:
                spans=semantic_paths.generate(self.kind,self.p).segments
                self.points[self.pinned]=V(spans[-1].p0 if self.anchor else spans[0].p1)
                if (self.points[self.pinned]-self.points['Size']).length<1e-7:
                    self.points.pop(self.pinned)

    def world(self,key):
        return self.obj.matrix_world @ self.points[key].to_3d()

    def apply(self,c,params,anchor=None):
        anchor=self.anchor if anchor is None else anchor
        p=recipes.normalize_parameters(self.kind,params)
        if self.op:
            # Keep the temporary curve datablock. Only a change in the span
            # count needs a replacement spline. Publish metadata at confirmation.
            specs=primitives._spec_points(semantic_paths.generate(self.kind,p))
            curve=self.obj.data
            fixed=library.object_endpoint_world(self.obj,anchor).copy()
            spline=curve.splines[0]
            if len(spline.bezier_points)!=len(specs):
                curve.splines.clear()
                spline=curve.splines.new('BEZIER')
                spline.bezier_points.add(len(specs)-1)
            for point,spec in zip(spline.bezier_points,specs):
                point.handle_left_type=point.handle_right_type='FREE'
                point.co=spec['co']
                point.handle_left=spec['left']
                point.handle_right=spec['right']
            for point,spec in zip(spline.bezier_points,specs):
                point.handle_left_type=spec['left_type']
                point.handle_right_type=spec['right_type']
            frame=self.obj.matrix_world.copy()
            frame.translation+=fixed-library.object_endpoint_world(self.obj,anchor)
            self.obj.matrix_world=frame
            curve.update_tag()
            self.op._arch_params=p
        else:
            old=self.obj.get('cpc_anchor_index',0)
            try:
                self.obj['cpc_anchor_index']=anchor
                if not arch.apply_parameters(self.obj,p,c):
                    raise ValueError('Component is no longer editable')
            finally:
                self.obj['cpc_anchor_index']=old
        self.p=p
        self.rebuild()
        self.area.tag_redraw()

    def preview(self):
        # Keep an evaluated overlay in both construction modes, even when
        # Blender has only a low-resolution display spline for the preview.
        if hud._STATE.active:
            hud.update_modal(preview_chains=geometry.sample_curve_object_world(self.obj,32))

    def finish(self,c,cancel):
        global active
        active=None
        if self.op and not cancel:
            frame=self.obj.matrix_world.copy()
            self.op._local_matrices=arch.refresh_preview(self.op._obj,self.op._parts,self.kind,self.p)
            self.obj.matrix_world=frame
        if not self.op and cancel:
            from . import connected_transforms
            rotate_to(self.obj,None,self.anchor,self.rotation_start)
            arch.apply_parameters(self.obj,self.original,c)
            for ob,mat in self.snapshot:
                ob.matrix_world=mat
                connected_transforms.sync_object(ob)
        hud._DIM_HIT_RECTS.pop(self.view_key,None)
        hud._HUD_RECTS.pop(self.view_key,None)
        self.area.tag_redraw()

    def draw(self,c):
        guides(c,self.refs,self.guide_point if self.refs else None)
        for key in self.points:
            if key=='Bias' and self.p['bias'] in (0.,1.):
                continue
            color=hud._COLOR_ACTIVE if self.drag==key else hud._COLOR_HOVER if key=='Size' else (1,.75,.28,1)
            if key=='Cove depth' and key!=self.drag:
                color=(.30,.96,.69,1.)
            if key=='Nose width':
                color=hud._COLOR_HOVER
            hud._marker(c,self.world(key),'BOX' if key.endswith('fillet') else 'GRID' if key=='Size' else 'ANCHOR',color,7)
        rows=[(recipes.display_name(self.kind)+'   •   Edit Handles',hud._COLOR_TEXT,'','')]
        summary='W '+hud.format_length(c,self.p['width'])
        if self.kind==STEP:
            tread,rise=semantic_paths.step_size(self.p)
            summary='Tread '+hud.format_length(c,tread)+'    Rise '+hud.format_length(c,rise)
        elif self.kind==BEAD:
            summary+='    Depth '+hud.format_length(c,self.p['arc_depth'])
        elif self.kind in {REBATE,GROOVE}:
            summary+='    Depth '+hud.format_length(c,self.p['height'])
        elif self.kind==NOSE:
            summary='Drag each dimension to adjust'
        elif 'Depth' in self.points:
            summary+='    Depth '+hud.format_length(c,self.p['arc_depth'])
        elif self.kind in CYMA|{'CHAMFER_PROFILE','SCOTIA_PROFILE'} or self.p['shape_mode']=='ELLIPSE' and self.kind in ROUND:
            summary+='    H '+hud.format_length(c,self.p['height'])
        rows.append((summary,hud._COLOR_TEXT,'',''))
        if self.kind==NOSE:
            controls=[('Nose width','width'),('Cove width','secondary_width')]
            if self.p['arc_construction_mode']=='ARC_DEPTH':
                controls.extend([('Nose depth','arc_depth'),('Cove depth','secondary_arc_depth')])
            else:
                controls.append(('Cove height','secondary_height'))
            for title,field in controls:
                rows.append((title+'   '+hud.format_length(c,self.p[field])+'   ↔',hud._COLOR_TEXT,field,''))
        for label,key in option_rows(self.kind,self.p,self.expanded):
            rows.append((label,hud._COLOR_ACTIVE if key==self.drag else hud._COLOR_TEXT,key,''))
        rows.append(('R  Rotate   ↔',hud._COLOR_HOVER,'Rotate',''))
        rows.append(('S  Scale   ↔',hud._COLOR_HOVER,'Scale',''))
        hint='Diamond  Size    Square  Fillet'
        if self.kind==NOSE and 'Cove depth' in self.points:
            hint='Gold  Nose depth    Mint  Cove depth'
        rows.append((self.label or hint,hud._COLOR_ACTIVE if self.label else hud._COLOR_MUTED,'',''))
        rows += [('Shift Fine   Ctrl Grid   Alt Free',hud._COLOR_MUTED,'',''),
                 ('Enter Confirm   Esc Cancel',hud._COLOR_MUTED,'','')]
        hud._draw_hud_rows(c,rows)

    def press(self,c,xy):
        field=hud.hit_test_dimension(c,*xy,area_ptr=self.area.as_pointer(),region_ptr=self.region.as_pointer())
        if field=='options':
            self.expanded=not self.expanded
            return
        if field in {'equal_steps','step_index','arc_construction_mode','shape_mode','scotia_mode','start_enabled','end_enabled'}:
            self.apply(c,toggle(self.p,field))
            return
        self.base=dict(self.p)
        self.delta=V((0,0))
        self.last=xy
        if field in {'Rotate','Scale'}:
            self.drag=field
            self.angle=rotation_value(self.obj,self.op)
            return
        if field in {'width','secondary_width','secondary_height','arc_depth','secondary_arc_depth'}:
            self.drag=field
            return
        if field in {'bias','fullness','secondary_fullness','concave_fullness','convex_fullness'}:
            self.drag=field
            return
        if hud.hit_test_hud(*xy,area_ptr=self.view_key[0],region_ptr=self.view_key[1]):
            return
        hits=[]
        for key in self.points:
            if key=='Bias' and self.p['bias'] in (0.,1.):
                continue
            pos=project(self.region,self.rv,self.world(key))
            if pos is not None:
                hits.append(((pos-xy).length,key))
        if not hits or min(hits)[0]>13*hud._ui_scale(c):
            return
        self.frame=self.obj.matrix_world.copy()
        self.angle=rotation_value(self.obj,self.op)
        self.last=local_mouse(self.region,self.rv,self.frame,xy)
        if self.last is None:
            return
        self.drag=min(hits)[1]
        self.origin=self.points[self.drag].copy()
        self.targets=[c.scene.cursor.location.copy()]
        for o,_ in self.snapshot:
            if o!=self.obj:
                self.targets.extend(library.object_endpoint_world(o,i).copy() for i in (0,1))
        fixed=self.frame @ self.obj.data.splines[0].bezier_points[-1 if self.anchor else 0].co
        if (fixed-self.world(self.drag)).length>1e-7:
            self.targets.append(fixed)

    def move(self,c,e,xy):
        fine=.1 if e.shift else 1.
        if self.drag in {'Rotate','Scale','width','secondary_width','secondary_height','arc_depth','secondary_arc_depth'}:
            self.delta+=(xy-self.last)*fine
            self.last=xy
            dx=self.delta.x/hud._ui_scale(c)
            if self.drag in {'Rotate','Scale'}:
                amount=transform_amount(c,self.drag,dx,e)
                if self.drag=='Rotate':
                    rotate_to(self.obj,self.op,self.anchor,self.angle+amount)
                    self.label=f'Rotate   {math.degrees(amount):.1f}°'
                else:
                    self.apply(c,recipes.scale_length_parameters(self.kind,self.base,amount))
                    self.label=f'Scale   {amount:.3f}×'
            else:
                self.apply(c,dict(self.base,**{self.drag:self.base[self.drag]*transform_amount(c,'Scale',dx,e)}))
            return
        if self.drag in {'bias','fullness','secondary_fullness','concave_fullness','convex_fullness'}:
            self.delta+=(xy-self.last)*fine
            self.last=xy
            p=dict(self.base)
            amount=self.delta.x/hud._ui_scale(c)
            if self.drag=='bias':
                p[self.drag]+=amount*.005
            else:
                p[self.drag]*=2**max(-12.,min(12.,amount/110.))
            if self.drag=='bias':
                p.pop('arc_depth',None)
            self.apply(c,p)
            self.label=self.drag.replace('_',' ').title()
            return
        mouse=local_mouse(self.region,self.rv,self.frame,xy)
        if mouse is None:
            return
        self.delta+=(mouse-self.last)*fine
        self.last=mouse
        d=self.delta.copy()
        self.refs=[]
        self.label=self.drag
        settings=c.scene.cpc_settings
        if not e.alt:
            world=self.frame @ (self.origin+d).to_3d()
            grid=(c.scene.cursor.location,snap.grid_step(settings,e)) if settings.snap_grid or e.ctrl else None
            pt,refs,label=snap.aligned_target(world,self.targets,lambda v:project(self.region,self.rv,v),
                settings.snap_pixels,axes=settings.snap_axes and not e.ctrl,endpoints=settings.snap_endpoints and not e.ctrl,grid=grid)
            if label:
                d=(self.frame.inverted_safe()@pt).to_2d()-self.origin
                self.label+='   '+label
                self.refs,self.guide_point=refs,pt
        anchor=self.anchor
        if self.drag.endswith('fillet'):
            anchor=int(self.drag=='Start fillet')
            if self.op and self.op._snap_hit is not None and anchor!=self.anchor:
                anchor=self.anchor
                d=-d
        if self.drag=='Size':
            new,turn=endpoint_fit(self.kind,self.base,self.anchor,d)
            if self.frame[0][0]*self.frame[1][1]-self.frame[0][1]*self.frame[1][0]<0:
                turn=-turn
            rotate_to(self.obj,self.op,self.anchor,self.angle+turn)
        else:
            new=reshape(self.kind,self.base,self.drag,d,self.anchor)
        if new!=self.p:
            self.apply(c,new,anchor)
        if self.refs:
            actual=self.world(self.drag)
            self.refs=[ref for ref in self.refs if min(abs(ref[i]-actual[i]) for i in (0,1))<1e-6]
            self.guide_point=actual

    def event(self,c,e):
        xy=V((e.mouse_x-self.region.x,e.mouse_y-self.region.y))
        if e.value=='PRESS' and e.type in {'R','S'} and not self.drag:
            self.base=dict(self.p)
            self.drag='Rotate' if e.type=='R' else 'Scale'
            self.label=self.drag+'   Move horizontally • Click to set'
            self.last=xy
            self.delta=V((0,0))
            self.angle=rotation_value(self.obj,self.op)
        elif e.type=='LEFTMOUSE' and e.value=='PRESS':
            if self.drag in {'Rotate','Scale'}:
                self.drag=None
                self.label=''
            else:
                self.press(c,xy)
        elif e.type=='LEFTMOUSE' and e.value=='RELEASE':
            self.drag=None
            self.refs=[]
            self.label=''
        elif e.type=='MOUSEMOVE' and self.drag:
            self.move(c,e,xy)
        elif e.value=='PRESS' and e.type in {'U','I'} and not self.drag:
            self.apply(c,toggle(self.p,'start_enabled' if e.type=='U' else 'end_enabled'))
        elif e.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','TRACKPADPAN','TRACKPADZOOM','NDOF_MOTION'} and not self.drag:
            return {'PASS_THROUGH'}
        else:
            return {'RUNNING_MODAL'}
        self.preview()
        self.area.tag_redraw()
        return {'RUNNING_MODAL'}


def near_curve(c,obj,event):
    """Leave unrelated viewport double-clicks alone."""
    mouse=V((event.mouse_region_x,event.mouse_region_y))
    for chain in geometry.sample_curve_object_world(obj, resolution=20):
        prev=None
        for world in chain:
            pos=project(c.region,c.space_data.region_3d,V(world))
            if prev is not None and pos is not None:
                v=pos-prev
                u=min(1,max(0,(mouse-prev).dot(v)/max(v.length_squared,1e-10)))
                if (prev+u*v-mouse).length<12*hud._ui_scale(c):
                    return True
            prev=pos
    return False


class CPC_OT_ComponentHandles(bpy.types.Operator):
    bl_idname='cpc.component_handles'
    bl_label='Edit Component Handles'
    bl_options={'UNDO','BLOCKING'}

    @classmethod
    def poll(cls,c):
        from .operators import _active_builder_parts
        obj=c.active_object
        return bool(c.area and c.area.type=='VIEW_3D' and c.mode=='OBJECT' and obj and obj.type=='CURVE' and obj.select_get()
                    and obj.get('cpc_arch_controller') and obj.get('cpc_arch_component_id') in KINDS|{'BEZIER_PROFILE'}
                    and not hud.interaction_active() and obj in _active_builder_parts(c.scene,c.scene.cpc_settings))

    def invoke(self,c,event):
        if not c.area or c.area.type!='VIEW_3D':
            return {'CANCELLED'}
        if event.value=='DOUBLE_CLICK' and (c.region.type!='WINDOW' or not near_curve(c,c.active_object,event)):
            return {'PASS_THROUGH'}
        if c.active_object.get('cpc_arch_component_id')=='BEZIER_PROFILE':
            bpy.ops.cpc.edit_bezier_handles('INVOKE_DEFAULT')
            return {'FINISHED'}
        self.session=Session(c,c.active_object)
        hud.begin_modal(OWNER,mode='COMPONENT_EDIT',area_ptr=c.area.as_pointer(),
                        region_ptr=self.session.region.as_pointer())
        self.session.preview()
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def close(self,c,cancel):
        try:
            self.session.finish(c,cancel)
        finally:
            hud.clear_modal(OWNER)
        return {'CANCELLED'} if cancel else {'FINISHED'}

    def cancel(self,c):
        self.close(c,True)

    def modal(self,c,e):
        try:
            if e.value=='PRESS' and e.type in {'RET','NUMPAD_ENTER','ESC','RIGHTMOUSE'}:
                return self.close(c,e.type in {'ESC','RIGHTMOUSE'})
            return self.session.event(c,e)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return self.close(c,True)
