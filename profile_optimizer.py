"""G6: opt-in, non-destructive production profiles; no recipe schema changes."""
import json
import uuid
import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Operator, PropertyGroup
from mathutils import Vector

from . import geometry, library, primitive_geometry, profile_presets, profile_transforms, properties, user_profiles, profile_sampling


def _spans(spline):
    pts = spline.bezier_points
    count = len(pts)
    return [(a.co.copy(), a.handle_right.copy(), b.handle_left.copy(), b.co.copy())
            for i in range(count if spline.use_cyclic_u else max(0, count - 1))
            for a, b in [(pts[i], pts[(i+1) % count])]]


def _line(c):
    return profile_sampling.is_straight(c)


def _distance_segment(p,a,b):
    return profile_sampling._distance_segment(p,a,b)


def sample_span(c,quality,override=0):
    return [Vector(p) for p in profile_sampling.sample_span(c,quality,override)]


def _record_spans(record):
    """Regenerate component endpoint signatures in neutral profile coordinates."""
    matrix=profile_transforms.matrix_from_data(record["matrix_profile"])
    if record.get("component_type")=="CUSTOM_BEZIER":
        pts=record["custom_bezier"]["points"]
        return [tuple(matrix @ Vector(p) for p in
                      (a["co"],a["handle_right"],b["handle_left"],b["co"]))
                for a,b in zip(pts,pts[1:])]
    p=record.get("parameters") or {}
    typ=record["primitive_id"]
    width=float(p.get("width",.05))
    g=primitive_geometry.generate(
        typ, width=width,height=float(p.get("height",.025)),
        shape_mode=str(p.get("shape_mode","CIRCLE")),bias=float(p.get("bias",.5)),
        fullness=float(p.get("fullness",1.)),
        concave_fullness=float(p.get("concave_fullness",1.)),
        convex_fullness=float(p.get("convex_fullness",1.)),
        arc_construction_mode=str(p.get("arc_construction_mode","ARC_DEPTH")),
        arc_depth=float(p.get("arc_depth",primitive_geometry.default_arc_depth_for_primitive(typ,width))),
        scotia_options=p)
    return [tuple(matrix @ Vector((v[0],v[1],0.)) for v in
                  (s.p0,s.h0,s.h1,s.p1)) for s in g.segments]


def _match_components(source, chains, tolerance):
    """Map actual fused spans to recipe records; fail closed on ambiguous mappings."""
    raw=source.get("cpc_recipe_json")
    if not raw:
        return [[f"spline-{i+1}-span-{j+1}" for j in range(len(chain))]
                for i,chain in enumerate(chains)], [
                    (f"spline-{i+1}-span-{j+1}",f"Spline {i+1} / span {j+1}")
                    for i,chain in enumerate(chains) for j in range(len(chain))]
    if not properties._profile_recipe_was_authoritative(source):
        raise ValueError("Source recipe is not authoritative; recommit it before optimizing")
    records=profile_presets.migrate_recipe_records(json.loads(raw),int(source.get("cpc_recipe_version",0)))
    records=sorted(records,key=lambda r:int(r.get("sequence",0)))
    expected=[(r["id"],c) for r in records for c in _record_spans(r)]
    if len(expected)!=sum(map(len,chains)):
        raise ValueError("Source spans do not match the recipe; recommit before optimizing")
    ids=[]
    for chain in chains:
        owners=[]
        for c in chain:
            candidates=[]
            for i,(ident,d) in enumerate(expected):
                for match in (d,tuple(reversed(d))):
                    error=max((c[0]-match[0]).length,(c[3]-match[3]).length)
                    if error<=tolerance:
                        shape=sum((a-b).length for a,b in zip(c,match))
                        candidates.append((error+shape*.1,i,ident))
            if not candidates:
                raise ValueError("Cannot match a fused span to its source component")
            candidates.sort()
            best=candidates[0]
            if any(abs(v[0]-best[0])<=1e-9 and v[2]!=best[2] for v in candidates[1:]):
                raise ValueError("Ambiguous component mapping; no optimized copy was changed")
            owners.append(best[2]); expected.pop(best[1])
        ids.append(owners)
    return ids,[(r["id"],str(r.get("name") or r.get("primitive_id") or "Component")) for r in records]


def source_geometry(source,tolerance):
    if not source or source.type!='CURVE' or not source.get("cpc_profile") or source.get("cpc_optimized"):
        raise ValueError("Select an original CPC profile")
    if source.get("cpc_assembly_json"):
        raise ValueError("Optimize individual profiles before assembly")
    if not source.data.splines or any(s.type!='BEZIER' for s in source.data.splines):
        raise ValueError("G6 requires a committed Bézier source (Preserve Bézier)")
    inverse=profile_transforms.build_profile_placement_matrix(
        profile_transforms.profile_placement_state(source)).inverted()
    chains=[[tuple(inverse @ v for v in c) for c in _spans(s)] for s in source.data.splines]
    if any(not chain for chain in chains):
        raise ValueError("Source has an empty spline")
    owners,labels=_match_components(source,chains,max(1e-7,float(tolerance)))
    return chains,owners,labels


