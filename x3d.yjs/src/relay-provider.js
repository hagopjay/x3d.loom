// Connects a Y.Doc to a room on an x3dsync/1 relay (`x3dgo relay`, hagopjay/x3d.go): the network
// transport that `Link` stands in for. Works in browsers and in Node 22+ (global WebSocket).
//
//   const p = new RelayProvider(doc.doc, 'ws://127.0.0.1:8081/sync/my-scene', { name: 'alice' })
//   p.on('status', s => ...)   // 'connecting' | 'synced' | 'offline'
//   p.disconnect() / p.connect()
//
// Protocol, in short (see relay.go for the whole of it): every local Yjs update goes to the relay as
// UPDATE; the relay appends it to the room's log and sends it to every peer, the sender included, with
// its log position. A joining peer gets the whole log, then SYNCED, then sends its own full state as
// one update, so edits made while offline reach the room. When the log grows, the relay asks one peer
// for a SNAPSHOT: Y.encodeStateAsUpdate of a document that has applied the log up to a position, which
// replaces those entries. Yjs updates are idempotent, so receiving one twice is harmless.
import * as Y from 'yjs'

const UPDATE = 0x01, SNAPSHOT = 0x02, AWARENESS = 0x03, HELLO = 0x10, SYNCED = 0x11, COMPACT = 0x12, PEERS = 0x13
const ORIGIN = Symbol('relay')

export class RelayProvider {
  constructor(doc, url, { name = '', connect = true, WebSocketImpl = globalThis.WebSocket, backoff = [250, 500, 1000, 2000, 4000] } = {}) {
    this.doc = doc; this.url = url; this.name = name; this.WS = WebSocketImpl; this.backoff = backoff
    this.status = 'offline'; this.peer = 0; this.applied = 0; this.peers = []; this.stats = { sent: 0, received: 0, bytesOut: 0, bytesIn: 0, snapshots: 0 }
    this._handlers = new Map(); this._tries = 0; this._want = false; this._ws = null
    this._onUpdate = (u, origin) => { if (origin !== ORIGIN) this._send(UPDATE, u) }
    doc.on('update', this._onUpdate)
    if (connect) this.connect()
  }
  on(ev, f) { (this._handlers.get(ev) || this._handlers.set(ev, []).get(ev)).push(f); return this }
  _emit(ev, ...a) { for (const f of this._handlers.get(ev) || []) f(...a) }
  _setStatus(s) { if (s !== this.status) { this.status = s; this._emit('status', s) } }

  connect() {
    this._want = true
    if (this._ws) return
    this._setStatus('connecting')
    const q = new URLSearchParams({ name: this.name })
    if (this.peer) q.set('id', String(this.peer))
    const ws = new this.WS(`${this.url}${this.url.includes('?') ? '&' : '?'}${q}`)
    ws.binaryType = 'arraybuffer'
    this._ws = ws
    ws.onopen = () => { this._tries = 0 }
    ws.onmessage = (ev) => this._receive(new Uint8Array(ev.data))
    ws.onclose = () => {
      this._ws = null; this._setStatus('offline')
      if (this._want) setTimeout(() => this._want && this.connect(), this.backoff[Math.min(this._tries++, this.backoff.length - 1)])
    }
    ws.onerror = () => {}
  }
  disconnect() { this._want = false; this._ws?.close(); this._ws = null; this._setStatus('offline') }
  destroy() { this.disconnect(); this.doc.off('update', this._onUpdate) }

  setAwareness(bytes) { this._send(AWARENESS, bytes) }

  _send(kind, payload, seq) {
    const ws = this._ws
    if (!ws || ws.readyState !== 1 || this.status !== 'synced') return false // offline edits wait in the doc
    const head = seq === undefined ? 1 : 9
    const b = new Uint8Array(head + payload.length)
    b[0] = kind
    if (seq !== undefined) new DataView(b.buffer).setBigUint64(1, BigInt(seq))
    b.set(payload, head)
    ws.send(b)
    this.stats.sent++; this.stats.bytesOut += b.length
    return true
  }

  _receive(m) {
    const dv = new DataView(m.buffer, m.byteOffset, m.byteLength)
    this.stats.received++; this.stats.bytesIn += m.length
    switch (m[0]) {
      case HELLO: {
        const h = JSON.parse(new TextDecoder().decode(m.subarray(1)))
        this.peer = h.peer; this.room = h.room; this.applied = 0
        this._emit('hello', h)
        break
      }
      case UPDATE: {
        const seq = Number(dv.getBigUint64(1))
        Y.applyUpdate(this.doc, m.subarray(9), ORIGIN)
        this.applied = Math.max(this.applied, seq)
        this._emit('update', seq)
        break
      }
      case SYNCED: {
        this._setStatus('synced')
        // Whatever this doc holds that the room may lack (offline edits, a fresh local load) goes up as one update.
        this._send(UPDATE, Y.encodeStateAsUpdate(this.doc))
        this._emit('synced', Number(dv.getBigUint64(1)))
        break
      }
      case COMPACT: {
        // Everything up to `applied` is in this doc; the snapshot stands for it.
        const upto = this.applied
        if (upto > 0 && this._send(SNAPSHOT, Y.encodeStateAsUpdate(this.doc), upto)) this.stats.snapshots++
        break
      }
      case AWARENESS: this._emit('awareness', dv.getUint32(1), m.subarray(5)); break
      case PEERS: this.peers = JSON.parse(new TextDecoder().decode(m.subarray(1))); this._emit('peers', this.peers); break
    }
  }
}
