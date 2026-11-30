#!/usr/bin/env python3
"""Write cases/behaviour/*.x3d: small scenes for the exact tier with ASYMMETRIC motion, so a reversed or retargeted export
changes what is seen (palindromic keys hide a reversal: the render oracle's symmetric-sphere lesson, FM 616)."""
import pathlib
D = pathlib.Path(__file__).resolve().parent.parent / 'cases' / 'behaviour'; D.mkdir(parents=True, exist_ok=True)
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<X3D profile="Interactive" version="4.0" xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance" xsd:noNamespaceSchemaLocation="https://www.web3d.org/specifications/x3d-4.0.xsd"><head><meta name="title" content="{t}"/><meta name="description" content="{d}"/></head><Scene>\n<Viewpoint position="0 0 10"/><DirectionalLight direction="-0.3 -0.6 -1"/>\n'
def shape(c, geo='<Box size="1 1 1"/>'): return f'<Shape><Appearance><Material diffuseColor="{c}"/></Appearance>{geo}</Shape>'
def write(name, desc, body):
    (D / f'{name}.x3d').write_text(HEAD.format(t=name, d=desc) + body + '\n</Scene></X3D>\n')
write('click-once-asym', 'a click slides the box right on uneven keys, once',
  f'<Transform DEF="Slide" translation="-3 0 0"><TouchSensor DEF="Press"/>{shape("0.9 0.3 0.2")}</Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="2"/><PositionInterpolator DEF="P" key="0 0.3 1" keyValue="-3 0 0 -2.5 1 0 3 -1 0"/>\n'
  '<ROUTE fromNode="Press" fromField="touchTime" toNode="T" toField="startTime"/><ROUTE fromNode="T" fromField="fraction_changed" toNode="P" toField="set_fraction"/><ROUTE fromNode="P" fromField="value_changed" toNode="Slide" toField="translation"/>')
write('click-loop-spin', 'a click starts an endless spin about Z, fast then slow',
  f'<Transform DEF="Spin"><TouchSensor DEF="Press"/>{shape("0.2 0.6 0.9", "<Box size=\"3 0.6 0.6\"/>")}</Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="3" loop="true" startTime="1e30"/><OrientationInterpolator DEF="O" key="0 0.2 0.6 1" keyValue="0 0 1 0, 0 0 1 2.0, 0 0 1 4.0, 0 0 1 6.2"/>\n'
  '<ROUTE fromNode="Press" fromField="touchTime" toNode="T" toField="startTime"/><ROUTE fromNode="T" fromField="fraction_changed" toNode="O" toField="set_fraction"/><ROUTE fromNode="O" fromField="value_changed" toNode="Spin" toField="rotation"/>')
write('nested-target', 'the animated node sits inside a turned and scaled parent; a loop moves it along a ramp',
  f'<Transform rotation="0 0 1 0.5" scale="1.5 1.5 1.5" translation="0 -1 0"><Transform DEF="Inner">{shape("0.3 0.8 0.3", "<Sphere radius=\"0.5\"/>")}</Transform></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="2.5" loop="true"/><PositionInterpolator DEF="P" key="0 0.8 1" keyValue="-2 0 0 2 0.5 0 -2 0 0"/>\n'
  '<ROUTE fromNode="T" fromField="fraction_changed" toNode="P" toField="set_fraction"/><ROUTE fromNode="P" fromField="value_changed" toNode="Inner" toField="translation"/>')
write('two-buttons', 'two boxes, each starts its own clock on its own target',
  f'<Transform DEF="A" translation="-2 0 0"><TouchSensor DEF="PA"/>{shape("0.9 0.8 0.1")}</Transform><Transform DEF="Bx" translation="2 0 0"><TouchSensor DEF="PB"/>{shape("0.8 0.2 0.8")}</Transform>\n'
  '<TimeSensor DEF="TA" cycleInterval="1.5"/><PositionInterpolator DEF="IA" key="0 1" keyValue="-2 0 0 -2 2.5 0"/>\n'
  '<TimeSensor DEF="TB" cycleInterval="2"/><OrientationInterpolator DEF="IB" key="0 1" keyValue="1 0 0 0, 1 0 0 2.5"/>\n'
  '<ROUTE fromNode="PA" fromField="touchTime" toNode="TA" toField="startTime"/><ROUTE fromNode="TA" fromField="fraction_changed" toNode="IA" toField="set_fraction"/><ROUTE fromNode="IA" fromField="value_changed" toNode="A" toField="translation"/>\n'
  '<ROUTE fromNode="PB" fromField="touchTime" toNode="TB" toField="startTime"/><ROUTE fromNode="TB" fromField="fraction_changed" toNode="IB" toField="set_fraction"/><ROUTE fromNode="IB" fromField="value_changed" toNode="Bx" toField="rotation"/>')