def _sample_chain(chain,owners,quality,overrides):
    result=[]
    i=0
    while i<len(chain):
        j=i+1
        while j<len(chain) and owners[j]==owners[i]:
            j+=1
        group=chain[i:j]
        n=overrides.get(owners[i],0)
        # A whole monotone straight component can use exactly two endpoints;
        # explicit extra segments are distributed along its full length.
        a,b=group[0][0],group[-1][3]
        d=b-a
        monotone=False
        if d.length>1e-10 and all(_line(c) for c in group):
            axis=d.normalized()
            samples=[a]+[c[3] for c in group]
            projection=[(p-a).dot(axis) for p in samples]
            eps=max(1e-10,d.length*1e-7)
            monotone=(all(_distance_segment(p,a,b)<=eps for p in samples)
                      and all(x<=y+eps for x,y in zip(projection,projection[1:])))
        if monotone:
            count=max(1,int(n))
            samples=[a.lerp(b,k/count) for k in range(count+1)]
        else:
            samples=[]
            for c in group:
                pts=sample_span(c,quality,n)
                samples.extend(pts if not samples else pts[1:])
        result.extend(samples if not result else samples[1:])
        i=j
    return result


def build_copy(context,source,quality,overrides,target=None):
    """Stage new data before swapping only a derived copy; source never mutates."""
    settings=context.scene.cpc_settings
    chains,owners,labels=source_geometry(source,settings.merge_tolerance)
    allowed={i for i,_ in labels}
    overrides={i:max(1,min(256,int(n))) for i,n in overrides.items() if i in allowed and int(n)>0}
    quality=max(1,min(24,int(quality)))
    if target is not None and (not target.get("cpc_optimized") or target.cpc_optimize_source!=source or target==source):
        raise ValueError("Rebuild requires an optimized copy of this source")
    state=profile_transforms.profile_placement_state(target if target is not None else source)
    matrix=profile_transforms.build_profile_placement_matrix(state)
    sampled=[_sample_chain(c,o,quality,overrides) for c,o in zip(chains,owners)]
    if sum(map(len,sampled))>250000:
        raise ValueError("Optimized profile exceeds the 250,000 point safety limit")
    data=(target.data if target is not None else source.data).copy()
    created=None
    old_data=None
    old_meta=None
    swapped=False
    try:
        data.splines.clear()
        for old,pts in zip(source.data.splines,sampled):
            if old.use_cyclic_u and (pts[-1]-pts[0]).length<=1e-9:
                pts=pts[:-1]
            if len(pts)<(3 if old.use_cyclic_u else 2):
                raise ValueError("Sampling would collapse a spline")
            spline=data.splines.new('POLY')
            spline.points.add(len(pts)-1)
            for point,co in zip(spline.points,pts):
                v=matrix @ co
                point.co=(*v,1.)
            spline.use_cyclic_u=old.use_cyclic_u
            spline.material_index=old.material_index
        meta=json.dumps({"version":1,"quality":quality,"overrides":overrides,
                         "source_hash":user_profiles.curve_authority_hash(source)},sort_keys=True)
        if target is None:
            created=bpy.data.objects.new(source.name+"_Optimized",data)
            library.ensure_profile_collection(context.scene).objects.link(created)
            created.matrix_world=source.matrix_world.copy()
            created["cpc_profile"]=True
            created["cpc_profile_id"]="profile-"+str(uuid.uuid4())
            created["cpc_commit_geometry"]="SAMPLED"
            created["cpc_optimized"]=True
            created["cpc_anchor_world"]=tuple(source.get("cpc_anchor_world",(0.,0.,0.)))
            created.cpc_optimize_source=source
            profile_transforms.set_profile_placement_state(created,state)
            created["cpc_optimization_json"]=meta
            target=created
        else:
            old_data=target.data
            old_meta=target.get("cpc_optimization_json")
            target.data=data
            swapped=True
            target["cpc_optimization_json"]=meta
        properties.capture_profile_adjust_baseline(target)
        properties._refresh_profile_dependents(context,target)
        if old_data is not None and old_data.users==0:
            bpy.data.curves.remove(old_data)
        return target
    except Exception:
        if swapped:
            target.data=old_data
            if old_meta is not None:
                target["cpc_optimization_json"]=old_meta
            else:
                target.pop("cpc_optimization_json",None)
            properties.capture_profile_adjust_baseline(target)
            properties._refresh_profile_dependents(context,target)
        if created is not None:
            bpy.data.objects.remove(created,do_unlink=True)
        if data.users==0:
            bpy.data.curves.remove(data)
        raise


def selected_profile(context):
    obj=context.object
    if obj and obj.type=='CURVE' and obj.get("cpc_profile"):
        return obj
    return geometry.sweep_profile(obj) or context.scene.cpc_settings.active_profile


