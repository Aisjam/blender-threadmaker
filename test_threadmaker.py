import sys, bpy,bmesh,math
from mathutils import Vector, Matrix
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import __init__ as tm
tm.register()
def run(name, segments, angle=0, inward=False, **kwargs):
 bpy.ops.object.mode_set(mode='OBJECT') if bpy.context.mode!='OBJECT' else None
 bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
 bpy.ops.mesh.primitive_cylinder_add(vertices=segments,radius=0.008,depth=0.010, end_fill_type='NGON')
 obj=bpy.context.object;obj.name=name
 if angle:obj.data.transform(Matrix.Rotation(angle,4,'X'))
 bpy.ops.object.mode_set(mode='EDIT')
 bm=bmesh.from_edit_mesh(obj.data)
 if inward:bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
 for f in bm.faces:f.select_set(len(f.verts)==4)
 bpy.context.tool_settings.mesh_select_mode=(False,False,True)
 bmesh.update_edit_mesh(obj.data)
 kwargs.setdefault('topology','QUAD' if kwargs.get('quad_runout',True) else 'LEGACY')
 result=bpy.ops.mesh.threadmaker(**kwargs)
 assert result=={'FINISHED'},(name,result)
 bm=bmesh.from_edit_mesh(obj.data)
 assert all(e.is_manifold for e in bm.edges),(name,'nonmanifold',sum(not e.is_manifold for e in bm.edges))
 assert all(v.link_edges for v in bm.verts)
 assert all(len(f.verts)==4 or len(f.verts)==segments for f in bm.faces) if kwargs['topology']=='QUAD' else True
 assert all(e.is_contiguous for e in bm.edges)
 assert any(f.select for f in bm.faces)
 assert all(f.calc_area()>1e-14 for f in bm.faces)
 print('PASS',name,len(bm.verts),len(bm.faces),sum(f.select for f in bm.faces))
 bpy.ops.object.mode_set(mode='OBJECT')
run('default',32)
run('rotated',48,angle=.78,turns=4,width=.65,taper=.7,runout=.7)
run('cut only',16,cut_only=True,turns=3,handed='LEFT')
run('inside',32,inward=True,starts=2,turns=6)
run('exact aligned',32,turns=4,margin=.05,width=.5,taper=.5,runout=.5)
run('fine',64,turns=12,starts=3,handed='LEFT')
run('absolute pitch and depth',32,pitch_mode='DISTANCE',pitch_distance=.0023,depth_mode='DISTANCE',depth_distance=.0006)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.008,depth=.01)
obj=bpy.context.object
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_mode(type='EDGE')
bpy.ops.mesh.select_all(action='DESELECT')
bm=bmesh.from_edit_mesh(obj.data)
for e in bm.edges:
 if abs(e.verts[0].co.z-e.verts[1].co.z)<1e-7:e.select_set(True)
bmesh.update_edit_mesh(obj.data)
assert bpy.ops.mesh.threadmaker(topology='QUAD')=={'FINISHED'}
bm=bmesh.from_edit_mesh(obj.data)
assert all(e.is_manifold for e in bm.edges)
print('PASS two edge loops',len(bm.verts),len(bm.faces))
bpy.ops.object.mode_set(mode='OBJECT')
# A band embedded in a continuous tube with closed caps and adjacent unselected faces.
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
n=32;zs=[-.009,-.005,0,.005,.009]
vs=[(.008*math.cos(2*math.pi*i/n),.008*math.sin(2*math.pi*i/n),z) for z in zs for i in range(n)]
fs=[(r*n+i,r*n+(i+1)%n,(r+1)*n+(i+1)%n,(r+1)*n+i) for r in range(len(zs)-1) for i in range(n)]
fs.extend([tuple(reversed(range(n))),tuple(range((len(zs)-1)*n,len(zs)*n))])
mesh=bpy.data.meshes.new('band test');mesh.from_pydata(vs,[],fs);mesh.update()
obj=bpy.data.objects.new('embedded band',mesh);bpy.context.collection.objects.link(obj);obj.select_set(True);bpy.context.view_layer.objects.active=obj
bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_mode(type='FACE');bpy.ops.mesh.select_all(action='DESELECT')
bm=bmesh.from_edit_mesh(mesh)
for f in bm.faces:
 if len(f.verts)==4 and -0.00501<=min(v.co.z for v in f.verts) and max(v.co.z for v in f.verts)<=.00501:f.select_set(True)
