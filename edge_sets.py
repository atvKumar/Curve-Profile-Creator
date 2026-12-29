"""Named mesh edge snapshots for repeated CPC sweeps. No source mesh attributes."""
import json
import bmesh
import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, PointerProperty, StringProperty
from . import geometry, properties, library

class CPC_EdgeSet(bpy.types.PropertyGroup):
    included: BoolProperty(name="Include in batch",default=True)
    name: StringProperty(name="Edge set")
    profile: PointerProperty(type=bpy.types.Object, poll=properties._profile_poll,
        name="Assigned",description="Profile or assembly used on the next sweep of this set")
    pairs: StringProperty(options={'HIDDEN'})
    count: IntProperty()
    vertex_count: IntProperty()
    edge_count: IntProperty()

def snapshot(obj):
    bm=bmesh.from_edit_mesh(obj.data)
    bm.verts.index_update()
    pairs=[sorted(v.index for v in e.verts) for e in bm.edges if e.select and not e.hide]
    if not pairs:
        raise ValueError("Select visible edges on the active mesh")
    return dict(pairs=json.dumps(pairs,separators=(',',':')),count=len(pairs),
                vertex_count=len(bm.verts),edge_count=len(bm.edges))

def edge_index(obj):
    edit=obj.mode=='EDIT'
    if edit:
        bm=bmesh.from_edit_mesh(obj.data)
        bm.verts.index_update()
        bm.verts.ensure_lookup_table()
        verts,edges=bm.verts,bm.edges
    else:
        bm=None
        verts,edges=obj.data.vertices,obj.data.edges
    lookup={}
    for edge in edges:
        key=tuple(sorted(v.index for v in edge.verts)) if edit else tuple(sorted(edge.vertices))
        lookup[key]=edge
    return bm,verts,lookup


def resolve(obj,item,source=None):
    bm,verts,edges=source if source is not None else edge_index(obj)
    changed="Mesh topology changed. Select the edges again and replace this set."
    if len(verts)!=item.vertex_count or len(edges)!=item.edge_count:
        raise ValueError(changed)
    wanted={tuple(pair) for pair in json.loads(item.pairs)}
    found=[edges[key] for key in wanted if key in edges]
    if any(edge.hide for edge in found):
        raise ValueError("Unhide the saved edges before using this set")
    if not found or len(found)!=item.count:raise ValueError(changed)
    return bm,verts,found,wanted

def create(op,c,source,profile,paths,flags,label='',*,staged=False):
    from .operators import _finish_sweep_settings
    settings=c.scene.cpc_settings
    geometry.validate_bevel_profile(profile)
    geometry.sweep_paths.validate_paths(paths,flags,settings.sweep_path_mode)
    if not staged:
        properties.ensure_profile_placement_applied(settings,c,profile)
    path=geometry.create_sweep_path(
        name="CPC_Sweep_"+source.name+("_"+label if label else ""),
        world_paths=paths,profile_obj=profile,collection=library.ensure_sweep_collection(c.scene),
        resolution=settings.path_resolution,twist_mode=settings.twist_mode,
        fill_caps=settings.fill_caps,path_mode=settings.sweep_path_mode,cyclic_flags=flags)
    try:
        path.cpc_edge_source=source
        if label:path["cpc_edge_set_name"]=label
        _finish_sweep_settings(op,c,path,settings,refresh=not staged)
    except Exception:
        remove_path(path)
        raise
    return path

def path_data(obj,verts,pairs):
    paths=[];flags=[]
    for indices,closed in geometry.sweep_paths.edge_chains(pairs):
        paths.append([obj.matrix_world @ verts[i].co for i in indices])
        flags.append(closed)
    return paths,flags


def remove_path(path):
    curve=path.data
    bpy.data.objects.remove(path,do_unlink=True)
    if not curve.users:
        bpy.data.curves.remove(curve)


def batch(op,c,action):
    """Prepare every path before publishing any output or changing any assignment."""
    obj=c.object
    settings=c.scene.cpc_settings
    if action in {'ALL','NONE'}:
        for item in obj.cpc_edge_sets:
            item.included=action=='ALL'
        return
    items=[item for item in obj.cpc_edge_sets if item.included]
    if not items:
        raise ValueError("Check one or more saved edge sets")
    assign=action in {'ASSIGN','ASSIGN_SWEEP'}
    sweeping=action!='ASSIGN'
    section=settings.active_profile
    if assign and not section:
        raise ValueError("Choose a profile or assembly above Saved Edges")
    previous=[item.profile for item in items]
    plans=[]
    created=[]
    prepared=set()
    source=None
    changing=False
    try:
        for item in items:
            profile=section if assign else item.profile
            if not profile:
                raise ValueError("Assign a profile or assembly, or uncheck this set")
            geometry.validate_bevel_profile(profile)
            if not sweeping:
                continue
            if source is None:
                source=edge_index(obj)
            _,verts,_,pairs=resolve(obj,item,source)
            paths,flags=path_data(obj,verts,pairs)
            geometry.sweep_paths.validate_paths(paths,flags,settings.sweep_path_mode)
            plans.append((item,profile,paths,flags))
        for item,profile,paths,flags in plans:
            if profile not in prepared:
                properties.ensure_profile_placement_applied(settings,c,profile)
                prepared.add(profile)
            created.append(create(op,c,obj,profile,paths,flags,item.name,staged=True))
        if assign:
            changing=True
            for item in items:
                item.profile=section
        if created:
            c.view_layer.update()
            from . import viewport_overlay
            viewport_overlay.tag_redraw_all(c)
    except Exception as exc:
        if changing:
            for row,original in zip(items,previous):
                row.profile=original
        for path in reversed(created):
            remove_path(path)
        raise ValueError(f"{item.name}: {exc}") from exc
    if created:
        op.report({'INFO'},f"Created {len(created)} sweeps on {obj.name}")
    else:
        op.report({'INFO'},f"Assigned {section.name} to {len(items)} edge sets")


