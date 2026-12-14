# Cleans up a generated model: level it, face it the right way, deepen the baked colour, shrink textures, export GLB.
import bpy,sys,math
import numpy as np
from mathutils import Matrix
a=sys.argv[sys.argv.index('--')+1:]
src,dst,yaw,level,sat,gam=a[0],a[1],float(a[2]),a[3]=='1',float(a[4]),float(a[5])
for o in list(bpy.data.objects): bpy.data.objects.remove(o,do_unlink=True)
bpy.ops.import_scene.gltf(filepath=src)
obs=[o for o in bpy.data.objects if o.type=='MESH']
for o in obs:
    o.data.transform(o.matrix_world); o.matrix_world=Matrix()
me=obs[0].data
V=np.array([v.co[:] for v in me.vertices])
def R(ax,ay,az):
    return (Matrix.Rotation(az,3,'Z')@Matrix.Rotation(ay,3,'Y')@Matrix.Rotation(ax,3,'X'))
if level:
    P=V[::max(1,len(V)//3000)]
    def vol(ang):
        Q=P@np.array(R(*ang)).T; d=Q.max(0)-Q.min(0); return d[0]*d[1]*d[2]
    best=(1e9,(0,0,0))
    rng=[math.radians(x) for x in range(-45,46,5)]
    for x in rng:
        for y in rng:
            for z in rng:
                v=vol((x,y,z))
                if v<best[0]: best=(v,(x,y,z))
    for step in (2,1,.5,.25):
        s=math.radians(step); b=best[1]
        for dx in (-2,-1,0,1,2):
            for dy in (-2,-1,0,1,2):
                for dz in (-2,-1,0,1,2):
                    ang=(b[0]+dx*s,b[1]+dy*s,b[2]+dz*s); v=vol(ang)
                    if v<best[0]: best=(v,ang)
    print('LEVEL',[round(math.degrees(x),1) for x in best[1]])
    me.transform(R(*best[1]).to_4x4())
me.transform(Matrix.Rotation(math.radians(yaw),4,'Z'))
V=np.array([v.co[:] for v in me.vertices]); c=(V.max(0)+V.min(0))/2
me.transform(Matrix.Translation((-c[0],-c[1],-c[2])))
print('DIMS',[round(x,3) for x in (V.max(0)-V.min(0))])
for im in bpy.data.images:
    if im.size[0]<8: continue
    if im.name.startswith('Color'):
        n=im.size[0]; px=np.array(im.pixels[:],dtype=np.float32).reshape(-1,4)
        rgb=px[:,:3]; g=rgb.mean(1,keepdims=True); rgb=np.clip(g+(rgb-g)*sat,0,1)**gam; px[:,:3]=rgb
        im.pixels.foreach_set(px.ravel())
    im.scale(1024,1024); im.pack()
for o in obs: o.select_set(True)
try: bpy.ops.export_scene.gltf(filepath=dst,export_format='GLB',use_selection=True,export_image_format='JPEG',export_jpeg_quality=88)
except TypeError: bpy.ops.export_scene.gltf(filepath=dst,export_format='GLB',use_selection=True,export_image_format='JPEG')
print('DONE')