bmesh.update_edit_mesh(mesh)
assert bpy.ops.mesh.threadmaker(topology='QUAD')=={'FINISHED'}
bm=bmesh.from_edit_mesh(mesh)
assert all(e.is_manifold for e in bm.edges)
assert sum(1 for f in bm.faces if len(f.verts)==4 and abs(f.calc_center_median().z)>.0055)==64
print('PASS embedded band with unselected adjacent mesh')
# Rounded profile: preserve plateau and smooth four corners before runout.
p=tm.thread_profile(.55,.5,.25,4)
assert len(p)==22 and all(a[0]<b[0] for a,b in zip(p,p[1:]))
assert abs(tm.profile_height(p,.5)-1)<1e-8
run('bevel with rounded runout',48,bevel=.25,bevel_segments=4,runout=.65)
run('high bevel multi-start',32,bevel=.40,bevel_segments=6,starts=2,turns=5,handed='LEFT')
# Cap selection + detached watertight sleeve + actual mesh interference tests.
from mathutils.bvhtree import BVHTree
def cap_case(name,invert=False,handed='RIGHT',starts=1,bevel=.2,runout_mode='DEPTH',topology='QUAD'):
 bpy.ops.object.mode_set(mode='OBJECT') if bpy.context.mode!='OBJECT' else None
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=.008,depth=.010,end_fill_type='NGON')
 obj=bpy.context.object
 bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_mode(type='FACE');bpy.ops.mesh.select_all(action='DESELECT')
 bm=bmesh.from_edit_mesh(obj.data)
 for f in bm.faces:f.select_set(len(f.verts)==4)
 bmesh.update_edit_mesh(obj.data)
 assert bpy.ops.mesh.threadmaker(turns=4,bevel=bevel,bevel_segments=3,topology=topology,generate_cap=True,cap_offset=.00035,cap_wall=.0015,cap_relief=.6,invert_base=invert,handed=handed,starts=starts,runout_mode=runout_mode)=={'FINISHED'}
 bm=bmesh.from_edit_mesh(obj.data)
 assert all(e.is_manifold and e.is_contiguous for e in bm.edges),(name,'nonmanifold or wrong orientation')
 assert all(f.calc_area()>1e-14 for f in bm.faces)
 bm.verts.index_update()
 points=[v.co.copy() for v in bm.verts]
 male=[];cap=[]
 for f in bm.faces:
  (cap if f.select else male).append([v.index for v in f.verts])
 assert cap and male
 if topology=='QUAD':assert all(len(f)==4 or len(f)==48 for f in male)
 # The two parts must share no vertices.
 assert not ({i for f in cap for i in f}&{i for f in male for i in f})
 # Check cap and thread meshes for geometric intersections at assembly
 # and sample rotations along the screw path, until completely removed.
 male_bvh=BVHTree.FromPolygons(points,male,all_triangles=False)
 pitch=.010*(1-2*.06)/4
 lead=pitch*starts
 for frac in (0.,.05,.14,.31,.55,.81,1.05):
  dz=.010*frac*(-1 if invert else 1)
  theta=dz/lead*2*math.pi*(1 if handed=='RIGHT' else -1)
  rot=Matrix.Rotation(theta,3,'Z')
  cp=[rot@p+Vector((0,0,dz)) for p in points]
  cap_bvh=BVHTree.FromPolygons(cp,cap,all_triangles=False)
  assert not male_bvh.overlap(cap_bvh),(name,'collision at',frac)
 # Entry boundary should clear full crest. Opposite end retains thread profile.
 cv={i for f in cap for i in f}
 z=-.005 if not invert else .005
 entry=[math.hypot(points[i].x,points[i].y) for i in cv if abs(points[i].z-z)<1e-7]
 assert entry and min(entry)>.008+.0008+.0003
 print('PASS',name,len(male),len(cap),'faces; 7 screw-motion samples')
 bpy.ops.object.mode_set(mode='OBJECT')
