// The network relay end to end: real Y.Docs through `x3dgo relay` (hagopjay/x3d.go) over WebSockets.
// Needs the x3dgo binary: X3DGO=/path/to/x3dgo node --test test/relay.test.js (skipped without it).
import test from 'node:test'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { X3DDoc } from '../src/yx3d.js'
import { RelayProvider } from '../src/relay-provider.js'

const BIN = process.env.X3DGO
const PORT = 18000 + Math.floor(Math.random() * 1000)
const URL = `ws://127.0.0.1:${PORT}/sync/`
const DIR = mkdtempSync(join(tmpdir(), 'x3dsync-'))
const SRC = `<X3D profile="Interchange" version="4.0"><Scene>
<Transform DEF="Crate" translation="0 0 0"><Shape><Appearance><Material DEF="Paint" diffuseColor="0.8 0.5 0.2"/></Appearance><Box/></Shape></Transform>
<Transform DEF="Lamp" translation="2 0 0"><Shape><Appearance><Material/></Appearance><Sphere/></Shape></Transform>
</Scene></X3D>`

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
async function until(f, ms = 8000, what = 'condition') {
  const t0 = Date.now()
  while (!f()) { if (Date.now() - t0 > ms) throw new Error(`timed out waiting for ${what}`); await sleep(20) }
}
function startRelay() {
  const p = spawn(BIN, ['relay', '-http', `127.0.0.1:${PORT}`, '-data', DIR, '-compact-after', '50', '-rate', '5000'], { stdio: process.env.RELAYLOG ? 'inherit' : 'ignore' })
  return p
}
async function peer(room, name) {
  const d = new X3DDoc()
  const p = new RelayProvider(d.doc, URL + room, { name })
  await until(() => p.status === 'synced', 8000, `${name} synced`)
  return { d, p }
}
const same = (...ps) => ps.every((x) => x.d.toXML() === ps[0].d.toXML())

test('x3d.yjs over the x3dgo relay', { skip: !BIN && 'set X3DGO to the x3dgo binary' }, async (t) => {
  let relay = startRelay()
  await sleep(400)
  t.after(() => relay.kill())

  const a = await peer('scene', 'alice')
  a.d.loadXML(SRC)
  const b = await peer('scene', 'bob'), c = await peer('scene', 'agent')
  await until(() => same(a, b, c) && b.d.findByDef('Crate'), 8000, 'initial convergence')

  await t.test('concurrent edits from three peers converge', async () => {
    const crate = a.d.findByDef('Crate'), paint = a.d.findByDef('Paint')
    for (let i = 0; i < 60; i++) {
      a.d.setField(crate, 'translation', `${i} 0 0`)
      b.d.setField(paint, 'diffuseColor', `${i / 60} 0 1`)
      c.d.setField(crate, 'scale', `1 ${1 + i / 60} 1`)
    }
    await until(() => same(a, b, c) && a.d.getField(crate, 'scale') === `1 ${1 + 59 / 60} 1`, 8000, 'convergence')
    assert.equal(b.d.getField(crate, 'translation'), '59 0 0')
  })

  await t.test('a peer that edits offline converges on reconnect', async () => {
    const crate = a.d.findByDef('Crate'), lamp = a.d.findByDef('Lamp')
    b.p.disconnect()
    b.d.setField(lamp, 'translation', '9 9 9')         // offline edit
    b.d.addXML('<Transform DEF="BobsCone"><Shape><Cone/></Shape></Transform>')
    a.d.setField(crate, 'rotation', '0 1 0 1.57')      // concurrent online edit
    await sleep(200)
    assert.notEqual(a.d.toXML(), b.d.toXML())
    b.p.connect()
    await until(() => same(a, b, c) && a.d.findByDef('BobsCone'), 8000, 'reconnect convergence')
    assert.equal(c.d.getField(lamp, 'translation'), '9 9 9')
  })

  await t.test('the relay asks for snapshots, and a late joiner gets the scene from the compacted log', async () => {
    const crate = a.d.findByDef('Crate')
    for (let i = 0; i < 300; i++) a.d.setField(crate, 'translation', `${i} 1 0`)
    await until(() => same(a, b, c), 8000, 'convergence before late join')
    await sleep(300)
    const rooms = await (await fetch(`http://127.0.0.1:${PORT}/rooms`)).json()
    const room = rooms.find((r) => r.room === 'scene')
    assert.ok(room.head > 450, `head ${room.head}`)
    assert.ok(room.entries < 120, `log kept ${room.entries} entries of ${room.head}: not compacted`)
    const d = await peer('scene', 'late')
    await until(() => same(a, d), 8000, 'late joiner')
    assert.equal(d.d.getField(crate, 'translation'), '299 1 0')
    d.p.destroy()
  })

  await t.test('the room survives a relay restart', async () => {
    relay.kill()
    await until(() => a.p.status === 'offline', 8000, 'offline after kill')
    a.d.setField(a.d.findByDef('Paint'), 'diffuseColor', '0 1 0') // made while the relay is down
    relay = startRelay()
    await until(() => a.p.status === 'synced' && b.p.status === 'synced', 10000, 'reconnect after restart')
    const e = await peer('scene', 'after-restart')
    await until(() => same(a, b, c, e), 8000, 'convergence after restart')
    assert.equal(e.d.getField(e.d.findByDef('Paint'), 'diffuseColor'), '0 1 0')
    e.p.destroy()
  })

  for (const x of [a, b, c]) x.p.destroy()
})