write('keys-inside', 'keys start at 0.2 and end at 0.7 of the cycle: the value holds before and after',
  f'<Transform DEF="Hold" translation="0 -2 0"><TouchSensor DEF="Press"/>{shape("0.9 0.5 0.1")}</Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="3"/><PositionInterpolator DEF="P" key="0.2 0.7" keyValue="0 -2 0 1 2 0"/>\n'
  '<ROUTE fromNode="Press" fromField="touchTime" toNode="T" toField="startTime"/><ROUTE fromNode="T" fromField="fraction_changed" toNode="P" toField="set_fraction"/><ROUTE fromNode="P" fromField="value_changed" toNode="Hold" toField="translation"/>')
write('axes-tumble', 'a loop turns about changing axes, never the same way back',
  f'<Transform DEF="Tumble">{shape("0.6 0.6 0.9", "<Cone bottomRadius=\"0.8\" height=\"2\"/>")}</Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="4" loop="true"/><OrientationInterpolator DEF="O" key="0 0.3 0.6 1" keyValue="1 0 0 0, 1 0 0 1.2, 0 1 1 1.0, 0 0 1 2.4"/>\n'
  '<ROUTE fromNode="T" fromField="fraction_changed" toNode="O" toField="set_fraction"/><ROUTE fromNode="O" fromField="value_changed" toNode="Tumble" toField="rotation"/>')
write('grow-saw', 'a sawtooth scale loop: grows for most of the cycle, snaps back',
  f'<Transform DEF="Grow">{shape("0.9 0.2 0.4", "<Sphere radius=\"0.6\"/>")}</Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="2" loop="true"/><PositionInterpolator DEF="S" key="0 0.9 1" keyValue="0.5 0.5 0.5 2 1 1.5 0.5 0.5 0.5"/>\n'
  '<ROUTE fromNode="T" fromField="fraction_changed" toNode="S" toField="set_fraction"/><ROUTE fromNode="S" fromField="value_changed" toNode="Grow" toField="scale"/>')
write('one-clock-two-targets', 'one clock drives a position on one node and an orientation on another',
  f'<Transform DEF="Mv" translation="-3 1 0">{shape("0.2 0.9 0.6")}</Transform><Transform DEF="Rt" translation="2 -1 0">{shape("0.9 0.9 0.2", "<Box size=\"2 0.4 0.4\"/>")}</Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="3" loop="true"/><PositionInterpolator DEF="P" key="0 1" keyValue="-3 1 0 0 2 0"/><OrientationInterpolator DEF="O" key="0 1" keyValue="0 0 1 0, 0 0 1 3"/>\n'
  '<ROUTE fromNode="T" fromField="fraction_changed" toNode="P" toField="set_fraction"/><ROUTE fromNode="T" fromField="fraction_changed" toNode="O" toField="set_fraction"/><ROUTE fromNode="P" fromField="value_changed" toNode="Mv" toField="translation"/><ROUTE fromNode="O" fromField="value_changed" toNode="Rt" toField="rotation"/>')

