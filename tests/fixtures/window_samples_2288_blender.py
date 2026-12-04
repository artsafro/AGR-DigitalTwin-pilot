"""new-case: independent native fixture for one-row windows and lower components (#2288)."""
import json
from pathlib import Path
import sys

import bpy


def box(name,x,y,z,X,Y,Z):
    bpy.ops.mesh.primitive_cube_add(size=1,location=((x+X)/2,(y+Y)/2,(z+Z)/2))
    o=bpy.context.object
    o.name=name
    o.scale=(X-x,Y-y,Z-z)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return o


def make(root,sizes):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system='METRIC'
    bpy.context.scene.unit_settings.scale_length=1
    starts=[5.0*i for i in range(len(sizes))]
    for i,(x,(w,h)) in enumerate(zip(starts,sizes,strict=True)):
        box(f'Sill {i}',x-.8,-.252,-.6,x+w+.8,-.005,-.03)
        box(f'Jamb L {i}',x-.8,-.252,-.03,x,-.005,h)
        box(f'Jamb R {i}',x+w,-.252,-.03,x+w+.8,-.005,h)
        box(f'Head {i}',x-.8,-.252,h,x+w+.8,-.005,h+.5)
    bpy.ops.wm.save_as_mainfile(filepath=str(root/'body.blend'),check_existing=False)
    for i,(x,(w,h)) in enumerate(zip(starts,sizes,strict=True)):
        box(f'Reference {i}',x,0,0,x+w,.1,h)
        box(f'Glazing {i}',x+.06,.049,.06,x+w-.06,.051,h-.06)
        box(f'Lower element {i}',x,-.25,-.03,x+w,0,0)
        if i==0:
            box('Integral source piece without semantic label',x,0,-.031,x+w,.20,.04)
    bpy.ops.wm.save_as_mainfile(filepath=str(root/'source.blend'),check_existing=False)


if __name__=='__main__':
    root,dimensions=sys.argv[sys.argv.index('--')+1:]
    make(Path(root),json.loads(dimensions))