cap_case('bevel and cap')
cap_case('inverted base, left-hand multi-start',invert=True,handed='LEFT',starts=2)
cap_case('sharp profile cap',bevel=0.)

run('width runout',32,bevel=.12,runout_mode='WIDTH',runout=.7)
run('combined runout',32,bevel=.12,runout_mode='COMBINED',runout=.7,runout_samples=2)
run('legacy topology',32,quad_runout=False,bevel=.12)
run('odd circumference',17,turns=3,bevel=.2,runout_samples=1)
run('zero runout',24,turns=3,runout=0)
run('exact pitch with extended fade',40,pitch_mode='DISTANCE',pitch_distance=.00173,runout=1.1,runout_samples=3,bevel=.07)
cap_case('width cap',runout_mode='WIDTH')
cap_case('combined cap',runout_mode='COMBINED')
run('snap default',32,topology='SNAP',runout=.5)
run('snap bevel',32,topology='SNAP',runout=.49,turns=5,bevel=.07,bevel_segments=1)
run('snap multi',48,topology='SNAP',starts=2,turns=6,handed='LEFT',bevel=.2,runout=.7)
run('snap rotated',24,topology='SNAP',angle=.78,bevel=.15,runout=.6)
run('snap odd count',17,topology='SNAP',bevel=.2,runout_samples=2)
run('snap exact pitch',40,topology='SNAP',pitch_mode='DISTANCE',pitch_distance=.00173,runout=1.1,runout_samples=2,bevel=.07)
run('snap cut only',32,topology='SNAP',cut_only=True)

run('snap zero runout',24,topology='SNAP',runout=0)
run('snap high threshold',32,topology='SNAP',snap_threshold=.20,runout=.9,bevel=.15)
run('snap width',32,topology='SNAP',runout_mode='WIDTH',bevel=.12,runout=.7)
run('snap combined',32,topology='SNAP',runout_mode='COMBINED',bevel=.12,runout=.7)
run('snap internal',32,topology='SNAP',inward=True,bevel=.15,runout=.6)
cap_case('snap cap',topology='SNAP')
cap_case('snap cap inverted',topology='SNAP',invert=True,handed='LEFT',starts=2)
# Verify default operator path and compare the same geometry to forced Quad.
def compare_default():
 results=[]
 for mode in ('QUAD',None):
  bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
  bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.008,depth=.01)
  o=bpy.context.object
  bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_mode(type='FACE');bpy.ops.mesh.select_all(action='DESELECT')
  bm=bmesh.from_edit_mesh(o.data)
  rim={tuple(v.co) for v in bm.verts}
  for f in bm.faces:f.select_set(len(f.verts)==4)
  bmesh.update_edit_mesh(o.data)
  a=dict(turns=5,bevel=.07,bevel_segments=1,runout=.49)
  if mode:a['topology']=mode
  assert bpy.ops.mesh.threadmaker(**a)=={'FINISHED'}
  bm=bmesh.from_edit_mesh(o.data)
  assert rim.issubset({tuple(v.co) for v in bm.verts})
  assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
  results.append(len(bm.faces)-2)
  bpy.ops.object.mode_set(mode='OBJECT')
 assert results[1]<results[0],results
 print('PASS default snap vs quad: original rims retained, faces',results)
compare_default()