# ---- pointer tier: material colour, emissive, transparency, Switch, visible (asymmetric keys again) ----
R = lambda a, b, c, d: f'<ROUTE fromNode="{a}" fromField="{b}" toNode="{c}" toField="{d}"/>'
write('colour-wrap', 'a loop takes the diffuse colour from red to violet across hue 0 (the shorter HSV arc), then to yellow',
  '<Transform translation="0 0 0"><Shape><Appearance><Material DEF="Paint" diffuseColor="1 0 0"/></Appearance><Sphere radius="1.2"/></Shape></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="3" loop="true"/><ColorInterpolator DEF="C" key="0 0.4 1" keyValue="1 0 0, 0.6 0 1, 1 0.9 0"/>\n'
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('C', 'value_changed', 'Paint', 'set_diffuseColor'))
write('glow-click', 'a click makes the box glow green, then fade, once',
  '<Transform DEF="Btn"><TouchSensor DEF="Press"/><Shape><Appearance><Material DEF="Glow" diffuseColor="0.3 0.3 0.3" emissiveColor="0 0 0"/></Appearance><Box size="2 2 2"/></Shape></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="2"/><ColorInterpolator DEF="C" key="0 0.2 1" keyValue="0 0 0, 0.1 1 0.2, 0 0 0"/>\n'
  + R('Press', 'touchTime', 'T', 'startTime') + R('T', 'fraction_changed', 'C', 'set_fraction') + R('C', 'value_changed', 'Glow', 'set_emissiveColor'))
write('fade-and-tint', 'one loop tints a material and fades it out on different keys: one glTF baseColorFactor channel',
  '<Shape><Appearance><Material DEF="M" diffuseColor="0.2 0.4 1"/></Appearance><Cylinder radius="1" height="2"/></Shape>\n'
  '<TimeSensor DEF="T" cycleInterval="4" loop="true"/><ColorInterpolator DEF="C" key="0 0.5 1" keyValue="0.2 0.4 1, 0.2 1 0.4, 0.2 0.4 1"/><ScalarInterpolator DEF="F" key="0.1 0.6 0.9" keyValue="0 0.8 0.3"/>\n'
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('T', 'fraction_changed', 'F', 'set_fraction') + R('C', 'value_changed', 'M', 'set_diffuseColor') + R('F', 'value_changed', 'M', 'set_transparency'))
write('switch-cycle', 'a loop steps a Switch through its three children on uneven keys',
  '<Switch DEF="Sw" whichChoice="0"><Shape><Appearance><Material diffuseColor="1 0.2 0.2"/></Appearance><Box size="1.5 1.5 1.5"/></Shape>'
  '<Shape><Appearance><Material diffuseColor="0.2 1 0.2"/></Appearance><Sphere radius="1"/></Shape><Shape><Appearance><Material diffuseColor="0.2 0.2 1"/></Appearance><Cone bottomRadius="1" height="2"/></Shape></Switch>\n'
  '<TimeSensor DEF="T" cycleInterval="3" loop="true"/><IntegerSequencer DEF="Q" key="0 0.2 0.7" keyValue="0 1 2"/>\n'
  + R('T', 'fraction_changed', 'Q', 'set_fraction') + R('Q', 'value_changed', 'Sw', 'set_whichChoice'))
write('blink-click', 'a click hides the sphere for the middle of a 2 s clock, once (X3D 4.0 visible)',
  '<Transform DEF="Btn" translation="-2 0 0"><TouchSensor DEF="Press"/><Shape><Appearance><Material diffuseColor="0.9 0.6 0.1"/></Appearance><Box size="1.5 1.5 1.5"/></Shape></Transform>\n'
  '<Transform DEF="Lamp" translation="2 0 0"><Shape><Appearance><Material diffuseColor="0.9 0.9 0.2"/></Appearance><Sphere radius="1"/></Shape></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="2"/><BooleanSequencer DEF="B" key="0 0.3 0.8" keyValue="true false true"/>\n'
  + R('Press', 'touchTime', 'T', 'startTime') + R('T', 'fraction_changed', 'B', 'set_fraction') + R('B', 'value_changed', 'Lamp', 'set_visible'))
