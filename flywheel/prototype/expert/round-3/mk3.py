import math,random
random.seed(4)
# water: 32x32 ripple texture, tiled; rock: a lumpy height field sunk into the water
N=32; px=[]
for y in range(N):
    for x in range(N):
        v=.5+.5*math.sin(2*math.pi*(y/8+.35*math.sin(2*math.pi*x/32)+.15*math.sin(4*math.pi*x/32+1))); v=v**2
        px.append('0x%02X%02X%02X'%tuple(round(a+(b-a)*v) for a,b in((0x28,0x80),(0x58,0xB0),(0xE0,0xFF))))
n=15; h=[]
for j in range(n):
    for i in range(n):
        u,v=(i/(n-1)*2-1),(j/(n-1)*2-1); r=math.hypot(u*1.0,v*1.05)+.10*math.sin(3*math.atan2(v,u))
        h.append(f"{max(-.3,1.9*(1-r**2.2)+random.uniform(-.22,.22)) if r<1.05 else -.3:.2f}")
mat="\n          <Material diffuseColor='1 1 1'/>"
def scene(m): return f"""<?xml version="1.0" encoding="UTF-8"?>
<X3D profile='Immersive' version='4.0' xmlns:xsd='http://www.w3.org/2001/XMLSchema-instance' xsd:noNamespaceSchemaLocation='https://www.web3d.org/specifications/x3d-4.0.xsd'>
  <head>
  </head>
  <Scene>
    <NavigationInfo headlight='false'/>
    <Background skyColor='0.01 0.01 0.03'/>
    <Viewpoint description='Shore' position='0 3.2 11' orientation='1 0 0 -0.2'/>
    <DirectionalLight direction='-0.5 -0.7 -0.5' intensity='0.35' global='true'/>
    <Transform translation='5 6.3 -14'>
      <Shape>
        <Appearance>
          <Material diffuseColor='0 0 0' emissiveColor='0.85 0.87 0.8'/>
        </Appearance>
        <Sphere radius='0.8'/>
      </Shape>
    </Transform>
    <Transform translation='-5 0 -2'>
      <Shape>
        <Appearance>
          <Material diffuseColor='0.6 0.58 0.55'/>
        </Appearance>
        <ElevationGrid xDimension='{n}' zDimension='{n}' xSpacing='0.36' zSpacing='0.36' creaseAngle='0.4' height='{' '.join(h)}'/>
      </Shape>
    </Transform>
    <Transform rotation='1 0 0 -1.5708'>
      <Shape>
        <Appearance>{m}
          <PixelTexture image='{N} {N} 3 {' '.join(px)}'>
            <TextureProperties magnificationFilter='AVG_PIXEL' minificationFilter='AVG_PIXEL_AVG_MIPMAP' generateMipMaps='true' boundaryModeS='REPEAT' boundaryModeT='REPEAT'/>
          </PixelTexture>
          <TextureTransform scale='8 8'/>
        </Appearance>
        <Rectangle2D size='40 30'/>
      </Shape>
    </Transform>
  </Scene>
</X3D>
"""
open('r3/set-a/twin-01.x3d','w').write(scene(mat)); open('r3/set-a/fault-01.x3d','w').write(scene(''))
open('r3i/set-a/pair-01.intent','w').write("at load: pixel 0.75 0.75 == 0.1 0.15 0.25 tol 0.12\n")