def _get_resolution(render=False):
    def get(obj):
        return int(obj.data.render_resolution_u if render else obj.data.resolution_u) if obj.type=='CURVE' else 0
    return get


def _set_resolution(render=False):
    def set_value(obj,value):
        if obj.type!='CURVE' or not obj.get("cpc_profile") or not any(s.type=='BEZIER' for s in obj.data.splines):
            return
        authoritative=properties._profile_recipe_was_authoritative(obj)
        if obj.data.users>1:
            obj.data=obj.data.copy()
        if render:
            obj.data.render_resolution_u=int(value)
        else:
            obj.data.resolution_u=int(value)
            for spline in obj.data.splines:
                if spline.type=='BEZIER':
                    spline.resolution_u=int(value)
        if authoritative:
            obj["cpc_recipe_geometry_hash"]=user_profiles.curve_authority_hash(obj)
        properties._refresh_profile_dependents(bpy.context,obj)
    return set_value


class CPC_PG_OptimizationOverride(PropertyGroup):
    component_id: StringProperty(options={'HIDDEN'})
    label: StringProperty()
    segments: IntProperty(name="Segments",description="0 inherits global; otherwise segments per Bézier span (per whole straight component)",min=0,max=256,default=0)


class CPC_OT_OptimizeProfile(Operator):
    bl_idname="cpc.optimize_profile"
    bl_label="Optimize Profile"
    bl_description="Create or rebuild a separate sampled production profile without editing its original"
    bl_options={'REGISTER','UNDO'}
    quality: IntProperty(name="Global Resolution",min=1,max=24,default=6)
    show_overrides: BoolProperty(name="Component Overrides",default=False,options={'SKIP_SAVE'})
    source_name: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    target_name: StringProperty(options={'HIDDEN','SKIP_SAVE'})
    overrides: CollectionProperty(type=CPC_PG_OptimizationOverride,options={'HIDDEN','SKIP_SAVE'})

    @classmethod
    def poll(cls,context):
        return bool(context.mode=='OBJECT' and selected_profile(context)
                    and not context.scene.cpc_settings.editing_profile_id)

    def invoke(self,context,event):
        target=selected_profile(context)
        rebuild=bool(target.get("cpc_optimized"))
        source=target.cpc_optimize_source if rebuild else target
        try:
            _,_,labels=source_geometry(source,context.scene.cpc_settings.merge_tolerance)
            meta=json.loads(target.get("cpc_optimization_json","{}")) if rebuild else {}
            self.source_name=source.name
            self.target_name=target.name if rebuild else ""
            self.quality=int(meta.get("quality",6))
            self.overrides.clear()
            for ident,label in labels:
                item=self.overrides.add()
                item.component_id=ident; item.label=label
                item.segments=int(meta.get("overrides",{}).get(ident,0))
        except Exception as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self,width=420)

    def draw(self,context):
        layout=self.layout
        layout.label(text="Source: "+self.source_name)
        layout.prop(self,"quality")
        layout.prop(self,"show_overrides",icon='TRIA_DOWN' if self.show_overrides else 'TRIA_RIGHT',emboss=False)
        if self.show_overrides:
            layout.label(text="0 = Global • curves: per span")
            for item in self.overrides:
                layout.prop(item,"segments",text=item.label)
        layout.label(text="Original and sweeps unchanged",icon='INFO')
        layout.label(text="Check generated UVs on copy",icon='ERROR')

    def execute(self,context):
        source=bpy.data.objects.get(self.source_name)
        target=bpy.data.objects.get(self.target_name) if self.target_name else None
        if self.target_name and target is None:
            self.report({'ERROR'},"Optimized copy no longer exists");return {'CANCELLED'}
        try:
            result=build_copy(context,source,self.quality,
                              {x.component_id:x.segments for x in self.overrides},target)
        except Exception as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}
        for obj in list(context.selected_objects):
            obj.select_set(False)
        result.hide_set(False)
        result.select_set(True)
        context.view_layer.objects.active=result
        context.scene.cpc_settings.active_profile=result
        self.report({'INFO'},f"{result.name}: {sum(len(s.points) for s in result.data.splines)} profile vertices")
        return {'FINISHED'}


_CLASSES=(CPC_PG_OptimizationOverride,CPC_OT_OptimizeProfile)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.cpc_optimize_source=PointerProperty(type=bpy.types.Object,name="Original CPC Profile")
    bpy.types.Object.cpc_cross_section_resolution=IntProperty(
        name="Profile Preview U",min=1,max=64,get=_get_resolution(),set=_set_resolution())
    bpy.types.Object.cpc_cross_section_render_resolution=IntProperty(
        name="Profile Render U",description="0 uses Preview U",min=0,max=64,
        get=_get_resolution(True),set=_set_resolution(True))


def unregister():
    for key in ("cpc_cross_section_render_resolution","cpc_cross_section_resolution","cpc_optimize_source"):
        if hasattr(bpy.types.Object,key):
            delattr(bpy.types.Object,key)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