write('unlit-tint', 'a loop tints an UnlitMaterial (its emissiveColor is the glTF base colour)',
  '<Shape><Appearance><UnlitMaterial DEF="U" emissiveColor="1 1 1"/></Appearance><Box size="2 1 1"/></Shape>\n'
  '<TimeSensor DEF="T" cycleInterval="2.5" loop="true"/><ColorInterpolator DEF="C" key="0 0.7 1" keyValue="1 1 1, 0.1 0.3 0.9, 1 1 1"/>\n'
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('C', 'value_changed', 'U', 'set_emissiveColor'))
write('physical-fade', 'a loop fades a PhysicalMaterial (baseColor + transparency) and recolours it',
  '<Shape><Appearance><PhysicalMaterial DEF="P" baseColor="0.9 0.3 0.1" metallic="0" roughness="0.5"/></Appearance><Sphere radius="1.1"/></Shape>\n'
  '<TimeSensor DEF="T" cycleInterval="3.5" loop="true"/><ColorInterpolator DEF="C" key="0 1" keyValue="0.9 0.3 0.1, 0.1 0.3 0.9"/><ScalarInterpolator DEF="F" key="0 0.3 1" keyValue="0 0.7 0"/>\n'
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('T', 'fraction_changed', 'F', 'set_fraction') + R('C', 'value_changed', 'P', 'set_baseColor') + R('F', 'value_changed', 'P', 'set_transparency'))
write('shared-material', 'two Shapes USE one Material; one clock recolours both',
  '<Transform translation="-1.5 0 0"><Shape><Appearance><Material DEF="Same" diffuseColor="0.1 0.8 0.8"/></Appearance><Box size="1.2 1.2 1.2"/></Shape></Transform>'
  '<Transform translation="1.5 0 0"><Shape><Appearance><Material USE="Same"/></Appearance><Sphere radius="0.8"/></Shape></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="2" loop="true"/><ColorInterpolator DEF="C" key="0 0.25 1" keyValue="0.1 0.8 0.8, 0.9 0.1 0.5, 0.1 0.8 0.8"/>\n'
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('C', 'value_changed', 'Same', 'set_diffuseColor'))
# ---- keys outside [0, 1]: a TimeSensor's fraction never leaves [0, 1], so X3D never reaches them (FM 616's other side) ----
write('keys-past-one', 'a key at 1.5 is never reached: at fraction 1 the value is half way along the last segment, and the loop restarts there',
  '<Transform DEF="Slide"><Shape><Appearance><Material diffuseColor="0.2 0.8 0.9"/></Appearance><Box/></Shape></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="3" loop="true"/><PositionInterpolator DEF="P" key="0 0.5 1.5" keyValue="-3 0 0 0 1 0 3 0 0"/>\n'
  + R('T', 'fraction_changed', 'P', 'set_fraction') + R('P', 'value_changed', 'Slide', 'translation'))
write('keys-outside-cycle', 'keys below 0 and above 1 on one clock: position, rotation, HSV colour and a Switch each start and end part way',
  '<Transform DEF="Mv" translation="-3 2 0"><Shape><Appearance><Material diffuseColor="0.2 0.9 0.6"/></Appearance><Box/></Shape></Transform>'
  '<Transform DEF="Rt" translation="3 2 0"><Shape><Appearance><Material diffuseColor="0.9 0.9 0.2"/></Appearance><Box size="2 0.4 0.4"/></Shape></Transform>\n'
  '<Transform translation="-2 -1.5 0"><Shape><Appearance><Material DEF="Paint" diffuseColor="1 0 0"/></Appearance><Sphere/></Shape></Transform>\n'
  '<Transform translation="2 -1.5 0"><Switch DEF="Sw" whichChoice="0"><Shape><Appearance><Material diffuseColor="1 0.2 0.2"/></Appearance><Box size="1.5 1.5 1.5"/></Shape>'
  '<Shape><Appearance><Material diffuseColor="0.2 1 0.2"/></Appearance><Sphere/></Shape><Shape><Appearance><Material diffuseColor="0.2 0.2 1"/></Appearance><Cone/></Shape></Switch></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="4" loop="true"/><PositionInterpolator DEF="P" key="-0.5 0.5 1.25" keyValue="-5 2 0 -2 3 0 -1 0 0"/>'
  '<OrientationInterpolator DEF="O" key="-0.4 0.4 1.6" keyValue="1 0 0 1.5, 0 0 1 0.5, 0 1 0 2.5"/>'
  '<ColorInterpolator DEF="C" key="-0.5 0.5 1.5" keyValue="1 0 0, 0.6 0 1, 1 0.9 0"/><IntegerSequencer DEF="Q" key="-0.2 0.3 0.7 1.4" keyValue="0 1 2 0"/>\n'
  + R('T', 'fraction_changed', 'P', 'set_fraction') + R('P', 'value_changed', 'Mv', 'translation')
  + R('T', 'fraction_changed', 'O', 'set_fraction') + R('O', 'value_changed', 'Rt', 'rotation')
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('C', 'value_changed', 'Paint', 'set_diffuseColor')
  + R('T', 'fraction_changed', 'Q', 'set_fraction') + R('Q', 'value_changed', 'Sw', 'set_whichChoice'))