class CPC_UL_EdgeSets(bpy.types.UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index=0,flt_flag=0):
        row=layout.row(align=True)
        row.prop(item,"included",text="")
        split=row.split(factor=.45,align=True)
        split.prop(item,"name",text="",emboss=False)
        split.prop(item,"profile",text="")


def enter(c,obj):
    if obj is None or obj.type!='MESH' or obj.name not in c.view_layer.objects or not obj.visible_get() or obj.hide_select:
        raise ValueError("Make the source mesh visible and selectable first")
    for other in list(c.selected_objects):other.select_set(False)
    obj.select_set(True)
    c.view_layer.objects.active=obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')

class CPC_OT_EdgeSet(bpy.types.Operator):
    bl_idname="cpc.edge_set"
    bl_label="Sweep Edge Set"
    bl_options={'UNDO'}
    action: EnumProperty(items=[
        ('ALL','All','Include every edge set on this mesh'),
        ('NONE','None','Uncheck every edge set'),
        ('ASSIGN','Assign','Assign the active section to checked sets without creating geometry'),
        ('BATCH','Batch Sweep','Create one new sweep per checked set using its assigned section'),
        ('ASSIGN_SWEEP','Assign and Sweep','Replace checked assignments with the active section and create one sweep per set'),
        ('SAVE','Save','Remember selected edges and the current profile on this mesh object'),
        ('RECALL','Select','Select the saved edges and activate their assigned profile'),
        ('SWEEP','New Sweep','Create another independent sweep from the saved edges'),
        ('REPLACE','Replace Edges','Replace just the stored edges with the current selection'),
        ('REMOVE','Remove','Forget the set without deleting edges or existing sweeps'),
        ('RETURN','Edit Source','Return to the source mesh in Edit Mode')])
    label: StringProperty(name="Name",default="Trim")

    @classmethod
    def poll(cls,c):
        return c.object is not None and c.mode in {'OBJECT','EDIT_MESH'}

    @classmethod
    def description(cls,c,props):
        return {
            'ALL':'Check every set on this mesh',
            'NONE':'Uncheck every set on this mesh',
            'ASSIGN':'Replace the checked assignments with the active profile or assembly',
            'BATCH':'Create one new sweep per checked set using each row’s profile or assembly',
            'ASSIGN_SWEEP':'Assign the active profile or assembly to every checked set and create new sweeps',
            'SAVE':'Save selected edges with the active section on this mesh',
            'RETURN':'Select more edges on the source mesh',
            'SWEEP':'Create a new independent sweep with the assigned section',
            'RECALL':'Select the saved edges and activate their assigned section',
            'REMOVE':'Forget this edge set without removing geometry',
            'REPLACE':'Replace this set with the currently selected edges',
        }.get(props.action,'Manage saved edge sets')

    def invoke(self,c,event):
        if self.action=='SAVE':
            self.label="Edges "+str(len(c.object.cpc_edge_sets)+1)
            return c.window_manager.invoke_props_dialog(self,width=280)
        if self.action in {'REMOVE','REPLACE'}:
            return c.window_manager.invoke_confirm(self,event)
        return self.execute(c)

    def draw(self,c):
        self.layout.prop(self,"label")

    def execute(self,c):
        obj=c.object
        try:
            if self.action=='RETURN':
                if c.mode!='OBJECT':raise ValueError("Return to Object Mode first")
                enter(c,obj if obj.type=="MESH" else obj.cpc_edge_source)
                return {'FINISHED'}
            if obj.type!='MESH':raise ValueError("Choose the source mesh")
            sets=obj.cpc_edge_sets
            if self.action in {'ALL','NONE','ASSIGN','BATCH','ASSIGN_SWEEP'}:
                batch(self,c,self.action)
                return {'FINISHED'}
            idx=obj.cpc_edge_set_index
            item=sets[idx] if 0<=idx<len(sets) else None
            if self.action!='SAVE' and not item:raise ValueError("Choose an edge set")
            if self.action in {'SAVE','REPLACE'}:
                if obj.mode!='EDIT':raise ValueError("Select edges in Edit Mode")
                record=snapshot(obj)
                if self.action=='SAVE':
                    name=self.label.strip()
                    if not name or sets.get(name) is not None:raise ValueError("Use a unique edge set name")
                    item=sets.add()
                    item.name=name
                    item.profile=c.scene.cpc_settings.active_profile
                    obj.cpc_edge_set_index=len(sets)-1
                for k,v in record.items():setattr(item,k,v)
            elif self.action=='REMOVE':
                sets.remove(idx)
                obj.cpc_edge_set_index=max(0,min(idx,len(sets)-1))
            elif self.action=='RECALL':
                resolve(obj,item)
                if obj.mode!='EDIT':enter(c,obj)
                else:bpy.ops.mesh.select_mode(type='EDGE')
                bm,_,found,_=resolve(obj,item)
                bm.select_history.clear()
                for group in (bm.faces,bm.edges,bm.verts):
                    for elem in group:elem.select=False
                for edge in found:edge.select_set(True)
                bm.select_flush_mode()
                bmesh.update_edit_mesh(obj.data,loop_triangles=False,destructive=False)
                if item.profile:c.scene.cpc_settings.active_profile=item.profile
            elif self.action=='SWEEP':
                if not item.profile:raise ValueError("Assign a profile or assembly to this set")
                _,verts,_,pairs=resolve(obj,item)
                paths,flags=path_data(obj,verts,pairs)
                result=create(self,c,obj,item.profile,paths,flags,item.name)
                self.report({'INFO'},"Created "+result.name)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}

def draw(layout,c):
    obj=c.object
    if not obj:return
    if obj.type=='CURVE' and obj.cpc_edge_source and c.mode=='OBJECT':
        layout.operator("cpc.edge_set",text="Back to Source Edges",icon='EDITMODE_HLT').action='RETURN'
    if obj.type!='MESH' or obj.mode not in {'EDIT','OBJECT'}:return
    settings=c.scene.cpc_settings
    layout.operator_context='INVOKE_DEFAULT'
    if obj.mode=='EDIT':
        layout.operator("cpc.sweep_selected_edges",icon='OUTLINER_OB_CURVE')
        layout.prop(settings,'sweep_keep_edit')
        layout.operator("cpc.edge_set",text="Save Edge Set",icon='ADD').action='SAVE'
    elif obj.visible_get() and not obj.hide_select:
        layout.operator("cpc.edge_set",text="Select Mesh Edges",icon='EDITMODE_HLT').action='RETURN'
    if not obj.cpc_edge_sets:return
    box=layout.box()
    sets=obj.cpc_edge_sets
    checked=[item for item in sets if item.included]
    n=len(checked)
    header=box.row(align=True)
    header.label(text=f"Saved Edges  {n}/{len(sets)}")
    header.operator("cpc.edge_set",text="All").action='ALL'
    header.operator("cpc.edge_set",text="None").action='NONE'
    box.template_list("CPC_UL_EdgeSets","cpc_sets",obj,"cpc_edge_sets",obj,"cpc_edge_set_index",rows=3,maxrows=6)
    i=obj.cpc_edge_set_index
    if not 0<=i<len(sets):return
    item=sets[i]
    if settings.fill_caps and any(r.profile and r.profile.get("cpc_assembly_json") for r in checked+[item]):
        box.label(text="Check assembly caps",icon='ERROR')
    row=box.row(align=True)
    row.operator("cpc.edge_set",text=f"Select ({item.count})").action='RECALL'
    row.operator("cpc.edge_set",text="New Sweep").action='SWEEP'
    if obj.mode=='EDIT':row.operator("cpc.edge_set",text="",icon='FILE_REFRESH').action='REPLACE'
    row.operator("cpc.edge_set",text="",icon='TRASH').action='REMOVE'

    box.separator()
    options=box.column(align=True)
    options.enabled=n>0
    row=options.row(align=True)
    row.enabled=bool(settings.active_profile)
    row.operator("cpc.edge_set",text="Assign").action='ASSIGN'
    row.operator("cpc.edge_set",text="Assign + Sweep").action='ASSIGN_SWEEP'
    title="Sweep All" if n==len(sets) else "Sweep Checked"
    options.operator("cpc.edge_set",text=f"{title} ({n})",icon='OUTLINER_OB_CURVE').action='BATCH'


def register():
    bpy.utils.register_class(CPC_UL_EdgeSets)
    bpy.utils.register_class(CPC_EdgeSet)
    bpy.types.Object.cpc_edge_sets=CollectionProperty(type=CPC_EdgeSet)
    bpy.types.Object.cpc_edge_set_index=IntProperty(default=0,min=0)
    bpy.types.Object.cpc_edge_source=PointerProperty(type=bpy.types.Object)
    bpy.utils.register_class(CPC_OT_EdgeSet)

def unregister():
    bpy.utils.unregister_class(CPC_UL_EdgeSets)
    bpy.utils.unregister_class(CPC_OT_EdgeSet)
    del bpy.types.Object.cpc_edge_source,bpy.types.Object.cpc_edge_set_index,bpy.types.Object.cpc_edge_sets
    bpy.utils.unregister_class(CPC_EdgeSet)