write('vertex-colour-fade', 'one white Material on a box and on a quad with a Color node: the loop recolours the box only and fades both (the node replaces diffuseColor)',
  '<Transform translation="-1.7 0 0"><Shape><Appearance><Material DEF="M" diffuseColor="1 1 1"/></Appearance><Box size="2 2 2"/></Shape></Transform>\n'
  '<Transform translation="1.7 0 0"><Shape><Appearance><Material USE="M"/></Appearance><IndexedFaceSet colorPerVertex="false" coordIndex="0 1 2 3 -1"><Coordinate point="-1 -1 0 1 -1 0 1 1 0 -1 1 0"/><Color color="1 0.5 0"/></IndexedFaceSet></Shape></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="3" loop="true"/><ColorInterpolator DEF="C" key="0 0.4 1" keyValue="1 1 1, 0.1 0.3 0.9, 1 1 1"/><ScalarInterpolator DEF="F" key="0 0.7 1" keyValue="0 0.8 0"/>\n'
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('T', 'fraction_changed', 'F', 'set_fraction') + R('C', 'value_changed', 'M', 'set_diffuseColor') + R('F', 'value_changed', 'M', 'set_transparency'))
write('step-keys', 'doubled keys on one looping clock: a position and a rotation jump between ramps, a colour switches, a material fades and recolours in steps',
  '<Transform DEF="Mv" translation="-3 2 0"><Shape><Appearance><Material diffuseColor="0.2 0.9 0.6"/></Appearance><Box/></Shape></Transform>'
  '<Transform DEF="Rt" translation="3 2 0"><Shape><Appearance><Material diffuseColor="0.9 0.9 0.2"/></Appearance><Box size="2 0.4 0.4"/></Shape></Transform>\n'
  '<Transform translation="-2 -1.5 0"><Shape><Appearance><Material DEF="Paint" diffuseColor="1 0 0"/></Appearance><Sphere/></Shape></Transform>'
  '<Transform translation="2 -1.5 0"><Shape><Appearance><Material DEF="Fade" diffuseColor="0.1 0.8 0.2"/></Appearance><Sphere/></Shape></Transform>\n'
  '<TimeSensor DEF="T" cycleInterval="3" loop="true"/><PositionInterpolator DEF="P" key="0 0.3 0.3 0.7 0.7 1" keyValue="-5 2 0 -4 2 0 -2 3 0 -1 3 0 -5 1 0 -5 2 0"/>'
  '<OrientationInterpolator DEF="O" key="0 0.5 0.5 1" keyValue="0 0 1 0, 0 0 1 0.5, 0 0 1 2.0, 0 0 1 2.5"/>'
  '<ColorInterpolator DEF="C" key="0 0.4 0.4 1" keyValue="1 0 0, 1 0 0, 0 0 1, 0 0 1"/>'
  '<ColorInterpolator DEF="D" key="0 0.6 0.6 1" keyValue="0.1 0.8 0.2, 0.1 0.8 0.2, 0.9 0.8 0.1, 0.9 0.8 0.1"/><ScalarInterpolator DEF="F" key="0 0.25 0.25 1" keyValue="0 0 0.7 0.7"/>\n'
  + R('T', 'fraction_changed', 'P', 'set_fraction') + R('P', 'value_changed', 'Mv', 'translation')
  + R('T', 'fraction_changed', 'O', 'set_fraction') + R('O', 'value_changed', 'Rt', 'rotation')
  + R('T', 'fraction_changed', 'C', 'set_fraction') + R('C', 'value_changed', 'Paint', 'set_diffuseColor')
  + R('T', 'fraction_changed', 'D', 'set_fraction') + R('D', 'value_changed', 'Fade', 'set_diffuseColor')
  + R('T', 'fraction_changed', 'F', 'set_fraction') + R('F', 'value_changed', 'Fade', 'set_transparency'))
print(sorted(p.name for p in D.glob('*.x3d')))
