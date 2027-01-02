// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Multiplayer networking: lobby helpers, the WebTransport data plane (framed
// control stream, CBOR datagrams), remote-aircraft interpolation ~100 ms behind
// live, and match history. World servers are open and UNTRUSTED, and identity
// is self-asserted.
import { createAppClient } from '@mochi/web'
import { authenticated } from '../lib/config-store'
import { engaged, type MissionConfig } from '../lib/config'
import { allowed, closed } from './aircraft'
import { cbor_encode, cbor_decode } from './cbor'
import { parseDarts, type Dart } from './darts'
import { SIZE, STATE, type Voyage } from './flight'
import { frame, frames } from './framing'
import { datagram, queue, room, type Queued } from './batch'
import { read as status_read, type Report, type Status } from './mids'
import { registered } from './registration'
import { request } from './stores'
import { attitude as earth_attitude, point as earth_point, theatre, vector as earth_vector } from './earth'
import { parseWrecks, type Wreck } from './wrecks'

export { crossHost } from './host'

const POSE_RECORD = 40 // the server's fixed pose stride (world/games/air/air.go, pose_record) — MUST equal it exactly; the protocol byte below does not distinguish strides, so a build that disagrees here misparses every pose instead of being refused at the door
const PROTOCOL = 1 // 1: the 40-byte pose record, its position an offset from the datagram's origin (#134: a 32-bit float holds the earth's size to a metre and a half, a neighbour's offset to a centimetre) — byte 29 both engine fires, byte 30 his sideslip, byte 34 the emitter state (#30), the uint16 at 35 the gun expenditure (#163), bytes 37-38 his alpha and g (#164), byte 39 the arresting wire his hook holds. Must equal world/server/message.go's `protocol`: the server refuses any join that does not match it exactly (#184). DELIBERATELY NOT bumped for the #164 widening nor for the fires sharing byte 29 to make room for the sideslip (held at 1 on instruction both times), so client and server must ship together — a 37-byte peer would be ACCEPTED here and then misread every pose, and a peer on the older 39-byte layout would read a slip as a fire and a fire as a slip. The caught wire's byte widened it to 40 the same way.

// isEnvelope is the minimal shape every server message must have before it
// reaches handle(): an object with a string `kind` discriminator.
function isEnvelope(message: unknown): message is Record<string, unknown> {
  return (
    typeof message === 'object' &&
    message !== null &&
    typeof (message as { kind?: unknown }).kind === 'string'
  )
}

// MAX_SLOT bounds a slot index from an untrusted server - a slot is a map key
// and an identity, so a NaN or absurd value must not get through.
const MAX_SLOT = 256

// vector3 reads a server's [x, y, z], null unless all three are finite.
function vector3(value: unknown): [number, number, number] | null {
  if (!Array.isArray(value) || value.length < 3) return null
  const v: [number, number, number] = [Number(value[0]), Number(value[1]), Number(value[2])]
  return v.every(Number.isFinite) ? v : null
}

// local carries a pose from the world frame the server keeps (earth.ts EARTH)
// into the engine's own: its position, attitude and direction. The rings hold
// world positions, so a pose stays right however the engine's frame moves
// while it waits to be drawn.
export function local(pose: RemotePose): RemotePose {
  const r = theatre.inward
  if (r.plain) return pose
  const p = earth_point(r, { x: pose.position[0], y: pose.position[1], z: pose.position[2] })
  const d = earth_vector(r, { x: pose.direction[0], y: pose.direction[1], z: pose.direction[2] })
  const q = earth_attitude(r, { w: pose.attitude[0], x: pose.attitude[1], y: pose.attitude[2], z: pose.attitude[3] })
  return { ...pose, position: [p.x, p.y, p.z], direction: [d.x, d.y, d.z], attitude: [q.w, q.x, q.y, q.z] }
}

// core carries the server's own-state core into the engine's frame: its
// position, velocity and attitude words, the rest being the jet's own.
function core(words: Float64Array): Float64Array {
  const r = theatre.inward
  if (r.plain) return words
  const out = words.slice()
  const at = STATE.position, v = STATE.velocity, a = STATE.attitude
  const p = earth_point(r, { x: out[at], y: out[at + 1], z: out[at + 2] })
  const u = earth_vector(r, { x: out[v], y: out[v + 1], z: out[v + 2] })
  const q = earth_attitude(r, { w: out[a], x: out[a + 1], y: out[a + 2], z: out[a + 3] })
  out[at] = p.x
  out[at + 1] = p.y
  out[at + 2] = p.z
  out[v] = u.x
  out[v + 1] = u.y
  out[v + 2] = u.z
  out[a] = q.w
  out[a + 1] = q.x
  out[a + 2] = q.y
  out[a + 3] = q.z
  return out
}

function validSlot(value: unknown): boolean {
  return (
    Number.isInteger(value) &&
    (value as number) >= 0 &&
    (value as number) < MAX_SLOT
  )
}

// finiteScore keeps only the finite numeric entries of an untrusted score map,
// so a non-finite or wrongly-typed value cannot reach the scoreboard.
function finiteScore(value: unknown): Record<string, number> {
  const out: Record<string, number> = {}
  if (typeof value === 'object' && value !== null) {
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      const n = Number(v)
      if (Number.isFinite(n)) out[k] = n
    }
  }
  return out
}

// ---------------------------------------------------------------- lobby API

export interface WorldStatus {
  name: string
  version: string
  protocol: number
  games: string[]
  sessions: number
  players: number // in a match: the number flying
  present?: number // here: on the server page or in a match (older servers omit it)
  address: string
  certificate?: { hash: string; expires: number }
}

export interface WorldSession {
  session: string
  game: string
  mode: string
  label: string
  capacity: number
  players: { name: string; slot: number }[]
  created: number
  state: string
  permanent?: boolean
  mine?: boolean // this poll's own pilot made it (#77): the server matches our token rather than publishing anyone's
  offer?: boolean
  parameters?: Record<string, unknown> // curated rules subset (#17/#19): missiles, tod, clouds — what a joiner cares about before entering
}

// normalize_server turns what a player typed or a listing names - "host",
// "host:5000" or a full URL - into a lobby base URL. A bare host, with no
// scheme and no port, is a world server on its conventional port 4433; an
// address with a scheme keeps its own port (https://host is 443, http://host
// 80) and its path.
export function normalize_server(address: string): string {
  const typed = address.trim()
  if (!typed) return ''
  const schemed = /^https?:\/\//i.test(typed)
  const scheme = globalThis.location?.protocol === 'https:' ? 'https://' : 'http://'
  let url: URL
  try {
    url = new URL(schemed ? typed : scheme + typed)
  } catch {
    return typed.replace(/\/+$/, '') // not an address at all: asking it fails as unreachable
  }
  // The port as typed, not url.port: the parser drops a scheme's own port, so
  // "host:443" on an https page would read as no port at all.
  if (!schemed && !/^[^/?#]*:\d+(?:[/?#]|$)/.test(typed)) url.port = '4433'
  return (url.origin + url.pathname).replace(/\/+$/, '')
}

// pilot_mint makes the account's pilot secret: 128 random bits as hex, from
// getRandomValues, which every context has (randomUUID only a secure one).
export function pilot_mint(): string {
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  return hex(bytes)
}

// pilot_token is the token one world server sees for this player: SHA-256 of
// the account's secret and that server's lobby address, so a value a server
// holds owns and withdraws offers there and nowhere else. Undefined without a
// secret, or where the page has no SubtleCrypto (an insecure context, which
// has no WebTransport either).
export async function pilot_token(secret: string, server: string): Promise<string | undefined> {
  const subtle = globalThis.crypto?.subtle
  if (!secret || !subtle) return undefined
  const digest = await subtle.digest('SHA-256', new TextEncoder().encode(secret + '\n' + normalize_server(server)))
  return hex(new Uint8Array(digest))
}

// lobby_enter is the config after entering a server: the world it shows, the
// server first among the five recent ones, and the account's pilot secret,
// minted on its first entry. Read from the config as loaded: a config the
// server has not answered yet has neither the secret nor the list.
export function lobby_enter<T extends { world: string; servers: string; pilot: string }>(config: T, server: string): T {
  const recents = String(config.servers ?? '').split('\n').filter(Boolean)
  return {
    ...config,
    world: server,
    pilot: config.pilot || pilot_mint(),
    servers: [server, ...recents.filter((r) => r !== server)].slice(0, 5).join('\n'),
  }
}

// lobby_hold is entering a server before and after config/load has answered
// (#96): the entry is written (lobby_enter) only to the config as loaded, and
// the page holds the server until then. Written to the cache before the load,
// the edit carried a freshly minted pilot secret and a recent list of one over
// the account's own. It answers the config to write, null with none, and the
// server the page goes on holding: none once the entry is written, so a held
// entry is written once.
export function lobby_hold<T extends { world: string; servers: string; pilot: string }>(
  settled: boolean,
  config: T,
  server: string
): { config: T | null; held: string } {
  if (!settled) return { config: null, held: server }
  return { config: server ? lobby_enter(config, server) : null, held: '' }
}

// pilot_secret is the account's secret a token is worked out from (#102): the
// config's once config/load has answered, and none before then, when the
// config is the cache, perhaps another account's.
export function pilot_secret(settled: boolean, config: { pilot?: string }): string {
  return settled ? String(config.pilot ?? '') : ''
}

// pilot_known is the token the server page hands its panel (#568): undefined
// while it is on its way - the load, the secret a held entry mints, or the
// digest still out - null where none can be had (no SubtleCrypto, or no secret
// to work it from), else the token. key names the secret and the server a
// token was worked out for: one worked out for another is not this server's.
export function pilot_known(
  settled: boolean,
  secret: string,
  held: string,
  token: { key: string; value?: string } | null,
  key: string
): string | null | undefined {
  if (!settled) return undefined
  if (!secret) return held ? undefined : null
  return token?.key === key ? (token.value ?? null) : undefined
}

function hex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

// WIRE_TAIL is the ranges of the snapshot core's quantised tail words, by STATE
// index: the unit interval the wire carries maps onto [least, most]. The world
// server quantises with the same table (games/air/air.go wire_tail); every word
// not in it is a loss, a jam or a latch on [0, 1]. The signed words were
// clamped to zero on the way out, so a trim, a raised flap or toe-out arrived
// as nothing and every snapshot restarted the prediction from it.
const UNIT: [number, number] = [0, 1]
const FLAPS: [number, number] = [-0.79, 0.79] // the trailing edge, rad: 45 degrees either way, for those that pitch the jet as well
const CANARDS: [number, number] = [-1.6, 1.6] // rad: a quarter turn either way
const FLOW: [number, number] = [-3.2768, 3.2767] // an angle of attack, rad: a ten-thousandth a step, so that 0, not known, lands on one
export const WIRE_TAIL: Record<number, [number, number]> = {
  [STATE.loss]: [0, 8000], // shed mass, kg
  [STATE.loss + 4]: [-1.5, 1.5], // the pitch damper's washout, rad/s
  [STATE.datum]: [-0.07, 0.07], // the PA trim datum, rad: 4 degrees either way
  [STATE.bank]: [-0.06, 0.06], // the roll-trim datum, stick fraction
  [STATE.wing]: [0, 8000], // external fuel in the wing tanks, kg
  [STATE.centre]: [0, 8000], // and the centreline's
  [STATE.trailing]: FLAPS,
  [STATE.trailing + 1]: FLAPS,
  [STATE.toe]: [-0.27, 0.53], // the rudders' toe, rad: 15 degrees out, 30 in
  [STATE.canard]: CANARDS,
  [STATE.canard + 1]: CANARDS,
  [STATE.ship]: [-1, 65534], // the ship that holds the jet: a whole number a step
  [STATE.flow]: FLOW,
  [STATE.flow + 1]: FLOW,
  [STATE.pace]: [0, 6.5535], // a Mach number
  [STATE.lead]: [-0.065536, 0.065534], // the leading-edge flaps' difference, rad: 3 degrees either way, and 0 lands on a step
}

// wire_expand re-expands a snapshot's wire core to the flight core's SIZE
// words: 57 base words at full float64 precision, then the tail quantised to
// uint16, each word over its WIRE_TAIL range — at full float64 it burst the
// datagram MTU. null for a core too short to be one, or one whose base words
// are not all finite, which would poison the prediction.
export function wire_expand(bytes: unknown): Float64Array | null {
  if (!(bytes instanceof Uint8Array) || bytes.byteLength < 456 + (SIZE - 57) * 2) return null
  const expanded = new Float64Array(SIZE)
  const view = new DataView(bytes.buffer, bytes.byteOffset)
  for (let i = 0; i < 57; i++) {
    const w = view.getFloat64(i * 8, true)
    if (!Number.isFinite(w)) return null
    expanded[i] = w
  }
  for (let i = 57; i < SIZE; i++) {
    const [least, most] = WIRE_TAIL[i] ?? UNIT // BY INDEX: scaling "the last word" broke when #78 appended the gear words after Loss
    expanded[i] = least + (view.getUint16(57 * 8 + (i - 57) * 2, true) / 65535) * (most - least) // the uint16 tail is always finite
  }
  return expanded
}

// default_server is the conventional lobby URL on the page's own host — the
// natural default when the Mochi server's operator also runs a world server.
export function default_server(): string {
  return `${location.protocol === 'https:' ? 'https' : 'http'}://${location.hostname}:4433`
}

// LOBBY_TIMEOUT bounds every lobby request: an untrusted server that accepts a
// connection but never responds must not hang the UI (a stuck refresh, a busy
// state that never clears). withTimeout also folds in an optional caller signal
// so a polled request can be aborted on unmount or a server-address change.
const LOBBY_TIMEOUT = 8000

function withTimeout(signal?: AbortSignal): AbortSignal {
  const timeout = AbortSignal.timeout(LOBBY_TIMEOUT)
  return signal ? AbortSignal.any([signal, timeout]) : timeout
}

// LobbyKind is why a lobby request failed: unreachable (no answer at all),
// timeout (none in time), status (an error status naming no reason), refused
// (one naming a reason), malformed (an answer that is not the reply asked for).
export type LobbyKind = 'unreachable' | 'timeout' | 'status' | 'refused' | 'malformed'

// LobbyError is a world server's failure, for the page to word in the
// player's own language. The reason a refusal names is the server's own text,
// so it is data: shown only through a table of the reasons the page knows.
export class LobbyError extends Error {
  readonly kind: LobbyKind
  readonly status: number // the HTTP status, 0 with none
  readonly reason: string // the reason a refusal named, '' otherwise

  constructor(kind: LobbyKind, status = 0, reason = '') {
    super(status ? kind + ' ' + status : kind)
    this.name = 'LobbyError'
    this.kind = kind
    this.status = status
    this.reason = reason
  }
}

// lapse is the error a request with no answer rejects with: the caller's own
// abort as it came, since nobody is waiting for that answer; otherwise a
// timeout, or a server that could not be reached.
function lapse(error: unknown, signal?: AbortSignal): unknown {
  if (signal?.aborted || error instanceof LobbyError) return error
  const name = (error as { name?: unknown } | null)?.name
  return new LobbyError(name === 'TimeoutError' ? 'timeout' : 'unreachable')
}

// lobby_fetch asks a world server, bounded by LOBBY_TIMEOUT and the caller's signal.
async function lobby_fetch(url: string, init: RequestInit = {}, signal?: AbortSignal): Promise<Response> {
  try {
    return await fetch(url, { ...init, mode: 'cors', signal: withTimeout(signal) }) // method-ok: a world server's own endpoint (status, poll, sessions, chat), never a Mochi action
  } catch (e) {
    throw lapse(e, signal)
  }
}

// refusal is the error for an answer outside 2xx. Read only after the status
// check: an HTML 502 from a proxy is the status, not a parse failure.
async function refusal(response: Response): Promise<LobbyError> {
  const reason = text(fields(await response.json().catch(() => null))?.error, 64)
  return new LobbyError(reason ? 'refused' : 'status', response.status, reason)
}

// lobby_json is an answer's JSON body, or malformed when it has none.
async function lobby_json(response: Response, signal?: AbortSignal): Promise<unknown> {
  try {
    return await response.json()
  } catch (e) {
    if (signal?.aborted || (e as { name?: unknown } | null)?.name === 'TimeoutError') throw lapse(e, signal)
    throw new LobbyError('malformed', response.status)
  }
}

// The lobby's answers are read field by field at this boundary, as handle()
// reads the CBOR: each reader builds its value from what fits its type and
// drops the rest, so no component sees a shape its type does not promise.
const LOBBY_TEXT = 256 // the longest string a lobby field keeps
const LOBBY_SESSIONS = 200 // the most matches one listing shows
const LOBBY_LINES = 100 // the most chat lines one answer carries, and the room keeps

function fields(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

function text(value: unknown, most = LOBBY_TEXT): string {
  return typeof value === 'string' ? value.slice(0, most) : ''
}

// The match's strings are read at this boundary as the lobby's are, and as
// the honest server's own clean() writes them (world server/lobby.go): a
// string only, with no control or format character (a bidi override or a
// zero-width joiner would reorder or hide what follows), cut to the server's
// limit in characters. A hostile server's name is otherwise kept whole, up to
// a frame's 64 KiB, and recorded with every banner that names it.
const SPOKEN = { name: 32, team: 16, chat: 200, reason: 32, aircraft: 32 }
function spoken(value: unknown, most: number): string {
  if (typeof value !== 'string') return ''
  return Array.from(value.replace(/[\p{Cc}\p{Cf}]/gu, '').trim()).slice(0, most).join('')
}

function maybe(value: unknown): string | undefined {
  return typeof value === 'string' ? value.slice(0, LOBBY_TEXT) : undefined
}

function finite(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function lobby_status(value: unknown): WorldStatus {
  const s = fields(value)
  if (!s) throw new LobbyError('malformed')
  const certificate = fields(s.certificate)
  const hash = certificate?.hash
  const present = s.present
  return {
    name: text(s.name),
    version: text(s.version),
    protocol: finite(s.protocol),
    games: list(s.games)
      .filter((g): g is string => typeof g === 'string')
      .slice(0, 32)
      .map((g) => g.slice(0, LOBBY_TEXT)),
    sessions: finite(s.sessions),
    players: finite(s.players),
    ...(typeof present === 'number' && Number.isFinite(present) ? { present } : {}),
    address: text(s.address, 2048),
    ...(typeof hash === 'string'
      ? { certificate: { hash: hash.slice(0, LOBBY_TEXT), expires: finite(certificate?.expires) } }
      : {}),
  }
}

function lobby_sessions(value: unknown): WorldSession[] {
  const out: WorldSession[] = []
  const seen = new Set<string>()
  for (const entry of list(value)) {
    if (out.length >= LOBBY_SESSIONS) break
    const s = fields(entry)
    const session = text(s?.session)
    if (!s || !session || seen.has(session)) continue // the id is the row's key and what a join names
    seen.add(session)
    const players = list(s.players).slice(0, MAX_SLOT).flatMap((p) => {
      const player = fields(p)
      return player ? [{ name: text(player.name), slot: finite(player.slot) }] : []
    })
    const parameters = fields(s.parameters)
    out.push({
      session,
      game: text(s.game),
      mode: text(s.mode),
      label: text(s.label),
      capacity: finite(s.capacity),
      players,
      created: finite(s.created),
      state: text(s.state),
      permanent: s.permanent === true,
      mine: s.mine === true,
      offer: s.offer === true,
      ...(parameters ? { parameters } : {}),
    })
  }
  return out
}

// lobby_chat reads a chat answer. A cursor the server did not give stays where it was.
function lobby_chat(value: unknown, since: number): { lines: WorldChatLine[]; sequence: number } {
  const c = fields(value)
  const lines: WorldChatLine[] = []
  for (const entry of list(c?.lines)) {
    const line = fields(entry)
    const sequence = line?.sequence
    if (!line || typeof sequence !== 'number' || !Number.isFinite(sequence)) continue
    lines.push({
      sequence,
      time: finite(line.time),
      name: maybe(line.name),
      text: maybe(line.text),
      event: maybe(line.event),
      label: maybe(line.label),
    })
  }
  const cursor = c?.sequence
  const sequence = typeof cursor === 'number' && Number.isFinite(cursor) ? cursor : since
  return { lines: lines.slice(-LOBBY_LINES), sequence }
}

export async function world_create(
  server: string,
  request: {
    game: string
    mode: string
    label: string
    name?: string
    pilot?: string
    capacity?: number
    parameters?: Record<string, unknown>
  }
): Promise<{
  session: string
  address: string
  certificate?: { hash: string }
}> {
  const response = await lobby_fetch(server + '/sessions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })
  // Failed creates answer JSON ({error}), the reason the refusal carries.
  if (!response.ok) throw await refusal(response)
  const body = fields(await lobby_json(response))
  const reason = text(body?.error, 64)
  if (reason) throw new LobbyError('refused', response.status, reason)
  const session = text(body?.session)
  const address = text(body?.address, 2048)
  if (!session || !address) throw new LobbyError('malformed', response.status)
  const hash = fields(body?.certificate)?.hash
  return {
    session,
    address,
    ...(typeof hash === 'string' ? { certificate: { hash: hash.slice(0, LOBBY_TEXT) } } : {}),
  }
}

// world_withdraw retires this pilot's own offer immediately — leaving the
// server page, or joining somebody else's match. The server's heartbeat
// timeout is only the backstop for a tab that vanished without saying so.
export async function world_withdraw(
  server: string,
  pilot: string
): Promise<void> {
  await lobby_fetch(server + '/withdraw', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pilot }),
  }).catch(() => {}) // best effort: the grace period covers a failed withdraw
}

// The server-wide lobby chat (#84): a polled ring beside the match list.
// Lines are player chat ({name, text}) or structured system events
// ({event: "made", name, label}) the caller renders in its own language.
export interface WorldChatLine {
  sequence: number
  time: number
  name?: string
  text?: string
  event?: string
  label?: string
}

export async function world_chat(
  server: string,
  since: number,
  signal?: AbortSignal
): Promise<{ lines: WorldChatLine[]; sequence: number }> {
  const response = await lobby_fetch(server + '/chat?since=' + since, {}, signal)
  if (!response.ok) throw await refusal(response)
  return lobby_chat(await lobby_json(response, signal), since)
}

// WorldPoll is everything the server page shows, from one request: the
// status, the match list and the lobby chat since a cursor.
export interface WorldPoll {
  status: WorldStatus
  sessions: WorldSession[]
  chat: { lines: WorldChatLine[]; sequence: number }
}

// world_poll asks a server for its status, match list and chat since a cursor
// in one read: the page's polls cost one read of the server's per-address
// budget instead of three, so a household behind one address is not refused.
// It is the only read the server page makes: a poll that fails, a server at
// its connection cap included, fails as it came, and is not asked again three
// times over. The pilot token rides it: on the server side the match-list
// read IS the heartbeat that keeps this player's own offer alive (#77).
export async function world_poll(
  server: string,
  game: string,
  since: number,
  signal?: AbortSignal,
  pilot?: string
): Promise<WorldPoll> {
  const query =
    '/poll?game=' +
    encodeURIComponent(game) +
    '&since=' +
    since +
    (pilot ? '&pilot=' + encodeURIComponent(pilot) : '')
  const response = await lobby_fetch(server + query, {}, signal)
  if (!response.ok) throw await refusal(response)
  const body = fields(await lobby_json(response, signal))
  if (!body) throw new LobbyError('malformed', response.status)
  return {
    status: lobby_status(body.status),
    sessions: lobby_sessions(body.sessions),
    chat: lobby_chat(body.chat, since),
  }
}

// LobbyView is what one shared poll of a server has seen: its status and
// match list (null and empty while it cannot be reached), the chat lines so
// far (the newest hundred), and the failure of the last poll, if it failed.
export interface LobbyView {
  status: WorldStatus | null
  sessions: WorldSession[]
  lines: WorldChatLine[]
  failure: unknown
}

export interface LobbyWatch {
  refresh(): Promise<void> // poll now, after any poll already in flight
  stop(): void
}

interface Lobby {
  server: string
  game: string
  pilot?: string
  cursor: number
  view: LobbyView | null
  listeners: Set<(view: LobbyView) => void>
  controller: AbortController
  pending: Promise<void> | null
  timer: ReturnType<typeof setInterval> | null
}

// LOBBY_POLL is how often a watched server is polled.
const LOBBY_POLL = 3000

const lobbies = new Map<string, Lobby>()

// lobby_room is the room after an answer: the held lines, then each new line
// once. A line joins only past the newest held, so an answer that repeats one
// - two requests that carried the same cursor, a server that ignores it -
// cannot show it twice. A cursor that went backwards is a server that
// restarted: its numbering began again, and the room with it.
function lobby_room(lobby: Lobby, chat: WorldPoll['chat']): WorldChatLine[] {
  const restarted = chat.sequence < lobby.cursor
  const held = restarted ? [] : (lobby.view?.lines ?? [])
  lobby.cursor = restarted ? 0 : chat.sequence
  if (restarted) return held
  let newest = held.length ? held[held.length - 1].sequence : -Infinity
  const fresh: WorldChatLine[] = []
  for (const line of chat.lines) {
    if (line.sequence <= newest) continue
    fresh.push(line)
    newest = line.sequence
  }
  return fresh.length ? [...held, ...fresh].slice(-LOBBY_LINES) : held
}

function lobby_pull(lobby: Lobby): Promise<void> {
  if (lobby.pending) return lobby.pending
  const signal = lobby.controller.signal
  lobby.pending = world_poll(lobby.server, lobby.game, lobby.cursor, signal, lobby.pilot)
    .then(
      (poll) => {
        if (signal.aborted) return
        const lines = lobby_room(lobby, poll.chat)
        lobby.view = { status: poll.status, sessions: poll.sessions, lines, failure: null }
      },
      (e: unknown) => {
        if (signal.aborted) return
        lobby.view = { status: null, sessions: [], lines: lobby.view?.lines ?? [], failure: e ?? new LobbyError('unreachable') }
      }
    )
    .finally(() => {
      lobby.pending = null
      if (signal.aborted || !lobby.view) return
      for (const listener of lobby.listeners) listener(lobby.view)
    })
  return lobby.pending
}

// lobby_watch shares one poll of a server among everything on the page that
// shows it - the match list and the lobby chat - so the page costs the server
// one read every three seconds rather than one per panel per poll. The
// listener is called with the view after every poll, and at once with the
// last one if a poll has already answered. A pilot token makes the shared
// poll this player's offer heartbeat.
export function lobby_watch(
  server: string,
  game: string,
  pilot: string | undefined,
  listener: (view: LobbyView) => void
): LobbyWatch {
  const key = game + ' ' + server
  let lobby = lobbies.get(key)
  if (!lobby) {
    lobby = {
      server,
      game,
      cursor: 0,
      view: null,
      listeners: new Set(),
      controller: new AbortController(),
      pending: null,
      timer: null,
    }
    lobbies.set(key, lobby)
  }
  const shared = lobby
  if (pilot) shared.pilot = pilot
  shared.listeners.add(listener)
  if (shared.view) listener(shared.view)
  if (!shared.timer) {
    void lobby_pull(shared)
    shared.timer = setInterval(() => void lobby_pull(shared), LOBBY_POLL)
  }
  let stopped = false
  return {
    refresh: () => {
      if (stopped) return Promise.resolve()
      return shared.pending ? shared.pending.then(() => lobby_pull(shared)) : lobby_pull(shared)
    },
    stop: () => {
      if (stopped) return
      stopped = true
      shared.listeners.delete(listener)
      if (shared.listeners.size) return
      if (shared.timer) clearInterval(shared.timer)
      shared.controller.abort()
      lobbies.delete(key)
    },
  }
}

export async function world_say(
  server: string,
  name: string,
  text: string
): Promise<void> {
  const response = await lobby_fetch(server + '/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, text }),
  })
  if (!response.ok) throw await refusal(response)
}

// Join is everything the engine needs to enter a session.
export interface Join {
  server: string // lobby base URL (for match records)
  title: string // the server's name, as its status gives it (for the flight log)
  address: string // WebTransport URL
  certificate?: { hash: string }
  session: string
  name: string
  team?: string // teams mode side choice ('red'/'blue'); absent = the server assigns the smaller side
  aircraft?: string // the aircraft asked for (aircraft.ts); the server flies the match's first where it is not allowed there, and says so in the welcome (refused). Absent takes the match's first
  registration?: string // the player's registration (registration.ts), told to everyone in the roster
  stores?: Record<string, { fixture: string; stores: string[] }> // the requested loadout (#17); the server validates against the catalog and the match rules and spawns the granted result
  fuel?: number // the requested spawn fuel in POUNDS (#221), like the IFEI; the server bounds it by the airframe's tank. Absent takes the match's own default
  chaff?: number | null // the requested dispenser split (#233): chaff bundles of the 60 cartridges, the rest flares; the server clamps it. Absent takes the match's own load
}

// ---------------------------------------------------------- the server page
//
// What the server page decides (components/Multiplayer.tsx and the server
// flow in MissionSetup.tsx), as functions of what it knows. The components
// wire them to their state and their buttons, and the tests call them.

// The reasons a refusal names that the page has words of its own for.
const LOBBY_REASONS = ['rate', 'full', 'offers'] as const
export type LobbyReason = (typeof LOBBY_REASONS)[number]

// LobbyWording is which of the page's wordings a failure takes.
type LobbyWording =
  | { kind: 'fallback' } // not a world server's failure: the caller's own words
  | { kind: 'refused'; reason: LobbyReason }
  | { kind: 'unreachable' }
  | { kind: 'timeout' }
  | { kind: 'malformed' }
  | { kind: 'status'; status: number }

// lobby_wording picks a failure's wording by its kind, never the browser's
// text or the server's. The reason a refusal names is worded only where the
// page knows it; any other, like an error status naming none, is shown by its
// status.
export function lobby_wording(error: unknown): LobbyWording {
  if (!(error instanceof LobbyError)) return { kind: 'fallback' }
  const reason = LOBBY_REASONS.find((known) => known === error.reason)
  if (error.kind === 'refused' && reason) return { kind: 'refused', reason }
  if (error.kind === 'unreachable' || error.kind === 'timeout' || error.kind === 'malformed') return { kind: error.kind }
  return { kind: 'status', status: error.status }
}

// LobbyOpen is what this page may use that players in general may not yet:
// air-to-ground (ground.ts), the tankers (tanker.ts) and the aircraft not
// released (aircraft.ts), each by a gate of its own.
export interface LobbyOpen {
  ground: boolean
  tankers?: boolean
  aircraft: boolean
}

// lobby_listed is the matches the page lists: one with air-to-ground open, one
// with tankers, or one that lists an aircraft not released, is listed only to a
// page that may use it.
export function lobby_listed(sessions: WorldSession[], open: LobbyOpen): WorldSession[] {
  return sessions.filter((s) => (open.ground || s.parameters?.ground !== true) && (open.tankers || s.parameters?.refuelling !== true) && (open.aircraft || !closed(s.parameters)))
}

// lobby_row is one listed match's gates. closed is the one gate, shared by
// the row and every button in it: a full or finished match must not be
// joinable by any of them, nor any match before this player's token is known
// (#568). cancel is the token that withdraws the match, or null where the row
// offers no Cancel: your own match is cancellable while it is an offer or
// stands empty. Flying it yourself ends its life as an offer, and without the
// second the match you then left would sit in every list until the idle
// sweep. One somebody is flying is theirs now.
export function lobby_row(
  session: WorldSession,
  pilot: string | null | undefined
): { closed: boolean; cancel: string | null } {
  const flying = (session.players ?? []).length
  return {
    closed: pilot === undefined || flying >= session.capacity || session.state === 'finished',
    cancel: pilot && session.mine && (session.offer || flying === 0) ? pilot : null,
  }
}

// lobby_gates is what the panel's own buttons let through. Nothing is created
// until the server has answered and this player's token is known (#568), so
// every offer has its owner and every join is armed with the loadout as
// loaded; and while a create is out nothing starts another, or leaves the
// page under it (#569).
export function lobby_gates(
  status: WorldStatus | null,
  pilot: string | null | undefined,
  busy: boolean
): { waiting: boolean; create: boolean; confirm: boolean } {
  const waiting = pilot === undefined
  return {
    waiting, // the token is still on its way, and the status line says so
    create: !!status && !busy && !waiting, // Create match, and its page's Create and fly
    confirm: !busy && !waiting, // the loadout page's Join
  }
}

// LobbyPending is a listed match's join waiting on the loadout page, and
// what it carries.
export interface LobbyPending {
  params: Join
  withdraw: string | null // the offer to retire on confirm, or null: carrying the token itself rather than a flag keeps "whose offer" and "whether" one decision
  parameters?: Record<string, unknown> // the match's own, which the loadout is armed for
  mode?: string
}

// lobby_join is the join of a listed match, or null while none may be
// entered: before the server has answered, and before this player's token is
// known (#568). Flying somebody else's match retires your own offer. Joining
// your OWN offer must not withdraw it: the withdraw wins the race against the
// game dial and kills a just-made match before its creator arrives. It is
// decided here and SPENT on confirm - withdrawing when the page merely
// opens would retire the offer of someone who then cancels.
export function lobby_join(
  page: {
    status: WorldStatus | null
    sessions: WorldSession[]
    server: string // the lobby's address
    name: string
    pilot: string | null | undefined
  },
  session: string,
  team?: string
): LobbyPending | null {
  const { status, sessions, server, name, pilot } = page
  if (!status || pilot === undefined) return null
  const target = sessions.find((s) => s.session === session)
  return {
    params: {
      server,
      title: status.name,
      address: status.address,
      certificate: status.certificate,
      session,
      name,
      team,
    },
    withdraw: pilot && !target?.mine ? pilot : null,
    parameters: target?.parameters,
    mode: target?.mode,
  }
}

// lobby_request is a join as it is sent: with the player's loadout, fuel and
// dispenser split as they stand when it goes, not as they stood when its
// dialog opened, so the jet that flies is the one the pilot just finished
// arming. Fuel and the split ride in the same request as the loadout (#221).
// A developer's &stores fit (stores.ts developer) takes the loadout's place,
// so the server grants the jet the engine flies, which is the join's request
// (#599).
export function lobby_request(
  params: Join,
  fit: Join['stores'] | null,
  load: Pick<Join, 'stores' | 'fuel' | 'chaff' | 'aircraft' | 'registration'>
): Join {
  return { ...params, ...(load.aircraft ? { aircraft: load.aircraft } : {}), ...(load.registration ? { registration: load.registration } : {}), stores: fit ?? load.stores, fuel: load.fuel, chaff: load.chaff }
}

// LobbyMatch is the create page's choices.
interface LobbyMatch {
  mode: 'furball' | 'joust' | 'teams'
  tod: 'day' | 'night'
  clouds: string
  duel: MissionConfig['duel'] // the engagement (#359), which sets the weapons and the start
  cheats: Record<string, boolean> // invulnerable (humans only), ammunition, fuel
  ground: boolean // air-to-ground open (ground.ts)
  tankers?: boolean // a tanker behind each side, or one for everyone (tanker.ts); a joust has none
  aircraft?: string[] // the aircraft switched on (aircraft.ts), or none for every released one
  bots: Record<string, number> // server-flown aircraft per skill level; a teams match's red side
  blue: Record<string, number> // a teams match's blue side
  flies?: { red: string; blue: string } // the aircraft each side's bots fly (#364), red's an open match's; one the match does not allow, or none, is a mix of those it does
}

// lobby_fight is the fight a join's loadout page arms for: the match's own
// parameters and mode, whose engagement decides the loadout it keeps
// (config.ts fight_of) and the dispenser split a preset leaves to it (#221).
export function lobby_fight(pending: LobbyPending): { parameters: Record<string, unknown>; mode: string } {
  return { parameters: pending.parameters ?? {}, mode: pending.mode ?? '' }
}

// lobby_rules is the parameters a created match carries: what its engagement
// sets (config.ts engaged) and its creator's other choices, a teams match's
// bots by side, each with the aircraft it flies where one is chosen. No fuel (#221): every player, the creator included, brings
// their own load in the join request, and the parameter survives on the
// server as the default for bots and for clients that send none. The match
// carries the air-to-ground and refuelling rules only when a developer turned them on. It lists
// its aircraft only where they are not every released one, which is what a
// match without a list allows, and one not released only for a developer.
export function lobby_rules(match: LobbyMatch, open: LobbyOpen): Record<string, unknown> {
  const { mode, tod, clouds, duel, cheats, ground, tankers, bots, blue, flies } = match
  const rules = engaged(mode, duel)
  const names = (aircraft?: string[]) => allowed({ ...rules, aircraft }).map((a) => a.kind)
  const aircraft = names(match.aircraft?.filter((kind) => open.aircraft || !closed({ aircraft: [kind] })))
  const side = (counts: Record<string, number>, kind?: string) => (kind && aircraft.includes(kind) ? { ...counts, aircraft: kind } : counts)
  return {
    tod,
    clouds,
    ...rules,
    bots: mode === 'teams' ? { red: side(bots, flies?.red), blue: side(blue, flies?.blue) } : side(bots, flies?.red),
    cheats,
    ...(ground && open.ground ? { ground: true } : {}),
    ...(tankers && open.tankers && mode !== 'joust' ? { refuelling: true } : {}),
    ...(String(aircraft) !== String(names()) ? { aircraft } : {}),
  }
}

// LobbyCreating is the create page and its one create.
interface LobbyCreating {
  making: boolean // the page is open
  busy: boolean // a create is out
  fault: unknown // the last create's failure, null with none: shown beside Create and fly, and beside Create match once the page is left
}

export const LOBBY_CREATING: LobbyCreating = { making: false, busy: false, fault: null }

type LobbyCreatingEvent =
  | { kind: 'open' } // Create match
  | { kind: 'close' } // the page's way back
  | { kind: 'attempt' } // a create goes out
  | { kind: 'made' } // and comes back a match
  | { kind: 'failed'; error: unknown } // or a failure

// lobby_creating steps it. An attempt clears the last failure and a failure
// sets it; nothing else touches it, so it outlives the page. The page is left
// only once its create is back: one in flight keeps it open (#569).
export function lobby_creating(state: LobbyCreating, event: LobbyCreatingEvent): LobbyCreating {
  switch (event.kind) {
    case 'open':
      return state.making ? state : { ...state, making: true }
    case 'close':
      return state.busy || !state.making ? state : { ...state, making: false }
    case 'attempt':
      return { ...state, busy: true, fault: null }
    case 'made':
      return { ...state, busy: false }
    case 'failed':
      return { ...state, busy: false, fault: event.error }
  }
}

// LobbySay is the chat box as lobby_say drives it.
interface LobbySay {
  read(): string // the line as the box holds it now
  clear(): void // empty the box
  send(words: string): Promise<void> // hand the server the line
  sending(out: boolean): void // a send went out, or came back
  sent(): void | Promise<void> // the server has the line: read the room again
  failed(error: unknown): void // it has not
}

// lobby_say sends the chat box's line. gate is the send that is out: Send and
// Enter wait for it, so one line cannot go twice. The box is cleared only
// once the server has the line, so a send that failed leaves it to send again
// - unless the player has typed on meanwhile. Send is free again as soon as
// the server has the line, and the room is read again behind it, not waited
// on: a read that fails is no failed send, and the poll tells the room's
// watchers of its own failure (lobby_watch), as it does every poll's.
export async function lobby_say(gate: { current: boolean }, say: LobbySay): Promise<void> {
  const words = say.read().trim()
  if (!words || gate.current) return
  gate.current = true
  say.sending(true)
  let delivered = false
  try {
    await say.send(words)
    delivered = true
    if (say.read().trim() === words) say.clear()
  } catch (e) {
    say.failed(e)
  } finally {
    gate.current = false
    say.sending(false)
  }
  if (delivered) void (async () => say.sent())().catch(() => {})
}

// ---------------------------------------------------------------- connection

export interface RemotePose {
  position: [number, number, number]
  direction: [number, number, number]
  attitude: [number, number, number, number]
  speed: number
  name: string
  alive: boolean
  jamming: boolean // the jammer is radiating (#31)
  burn: [number, number]
  leak: number
  pilot: boolean
  loss: number
  spent: number // cumulative rounds this aircraft has fired this life (#163)
  kills: number
  deaths: number
  gear: boolean
  hook: boolean
  speedbrake: number
  power: number // his engines' achieved dry power, 0..1
  reheat: number
  fire: boolean
  burning: boolean
  aoa: number // degrees, whole (#164) — wire-quantised, the ownship's own channel is exact
  g: number // load factor, tenths (#164)
  beta: number // sideslip, degrees, whole, positive with the flow from the right — against the air, which the ground track cannot give
  parachute: boolean // his aircraft's own, or its braking one, is out
  wire: number // the arresting wire his hook holds, counted from 1 as the ship's wires are; 0 on none
  bays?: number // a bit for each weapon bay called for, in his aircraft's order (bays.ts)
  probe?: boolean // his refuelling probe is out, or his receptacle's door open
}

interface Snapshot {
  at: number // performance.now() at arrival
  tick: number
  acknowledged: number
  core: Float64Array | null // the recipient's own encoded flight state
}

// One decoded pose record with its arrival time — the per-slot rings
// these build replace per-snapshot player maps (#81): each slot updates at its
// own rate (nearest players every poses datagram, the far tail round-robin),
// so interpolation must bracket within the slot's own sample history.
interface TimedPose {
  at: number
  tick: number
  pose: RemotePose
}

export interface InputSample {
  pitch: number
  roll: number
  yaw: number
  throttle: number
  speedbrake: number
  reheat: number
  brake: boolean
  bypass: boolean // the ANTI SKID switch OFF (#114): a server that predates it reads nothing, and a sample without it keeps anti-skid on
  retract: boolean // the LAUNCH BAR switch at RETRACT (#127), sent on the wheels alone, where the crew could hook the jet up: a server that predates it reads nothing, and a sample without it keeps the crew's hook-up
  emergency: boolean // the gear handle turned and pulled: the emergency gear extension (#128)
  mechanical: boolean // MECH ON (#116): false in a match, where the server models no electrical failure and ignores it (#30); a server that predates that would take it
  spin: boolean // the spin recovery switch at RCVY (#141): the flight computers engage the spin mode at 120 kt; a server that predates it reads nothing, and a sample without it keeps NORM
  uncooled: boolean // the IR COOL switch at OFF (#141): the heater's seeker has nothing, and a round leaves unguided; a sample without it keeps the seeker cooled
  wing: number // the EXT TANKS switches (#18): -1 STOP, 0 NORM, +1 ORIDE; a sample without them keeps the normal transfer
  centre: number
  idle?: boolean // a helicopter's twist grip at idle; a sample without it governs
  steering: number // nosewheel steering (#36): -1 off, 0 LOW, +1 HI; a sample without it keeps LOW
  trim: number // the trim switch held: pitch, + nose up
  lean: number // and roll, + right wing down
  reset: boolean // the trim reset, an edge
  flap: number // the flap switch: 0 AUTO, 1 HALF, 2 FULL
  unlocked: boolean // the wing fold handle out of LOCK: the server fairs the ailerons; a server that predates it reads nothing, and a sample without it keeps them
  gear: boolean
  hook: boolean
  probe: boolean // the refuelling probe out
  eject: boolean // the ejection handle, an edge
  override: boolean
  dump: boolean
  port: boolean // per-engine fuel OFF, engine 0
  starboard: boolean
  fire: boolean
  flare: boolean
  chaff: boolean // the dispense switch forward (#31): chaff singles, an edge like the flare's; a sample without it drops none
  missile: boolean
  radar: boolean // the AIM-120's own trigger (#27): its own magazine, its own edge
  visual: boolean // that trigger edge is a VISUAL shot (#155); a server that predates it refuses the shot without a lock
  track: number // the slot that trigger edge's TWS shot names, the L&S with no STT (#270); -1 for none. A server that predates it refuses the shot without a lock
  jammer: boolean // the jammer's ARMED state (#31): a level — the server judges when it radiates
  bays?: number // the weapon bay doors' switch: 1 holds them open, -1 keeps them shut, 0 leaves them to the rounds
  solo: boolean // this flare edge releases the flare alone - BYPASS, or a programme step without chaff (#107); a server that predates it drops a chaff bundle too
  extinguish: boolean // the FIRE EXTGH pushbutton, an edge: the bottle into the secured engine's bay
  crank: boolean // a propeller's starter held: a jet's own is its client's affair, and the server turns none
  parachute: boolean // the braking parachute's handle, held out while it is wanted
  mixture: number // a piston engine's mixture lever, 0 full rich to 1 cut off
  straight?: boolean // the player's setting that a propeller only pulls; a sample without it has all its effects
  onspeed: boolean // the pitch trim alone back to on-speed, an edge; a server that predates it leaves the trim where it was
  automatic: boolean // the automatic throttle engaged: the Rafale's law then holds the path
  reverted: boolean // mission computer 1 lost: false in a match, where the server models no such failure and ignores it (#30) - it dropped the limiter's weight schedule and the stores' roll limit for free
  held: number // wing fuel held at INHIBIT, kg; a server that predates it burns the wings' fuel with the rest
  status: Report // this aircraft's identification and link status, relayed to the session, and whether its jammer set is deaf, which is not (mids.ts): a server that predates it reads nothing
  seeker: [number, number] | null // the 9M seeker's line while the helmet slaves it (helmet.ts pack: world azimuth and elevation, hundredths of a degree), else null; a server that predates it searches the nose cone
  watched: number // the number of the AIM-120 the weapon view rides, its dart's low 16 bits, which the server keeps among the six darts it sends (#285); -1 for none
  release?: Release // the bombs this sample lets go (#36): the server releases them at its tick; a server that predates it reads nothing
  // The point the jet is holding its laser spot on, in the theatre's frame,
  // which its own laser weapons already in the air fly to (world air.go lased).
  // Left off where nothing is lasing, and that is how the spot goes out: there
  // is no word for the lasing having stopped, since one that went missing would
  // leave a weapon flying to a spot nobody holds. A server that predates it
  // reads nothing, so a Paveway of its falls as it is aimed.
  // The fourth word is the laser code the pod is set to, which pairs the spot with the weapons allowed to take it: this
  // pilot's own, and any wingman's on the same code. A server that predates the code reads the first three and takes the
  // pre-flight's own code for it (world battle.Code).
  lasing?: [number, number, number, number]
  // How many fixed 1/60 steps the core integrated this sample for (#176). The
  // client has always recorded it against the mark ring; sending it lets the
  // server apply the sample for the same number of ticks, so the state the
  // snapshot acknowledges is the state the prediction actually reached. A
  // frame that produced two steps, or none, was the whole divergence.
  steps: number
}

// Release is a bomb release (#36): the weapon, the stations whose bombs leave,
// one named again for each it lets go, and the delivery program's fuzing and
// drag by the names delivery.ts gives them (world air stores.go dropping).
interface Release {
  store: string
  stations: number[]
  mechanical: string
  electronic: string
  drag: string
}

export interface Welcome {
  slot: number
  name: string
  tick: number
  rate: { tick: number; snapshot: number }
  seed: number
  parameters?: Record<string, unknown>
  spawn: {
    state?: SpawnState
    model?: number
    aircraft?: string // what the server gave us to fly
    refused?: string // the aircraft asked for, where the match does not allow it
    waiting?: boolean
    mode?: string
    team?: string
    score?: Record<string, number>
    map?: { name: string; hash: string } // the match's map, served at <lobby>/maps/<name> (#28)
    ships?: { layout: string; developer: boolean; hash: string; groups: Voyage[] } // the ships at sea: which of the fleet's layouts sails, whether with the ships not yet opened to everyone, the hash of the files they are read from, and each group's track
    tankers?: { slot: number; team: string; track: number[][]; report: number[]; fuel: number }[] // the match's tankers as they stand (world refuel.go refuellers); their tanker events follow
    wind?: [number, number, number] // the match's wind at the 10 m reference, the way the air moves (x east, z south); a server that predates it flies still air
    roster?: { slot: number; name: string; team: string; aircraft?: string; stores: Record<string, { fixture: string; stores: string[] }> | null }[] // every aircraft flying as we joined (Net.roster); later ones arrive as roster events
  }
  players: { slot: number; name: string; identity: string }[]
}

interface SpawnState {
  position: [number, number, number]
  direction: [number, number, number]
  attitude: [number, number, number, number]
  speed: number
  core?: Uint8Array
}

export interface Handlers {
  event?: (event: Record<string, unknown>) => void
  end?: (reason: string, results: unknown) => void
  close?: (reason: string) => void
}

const DELAY = 100 // remote interpolation delay, ms
const SHATTER_HOLD = 120 // ticks past the newest snapshot a shattered wreck's number may be kept from coming back

export class Net {
  slot = -1
  welcome: Welcome | null = null
  geometry: Record<string, unknown> | null = null // the map's collision geometry as the server serves it, the prediction core's world; sea-only when the server names no map or the fetch fails
  private transport: WebTransport
  private handlers: Handlers
  private writer: WritableStreamDefaultWriter<Uint8Array> | null = null
  private datagrams: WritableStreamDefaultWriter<Uint8Array> | null = null
  private snapshots: Snapshot[] = []
  private rings = new Map<number, TimedPose[]>() // per-slot pose history (#81)
  private clock = NaN // EMA of (local seconds - server tick seconds): the jitter-filtered clock the pose timeline runs on
  private glide = new Map<
    number,
    {
      x: number
      y: number
      z: number
      ox: number
      oy: number
      oz: number
      at: number
    }
  >() // per-slot discontinuity smoothing: raw stream memory + decaying offset
  names = new Map<number, string>() // slot -> callsign (welcome + roster events)
  teams = new Map<number, string>() // slot -> side ('red'/'blue'; teams mode roster events)
  kinds = new Map<number, string>() // slot -> the aircraft it flies (aircraft.ts), as the roster names it
  registrations = new Map<number, string>() // slot -> the registration on its aircraft (registration.ts), as the roster gives it
  statuses = new Map<number, Status>() // slot -> its IFF and Link 16 status (status events); a slot with none is taken as STANDING
  racks = new Map<
    number,
    Record<string, { fixture: string; stores: string[] }>
  >() // slot -> granted loadout (#17, roster events) — how remotes render each other's stores
  racksRevision = 0 // bumped on every roster stores update (#18) — the engine re-applies remote loadouts when it moves, so a mid-flight jettison shows
  score: Record<string, number> = {} // teams mode running score (welcome + kill events)
  darts: Dart[] = [] // the recipient's nearest server missiles, from the poses datagram — the engine renders every dart another player fired
  dartsAt = 0 // when the dart set was true (performance.now()), a usual journey later, for dead reckoning
  wrecks: Wreck[] = [] // the match's pilotless wrecks, from the newest snapshot (#185), in the server's world frame
  wrecksTick = -Infinity // the tick that snapshot holds them at: each is carried on along its velocity from tick / 60, the time render() keeps
  private shattered = new Map<number, number>() // wreck number -> the tick a ram broke it up at, until a snapshot past that tick arrives
  emitters = new Map<number, { mode: number; target: number; guiding: boolean }>() // slot -> radar emitter state from the pose records (#30): 0 silent / 1 search / 2 STT with the locked slot, and whether that STT is guiding a round of his in flight at its target (#241) — the RWR's feed (#28)
  private tallies = new Map<number, { kills: number; deaths: number }>() // counted from kill events
  private corrected = 0 // highest acknowledged sequence already reconciled
  cored = false // the server has sent at least one own-state core
  private sequence = 0
  private batch: Queued[] = []
  private last = 0 // last input send, performance.now()
  private closed = false

  constructor(transport: WebTransport, handlers: Handlers) {
    this.transport = transport
    this.handlers = handlers
  }

  // input queues one control sample and sends it with the previous two
  // batched in for loss tolerance. It returns the sequence the sample was
  // assigned, or 0 when rate-limited: sends are capped at the server's tick
  // rate, 60 a second.
  input(sample: InputSample): number {
    const now = performance.now()
    if (now - this.last < 1000 / 60 - 1) return 0
    this.last = now
    this.sequence++
    queue(this.batch, sample, this.sequence)
    this.send(this.datagrams, datagram(this.batch, room(this.transport.datagrams.maxDatagramSize)))
    return this.sequence
  }

  // send writes to the connection without waiting. A write fails only once the
  // connection has gone, and reports it by rejecting, which nobody awaits: the
  // rejection is dropped here, and the reader notices the loss. Nothing is
  // written once the connection has closed, apart from leave's goodbye.
  private send(
    writer: WritableStreamDefaultWriter<Uint8Array> | null,
    bytes: Uint8Array,
    leaving = false
  ) {
    if (this.closed && !leaving) return
    writer?.write(bytes).catch(() => {})
  }

  // soften absorbs position discontinuities (interest-set entry after a long
  // dead-reckon, late samples on a turning jet): any step between the raw
  // stream and its velocity-extrapolated expectation folds into an offset that
  // bleeds out over ~⅓ s.
  private soften(slot: number, pose: RemotePose): RemotePose {
    const now = performance.now()
    const memo = this.glide.get(slot)
    const [x, y, z] = pose.position
    if (!memo) {
      this.glide.set(slot, { x, y, z, ox: 0, oy: 0, oz: 0, at: now })
      return pose
    }
    const dt = Math.min(0.25, (now - memo.at) / 1000)
    const fade = Math.exp(-3.5 * dt)
    let ox = memo.ox * fade
    let oy = memo.oy * fade
    let oz = memo.oz * fade
    const reach = pose.speed * dt
    const jx = memo.x + pose.direction[0] * reach - x
    const jy = memo.y + pose.direction[1] * reach - y
    const jz = memo.z + pose.direction[2] * reach - z
    const step = Math.hypot(jx, jy, jz)
    if (step > 1.2 && step < 60) {
      ox += jx
      oy += jy
      oz += jz
    } // beyond 60 m it's a respawn/teleport: snap honestly
    const cap = Math.hypot(ox, oy, oz)
    if (cap > 40) {
      ox *= 40 / cap
      oy *= 40 / cap
      oz *= 40 / cap
    }
    this.glide.set(slot, { x, y, z, ox, oy, oz, at: now })
    return {
      ...pose,
      position: [x + ox, y + oy, z + oz],
    }
  }

  remote(slot: number): RemotePose | null {
    // Interpolate within the slot's OWN sample ring (#81): the nearest players
    // refresh every poses datagram, the far tail a few times a second — each
    // slot brackets the render time in its own history, whatever its rate.
    const ring = this.rings.get(slot)
    if (!ring || !ring.length || !Number.isFinite(this.clock)) return null
    // The pose timeline runs on SERVER TICK TIME through the smoothed clock:
    // bracketing by arrival time made every datagram's jitter a position wobble.
    const target = performance.now() / 1000 - this.clock - DELAY / 1000
    const when = (s: TimedPose) => s.tick / 60
    let after = ring.length - 1
    while (after > 0 && when(ring[after - 1]) >= target) after--
    const b = ring[after]
    const a = after > 0 ? ring[after - 1] : b
    const pb = b.pose
    const pa = a.pose
    // Beyond the newest sample (the far tail refreshes round-robin at a few
    // Hz), DEAD-RECKON along the last velocity instead of freezing: without
    // this every far update was a visible position snap.
    if (target > when(b) + 0.001) {
      const ahead = Math.min(1.2, target - when(b))
      const reach = pb.speed * ahead
      return local(
        this.soften(slot, {
          ...pb,
          position: [
            pb.position[0] + pb.direction[0] * reach,
            pb.position[1] + pb.direction[1] * reach,
            pb.position[2] + pb.direction[2] * reach,
          ],
        })
      )
    }
    const span = when(b) - when(a)
    const t =
      span > 0.001 ? Math.min(1, Math.max(0, (target - when(a)) / span)) : 1
    const lerp = (from: number, to: number) => from + (to - from) * t
    return local(
      this.soften(slot, {
        ...pb,
        position: [
          lerp(pa.position[0], pb.position[0]),
          lerp(pa.position[1], pb.position[1]),
          lerp(pa.position[2], pb.position[2]),
        ],
        direction: blend(pa.direction, pb.direction, t),
        attitude: slerp(pa.attitude, pb.attitude, t),
        speed: lerp(pa.speed, pb.speed),
      })
    )
  }

  // render is the session time remote() draws the jets at: the smoothed
  // server clock, DELAY behind.
  render(): number {
    return performance.now() / 1000 - this.clock - DELAY / 1000
  }

  // correction returns the newest unconsumed own-state authority for
  // prediction reconciliation, or null when there is nothing new.
  correction(): { sequence: number; core: Float64Array } | null {
    const newest = this.snapshots[this.snapshots.length - 1]
    if (!newest || !newest.core || newest.acknowledged <= this.corrected)
      return null
    this.corrected = newest.acknowledged
    return { sequence: newest.acknowledged, core: core(newest.core) }
  }

  // time returns the shared session clock in seconds - the server tick
  // extrapolated by wall time since the newest snapshot. World-anchored visuals
  // (cloud drift) must run on this; a local mission clock puts each player's
  // cloud field somewhere else.
  time(): number {
    const newest = this.snapshots[this.snapshots.length - 1]
    if (!newest) return 0
    return (
      newest.tick / (this.welcome?.rate?.tick || 60) +
      (performance.now() - newest.at) / 1000
    )
  }

  // slots lists the remote slots with a reasonably fresh pose — the far tail
  // refreshes round-robin, so anything seen within the last two seconds is
  // live; older rings belong to players who left (the wire stops mentioning
  // them) and their jets vanish.
  slots(): number[] {
    const now = performance.now()
    const live: number[] = []
    for (const [slot, ring] of this.rings) {
      if (slot === this.slot) continue
      if (ring.length && now - ring[ring.length - 1].at < 2000) live.push(slot)
    }
    return live
  }

  // own is the player's OWN latest pose, the server's authoritative state for
  // our aircraft: sent first in every poses datagram and skipped by slots().
  // Newest sample, not interpolated: it feeds annunciation and trails (engine
  // fires, fuel fire, leak), not a rendered position. Null before the first,
  // and before a slot is held (-1 names no ring).
  own(): RemotePose | null {
    const ring = this.rings.get(this.slot)
    return ring?.length ? local(ring[ring.length - 1].pose) : null
  }

  // chat sends one match-chat line (#84); the server sanitizes, scopes, and
  // echoes it back as a chat event — the echo is the delivery confirmation.
  chat(text: string, scope: string) {
    this.send(this.writer, frame(cbor_encode({ kind: 'chat', text, scope })))
  }

  // roster takes one aircraft's entry: its callsign, its side, its type and its
  // granted loadout. The welcome carries every aircraft flying when we joined; after
  // it, a roster event tells of one at a time, a newcomer or a regrant.
  roster(entry: Record<string, unknown>) {
    if (!validSlot(entry.slot)) return
    const slot = entry.slot as number
    this.names.set(slot, spoken(entry.name, SPOKEN.name)) // names arrive out of the hot path (#81)
    const team = spoken(entry.team, SPOKEN.team)
    if (team) this.teams.set(slot, team)
    this.registrations.set(slot, registered(entry.registration))
    const kind = spoken(entry.aircraft, SPOKEN.aircraft)
    if (kind && kind !== this.kinds.get(slot)) {
      this.kinds.set(slot, kind)
      this.racksRevision++ // a jet already drawn is drawn again as what it is
    }
    if (entry.stores && typeof entry.stores === 'object') {
      this.racks.set(
        slot,
        entry.stores as Record<string, { fixture: string; stores: string[] }>
      )
      this.racksRevision++
    }
  }

  // forget drops every record of a slot whose pilot has left: his last pose,
  // alive or lost, would otherwise be drawn until it aged out, his last Link 16
  // status would go on donating his tracks to his side, and his tally would
  // pass to the next pilot seated in the slot. Every per-slot map is cleared
  // here, so one added later is cleared with the rest.
  private forget(slot: number) {
    this.rings.delete(slot)
    this.glide.delete(slot)
    this.emitters.delete(slot)
    this.statuses.delete(slot)
    this.teams.delete(slot)
    this.kinds.delete(slot)
    this.registrations.delete(slot)
    this.names.delete(slot)
    this.racks.delete(slot)
    this.tallies.delete(slot)
  }

  // jettison reports a stores departure (#18): station numbers with 'stores'
  // or 'rack' semantics. The server validates (removal only, never the tips),
  // updates the granted loadout, and re-emits the roster — every client's
  // rendering of this jet follows from that one authoritative event.
  jettison(stations: { station: number; what: string }[]) {
    this.send(this.writer, frame(cbor_encode({ kind: 'jettison', stations })))
  }

  // radar reports the own emitter state (#30) on change: 0 silent, 1 search,
  // 2 STT with the locked slot (-1 none), numbered so the unlock the server
  // sends when it breaks a lock can name the report it judged. The server
  // validates and stamps it into everyone's pose records — what their RWR
  // reacts to (#28).
  radar(mode: number, target: number, sequence: number) {
    this.send(this.writer, frame(cbor_encode({ kind: 'radar', mode, target, sequence })))
  }

  leave() {
    this.closed = true
    this.send(this.writer, frame(cbor_encode({ kind: 'leave' })), true)
    try {
      this.transport.close()
    } catch {
      /* already gone */
    }
  }

  // start runs the reader pumps after a successful handshake.
  start(
    writer: WritableStreamDefaultWriter<Uint8Array>,
    messages: AsyncGenerator<Uint8Array>
  ) {
    this.writer = writer
    this.datagrams = this.transport.datagrams.writable.getWriter()
    void this.control(messages)
    void this.receive()
    this.transport.closed
      .catch(() => undefined)
      .then(() => {
        if (!this.closed) {
          this.closed = true
          this.handlers.close?.('gone')
        }
      })
  }

  private handle(message: Record<string, unknown>) {
    switch (message.kind) {
      case 'poses': {
        // The interest-managed pose datagram (#81): fixed POSE_RECORD-byte
        // records — self first, then the nearest remotes, then the rotating
        // far tail. Byte 34 is the emitter state (#30), bytes 35-36 the gun
        // expenditure (#163), 37-38 his alpha and g (#164), and 39 the wire his
        // hook holds in three bits and his weapon bays in the next four. The protocol
        // check at the join gates the WIRE VERSION, not the stride, so this
        // parse trusts POSE_RECORD to match the server's own constant.
        const blob = message.blob as Uint8Array | undefined
        if (!(blob instanceof Uint8Array)) break
        const at = performance.now()
        const tick = Number(message.tick)
        if (!Number.isFinite(tick)) break // a non-finite tick would poison the interpolation clock
        // Smooth the local-to-server clock offset: interpolating on ARRIVAL
        // times fed every network jitter wobble straight into aircraft motion.
        const offset = at / 1000 - tick / 60
        if (
          !Number.isFinite(this.clock) ||
          Math.abs(offset - this.clock) > 0.25
        )
          this.clock = offset
        else this.clock += (offset - this.clock) * 0.08
        // Every position in the datagram is an offset from its origin, the
        // recipient's own jet in the world frame, sent at full precision.
        const origin = vector3(message.origin) ?? [0, 0, 0]
        const view = new DataView(blob.buffer, blob.byteOffset)
        for (
          let base = 0;
          base + POSE_RECORD <= blob.byteLength;
          base += POSE_RECORD
        ) {
          const slot = view.getUint8(base)
          const flags = view.getUint8(base + 26)
          const tally = this.tallies.get(slot)
          const pose: RemotePose = {
            position: [
              origin[0] + view.getFloat32(base + 1, true),
              origin[1] + view.getFloat32(base + 5, true),
              origin[2] + view.getFloat32(base + 9, true),
            ],
            attitude: [
              view.getInt16(base + 13, true) / 32767,
              view.getInt16(base + 15, true) / 32767,
              view.getInt16(base + 17, true) / 32767,
              view.getInt16(base + 19, true) / 32767,
            ],
            direction: unit([
              view.getInt8(base + 21) / 127,
              view.getInt8(base + 22) / 127,
              view.getInt8(base + 23) / 127,
            ]),
            speed: view.getUint16(base + 24, true) / 10,
            name: this.names.get(slot) ?? '',
            alive: !!(flags & 1),
            gear: !!(flags & 2),
            hook: !!(flags & 4),
            fire: !!(flags & 8),
            pilot: !!(flags & 16),
            jamming: !!(flags & 64), // the jammer is radiating (#31): victims strobe and break locks on this
            burning: !!(flags & 32),
            power: Math.min(1, view.getUint8(base + 27) / 127), // dry power to 127, and reheat above it
            reheat: Math.max(0, view.getUint8(base + 27) - 127) / 128,
            speedbrake: (view.getUint8(base + 28) & 127) / 127,
            probe: !!(view.getUint8(base + 28) & 128), // his refuelling probe is out, or his receptacle's door open
            burn: [
              (view.getUint8(base + 29) >> 4) / 15, // both engine fires share byte 29 in fifteenths, rounded up by the server so a small fire still reads as one
              (view.getUint8(base + 29) & 15) / 15,
            ],
            leak: view.getUint8(base + 31) / 10,
            loss: view.getUint16(base + 32, true),
            spent: view.getUint16(base + 35, true), // cumulative rounds fired this life (#163): the steps are the bursts
            aoa: view.getInt8(base + 37), // #164: alpha in whole degrees, saturating
            g: view.getInt8(base + 38) / 10, // #164: the g meter at a tenth
            beta: view.getInt8(base + 30), // sideslip in whole degrees
            wire: view.getUint8(base + 39) & 7, // the wire his hook holds, from 1; 0 on none
            parachute: view.getUint8(base + 39) >= 128, // his aircraft's own, or its braking one, is out
            bays: (view.getUint8(base + 39) >> 3) & 15, // a bit for each weapon bay called for, in his aircraft's order (bays.ts)
            kills: tally?.kills ?? 0,
            deaths: tally?.deaths ?? 0,
          }
          // The position floats are the only non-finite-capable field (a
          // hostile server can encode NaN/Inf in the Float32s); drop the
          // record rather than feed NaN into Three.js. Attitude/direction/speed are int-derived and finite.
          if (!pose.position.every(Number.isFinite)) continue
          // Byte 34 is the radar: with the high bit set, STT locked on the slot
          // in the low seven bits, a server bot's included; clear, the mode
          // alone (0 silent, 1 search, 2 STT holding nothing).
          // The flags' high bit (#241): his STT is guiding a radar round of his
          // in flight at the slot it holds, what the RWR flashes for.
          const emitter = view.getUint8(base + 34)
          this.emitters.set(slot, {
            mode: emitter & 0x80 ? 2 : emitter & 3,
            target: emitter & 0x80 ? emitter & 0x7f : -1,
            guiding: !!(emitter & 0x80) && !!(flags & 128),
          })
          let ring = this.rings.get(slot)
          if (!ring) {
            ring = []
            this.rings.set(slot, ring)
          }
          ring.push({ at, tick, pose })
          if (ring.length > 20) ring.shift()
        }
        // The missile block: DART_STRIDE-byte darts (position, velocity,
        // shooter, the motor's burn, the round's number), the recipient's
        // nearest server missiles, capped at 6.
        // The stride must match the server's snapshot assembly; parseDarts
        // drops non-finite floats the CBOR guard cannot see.
        const missiles = message.missiles as Uint8Array | undefined
        if (missiles instanceof Uint8Array) {
          this.darts = parseDarts(missiles).map((d) => ({
            ...d,
            position: [origin[0] + d.position[0], origin[1] + d.position[1], origin[2] + d.position[2]],
          }))
          // By the smoothed clock, as the jets are: counted from its arrival,
          // a set 30 ms late drew a round 15 m back until the next. Never
          // after it arrived, where a stalled frame has thrown the clock late.
          this.dartsAt = Math.min(at, (tick / 60 + this.clock) * 1000)
        }
        break
      }
      case 'snapshot': {
        const tick = Number(message.tick)
        if (!Number.isFinite(tick)) break
        // The wrecks (#185) ride every snapshot whole, at their offsets from
        // its anchor: a wreck missing from one is gone. An older snapshot
        // arriving late is not the newest word on them, and a server that
        // sends no wrecks has none.
        if (tick > this.wrecksTick) {
          const records = message.wrecks, anchor = vector3(message.anchor)
          const wrecks = records instanceof Uint8Array && anchor ? parseWrecks(records, anchor) : []
          // A wreck a ram broke up is gone from the tick the shatter came at;
          // a snapshot from before it, overtaken by the event, still holds it.
          for (const [number, at] of this.shattered) if (tick > at) this.shattered.delete(number)
          this.wrecks = this.shattered.size ? wrecks.filter((w) => !this.shattered.has(w.number)) : wrecks
          this.wrecksTick = tick
        }
        const core = wire_expand(message.core)
        if (core) this.cored = true
        this.snapshots.push({
          at: performance.now(),
          tick,
          acknowledged: Number.isFinite(Number(message.acknowledged))
            ? Number(message.acknowledged)
            : 0,
          core,
        })
        if (this.snapshots.length > 40) this.snapshots.shift()
        break
      }
      case 'event': {
        const event = message.event
        if (typeof event !== 'object' || event === null) break // an event must be an object before it reaches the engine handler
        const ev = event as Record<string, unknown>
        if (ev.kind === 'roster') this.roster(ev)
        if (ev.kind === 'status' && validSlot(ev.slot)) this.statuses.set(ev.slot as number, status_read(ev, MAX_SLOT))
        if (ev.kind === 'leave' && validSlot(ev.slot)) this.forget(ev.slot as number)
        if (ev.kind === 'shatter') {
          // A ram broke a wreck up (#185): it goes now, not at the next snapshot.
          // Bounded, as the server is untrusted: a wreck's number is one byte,
          // and no word of it holds for more than SHATTER_HOLD past the newest
          // snapshot, however far ahead the event says it came.
          const number = Number(ev.wreck), tick = Number(message.tick)
          if (Number.isInteger(number) && number > 0 && number <= 255) {
            this.shattered.set(number, Math.min(Number.isFinite(tick) ? tick : this.wrecksTick, this.wrecksTick + SHATTER_HOLD))
            this.wrecks = this.wrecks.filter((w) => w.number !== number)
          }
        }
        if (ev.kind === 'kill' && ev.score) this.score = finiteScore(ev.score)
        if (ev.kind === 'kill' && validSlot(ev.slot)) {
          // scores are counted, not shipped per snapshot (#81)
          const victim = ev.slot as number,
            killer = Number(ev.by)
          const down = this.tallies.get(victim) ?? { kills: 0, deaths: 0 }
          down.deaths++
          this.tallies.set(victim, down)
          if (validSlot(killer)) {
            const up = this.tallies.get(killer) ?? { kills: 0, deaths: 0 }
            up.kills++
            this.tallies.set(killer, up)
          }
        }
        if (ev.kind === 'join' || ev.kind === 'leave' || ev.kind === 'chat' || ev.kind === 'roster') ev.name = spoken(ev.name, SPOKEN.name) // the banners and the log name him from the event itself
        if (ev.kind === 'chat') ev.text = spoken(ev.text, SPOKEN.chat)
        this.handlers.event?.(ev)
        break
      }
      case 'end': {
        this.closed = true
        const results = fields(message.results)
        this.handlers.end?.(spoken(message.reason, SPOKEN.reason), results && { ...results, name: spoken(results.name, SPOKEN.name) })
        break
      }
    }
  }

  // fail tears the connection down with a reason: a framing/protocol violation
  // must not leave a silently-dead reader behind a frozen-looking match.
  private fail(reason: string) {
    if (!this.closed) {
      this.closed = true
      this.handlers.close?.(reason)
    }
    try {
      this.transport.close()
    } catch {
      /* already closing */
    }
  }

  private async control(messages: AsyncGenerator<Uint8Array>) {
    try {
      for await (const payload of messages) {
        const message = cbor_decode(payload)
        if (!isEnvelope(message)) throw new Error('envelope')
        this.handle(message)
      }
    } catch {
      // A framing violation, decode failure, or malformed envelope on the
      // control stream is fatal — the server is hostile or broken.
      this.fail('protocol')
      return
    }
    // The generator ended without throwing: the control stream closed cleanly,
    // and it is the reliable channel a live match needs, so its end ends the
    // session. fail() is idempotent, so a user-initiated leave (which sets
    // this.closed first) no-ops here.
    this.fail('closed')
  }

  private async receive() {
    let malformed = 0
    try {
      const reader =
        this.transport.datagrams.readable.getReader() as ReadableStreamDefaultReader<Uint8Array>
      for (;;) {
        const { value, done } = await reader.read()
        if (done) return
        if (!value) continue
        // A datagram is lossy by nature, so drop an ISOLATED malformed one
        // rather than kill the whole reader (which silently froze pose
        // updates). A burst means a hostile or broken server: terminate.
        try {
          const message = cbor_decode(value)
          if (!isEnvelope(message)) throw new Error('envelope')
          this.handle(message)
          malformed = 0
        } catch {
          if (++malformed > 8) {
            this.fail('protocol')
            return
          }
        }
      }
    } catch {
      /* reader gone; transport.closed fires the handler */
    }
  }
}

function slerp(
  a: [number, number, number, number],
  b: [number, number, number, number],
  t: number
): [number, number, number, number] {
  // Normalised lerp — adequate for 50 ms snapshot gaps.
  const dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]
  const sign = dot < 0 ? -1 : 1
  const out: [number, number, number, number] = [
    a[0] + (sign * b[0] - a[0]) * t,
    a[1] + (sign * b[1] - a[1]) * t,
    a[2] + (sign * b[2] - a[2]) * t,
    a[3] + (sign * b[3] - a[3]) * t,
  ]
  const length = Math.hypot(out[0], out[1], out[2], out[3]) || 1
  return [out[0] / length, out[1] / length, out[2] / length, out[3] / length]
}

// unit scales a direction to length one. The wire carries each component in
// an int8, so a decoded direction is up to half a percent long or short, and
// the engine multiplies it by his speed for his velocity.
function unit(v: [number, number, number]): [number, number, number] {
  const length = Math.hypot(v[0], v[1], v[2]) || 1
  return [v[0] / length, v[1] / length, v[2] / length]
}

// blend carries a direction between two snapshots as slerp carries the
// attitude, so his velocity belongs to the instant his position is drawn at.
function blend(
  a: [number, number, number],
  b: [number, number, number],
  t: number
): [number, number, number] {
  return unit([
    a[0] + (b[0] - a[0]) * t,
    a[1] + (b[1] - a[1]) * t,
    a[2] + (b[2] - a[2]) * t,
  ])
}

export function supported(): boolean {
  return typeof WebTransport !== 'undefined'
}

// connect dials the world server and completes the join handshake.
// CONNECT_DEADLINE bounds the transport open + stream, WELCOME_DEADLINE the
// wait for the first server frame - separate, so a server that never answers
// the join still fails promptly.
const CONNECT_DEADLINE = 10000
const WELCOME_DEADLINE = 10000

// deadline rejects if the operation has not settled in ms; the underlying work
// is torn down by the caller closing the transport.
function deadline<T>(work: Promise<T>, ms: number, label: string): Promise<T> {
  let timer: ReturnType<typeof setTimeout>
  const expiry = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error(label + ' timeout')), ms)
  })
  return Promise.race([work, expiry]).finally(() =>
    clearTimeout(timer)
  ) as Promise<T>
}

// connect dials a match and returns the Net once the welcome is in. An abort
// of the given signal - the engine stopping while the dial is under way -
// closes the transport and rejects at whichever step the handshake had
// reached, so a dial no one is waiting for leaves no connection joined.
export async function connect(join: Join, handlers: Handlers, signal?: AbortSignal): Promise<Net> {
  signal?.throwIfAborted()
  const options: WebTransportOptions = {}
  if (join.certificate?.hash) {
    const raw = atob(join.certificate.hash)
    const value = new Uint8Array(raw.length)
    for (let i = 0; i < raw.length; i++) value[i] = raw.charCodeAt(i)
    options.serverCertificateHashes = [{ algorithm: 'sha-256', value }]
  }
  const transport = new WebTransport(join.address, options)
  // close shuts the transport once, whichever of the abort and a failed step
  // gets there first.
  let shut = false
  const close = () => {
    if (shut) return
    shut = true
    try {
      transport.close()
    } catch {
      /* already closing */
    }
  }
  // An abort closes the transport at once, so anything still waiting on it -
  // the map's fetch, a step about to begin - is let go rather than holding the
  // connection open.
  let quit = () => {}
  const aborted = new Promise<never>((_, reject) => {
    quit = () => {
      close()
      reject(signal?.reason ?? new DOMException('aborted', 'AbortError'))
    }
    signal?.addEventListener('abort', quit, { once: true })
  })
  aborted.catch(() => {}) // raced at each step; an abort after the last is no one's error
  // step bounds one await of the handshake by its deadline and by the abort
  const step = <T>(work: Promise<T>, ms: number, label: string) => Promise.race([deadline(work, ms, label), aborted])
  try {
    await step(transport.ready, CONNECT_DEADLINE, 'connect')
    const stream = await step(
      transport.createBidirectionalStream(),
      CONNECT_DEADLINE,
      'stream'
    )
    const writer =
      stream.writable.getWriter() as WritableStreamDefaultWriter<Uint8Array>
    const reader =
      stream.readable.getReader() as ReadableStreamDefaultReader<Uint8Array>
    // The join is a step like the others: a server that never grants the
    // stream credit for it fails the dial at the deadline, and an abort lets
    // it go.
    await step(
      writer.write(
        frame(
          cbor_encode({
            kind: 'join',
            session: join.session,
            name: join.name,
            team: join.team ?? '',
            aircraft: join.aircraft ?? '',
            registration: join.registration ?? '',
            stores: request(join.stores, join.fuel, join.chaff), // the fuel and the dispenser split ride in the stores map (stores.ts request)
            protocol: PROTOCOL,
          })
        )
      ),
      CONNECT_DEADLINE,
      'join'
    )
    // The handshake and the established connection share ONE bounded frame
    // reader (the same size caps and chunk-queue apply to the welcome/refuse):
    // pull the first frame here, then hand the live iterator to the Net so the
    // control loop continues from exactly where the handshake left off.
    const messages = frames(reader, new Uint8Array(0))
    const opening = await step(messages.next(), WELCOME_DEADLINE, 'welcome')
    if (opening.done) throw new Error('closed')
    const first = cbor_decode(opening.value) as Record<string, unknown>
    if (first.kind === 'refuse')
      throw new Error(spoken(first.reason, SPOKEN.reason) || 'refused')
    if (first.kind !== 'welcome') throw new Error('protocol')
    // Validate the welcome before it becomes our identity: an out-of-range or
    // non-integer slot corrupts every slot-keyed map, and players must be a
    // real array before we iterate it.
    const slot = Number(first.slot)
    if (!validSlot(slot)) throw new Error('slot')
    const net = new Net(transport, handlers)
    net.welcome = first as unknown as Welcome
    net.slot = slot
    const players = Array.isArray(first.players) ? first.players : []
    for (const p of players) {
      if (typeof p !== 'object' || p === null) continue
      const record = p as { slot?: unknown; name?: unknown }
      if (validSlot(record.slot))
        net.names.set(record.slot as number, spoken(record.name, SPOKEN.name)) // players present before us; later joiners arrive via roster events
    }
    const spawn = first.spawn as
      { team?: unknown; score?: unknown; roster?: unknown } | undefined
    const team = spoken(spawn?.team, SPOKEN.team)
    if (team) net.teams.set(slot, team)
    if (spawn?.score) net.score = finiteScore(spawn.score)
    // Every aircraft flying as we joined, ourselves and the bots included:
    // the server tells the joiner alone, and everyone else only of us.
    const roster = spawn?.roster
    for (const entry of Array.isArray(roster) ? roster : []) {
      if (typeof entry === 'object' && entry !== null)
        net.roster(entry as Record<string, unknown>)
    }
    // The map the match flies against (#28): the server names it and serves
    // its geometry on the lobby, and the prediction core must fly the same
    // scenery the server collides us with. An older server names none, and a
    // failed fetch leaves the sea with a warning - prediction then differs
    // only at the scenery, where the server's verdict corrects it.
    net.geometry = { sea: 3 }
    const chart = (first.spawn as { map?: { name?: unknown } } | undefined)?.map
    if (chart && typeof chart.name === 'string') {
      try {
        const response = await fetch(join.server + '/maps/' + encodeURIComponent(chart.name), {
          mode: 'cors',
          signal: withTimeout(signal),
        })
        if (!response.ok) throw new Error('map ' + response.status)
        net.geometry = (await response.json()) as Record<string, unknown>
      } catch (error) {
        if (!signal?.aborted) console.warn('map geometry:', error)
      }
    }
    signal?.throwIfAborted() // the geometry's fetch ends with its own timeout or the abort; an abort is read once it is in
    net.start(writer, messages)
    return net
  } catch (error) {
    // Any failure before the Net takes ownership — timeout, refuse, protocol,
    // bad welcome — must close the partially-opened transport so nothing is
    // left dangling.
    close()
    throw error
  } finally {
    signal?.removeEventListener('abort', quit)
  }
}

// ---------------------------------------------------------------- flight log

const client = createAppClient({ appName: 'air' })

// record stores this player's own view of a finished match through their own
// authenticated app connection (fails silently for anonymous players).
export async function record(match: {
  world: string
  title: string
  session: string
  mode: string
  team: string
  started: number
  ended: number
  reason: string
  players: string
  kills: number
  deaths: number
  cheated: number
  grade: string // the last pass's LSO grade, '' when none was flown
  remarks: string // its write-up, in the LSO's shorthand
  wire: number // 1-4, 0 when it did not end in a wire
  passes: number // the sortie's passes that count (all but a foul deck's)
  traps: number // the traps among them
  points: number // the points of those that score, in tenths
  scored: number // how many score
  developer: number // 1 when flown in developer mode, else 0
  disabled: number // carriers the pilot put out of action
  carriers: number // carriers sunk
  destroyers: number // destroyers sunk
  hits: number // hits on ships that were neither
  parked: number // parked aircraft destroyed
}): Promise<void> {
  try {
    // keepalive: this row is written as the pilot LEAVES - often from a
    // pagehide or an unmount - and a plain request dies with the page. The
    // client sends a keepalive request itself rather than through the shell,
    // whose frame dies with the page too; the row is tiny.
    await authenticated()
    await client.post('-/match/record', match, { keepalive: true })
  } catch {
    /* anonymous or offline — history is best-effort */
  }
}

// MatchRow is one recorded match as match_list returns it (players is the
// participant count as a string; cheated and developer are 0/1).
export interface MatchRow {
  id: string // the row's own id: with started, where the next page begins
  world: string
  title: string // the server's name when the flight was flown, '' before it was recorded
  session: string
  recording: string // the match's own id once its recording is stored (recording_load fetches by it), '' when none is
  size: number
  mode: string
  team: string
  started: number
  ended: number
  reason: string
  players: string
  kills: number
  deaths: number
  cheated: number
  developer: number // flown with developer mode on (rows before schema 16 carry 0)
  grade: string // the last pass's LSO grade, '' when none was flown (rows before 2026-09-24 carry '')
  remarks: string // its write-up, in the LSO's shorthand
  wire: number // 1-4, 0 when it did not end in a wire
  disabled: number // what the pilot did to the ships, as record has it (rows before schema 20 carry 0)
  carriers: number
  destroyers: number
  hits: number
  parked: number // parked aircraft destroyed (rows before schema 21 carry 0)
}

// recording_store uploads a gzipped ACMI as multipart: the 1 MB non-multipart
// body cap would reject anything but the shortest sortie.
export async function recording_store(
  session: string,
  started: number,
  text: string
): Promise<boolean> {
  try {
    const gz = new Blob([text])
      .stream()
      .pipeThrough(new CompressionStream('gzip'))
    const body = new FormData()
    body.append('session', session)
    body.append('started', String(started))
    // The type matters: a typeless Blob arrives as a part the server's upload does not take as a file.
    const bytes = await new Response(gz).arrayBuffer()
    body.append(
      'recording',
      new Blob([bytes], { type: 'application/gzip' }),
      'flight.acmi.gz'
    )
    const res = (await client.post('-/recording/save', body)) as {
      data?: { saved?: boolean }
    }
    return !!(res?.data?.saved ?? (res as { saved?: boolean })?.saved)
  } catch {
    return false // best effort: the player can still save the in-memory copy
  }
}

// recording_load fetches a stored recording and inflates it back to ACMI text.
export async function recording_load(id: string): Promise<string | null> {
  try {
    await authenticated()
    const res = await client.request<Blob>({
      method: 'GET',
      url: '-/recording/fetch',
      params: { id },
      responseType: 'blob',
    })
    const stream = (res.data as Blob)
      .stream()
      .pipeThrough(new DecompressionStream('gzip'))
    return await new Response(stream).text()
  } catch {
    return null
  }
}

// feedback_check asks whether the Mochi users forum can take a post, before
// the player writes one: available, or the reason it cannot, worded.
export async function feedback_check(): Promise<{
  available: boolean
  message?: string
}> {
  await authenticated()
  const res = (await client.post('-/feedback/check', {})) as {
    data?: { available?: boolean; message?: string }
  }
  const body = res?.data ?? {}
  return { available: !!body.available, message: body.message }
}

// feedback_post posts the player's feedback to the forum and answers where the
// forum is, for "Go to forum". It throws with the server's own worded refusal.
export async function feedback_post(title: string, body: string): Promise<string> {
  await authenticated()
  const res = (await client.post('-/feedback/post', { title, body })) as {
    data?: { redirect?: string }
  }
  return res?.data?.redirect ?? ''
}

export interface MatchTotals {
  flights: number
  seconds: number
  kills: number
  deaths: number
  cheated: number
  passes: number // carrier passes that count toward the boarding rate
  traps: number
  points: number // in tenths, over the passes that score
  scored: number
  disabled: number
  carriers: number
  destroyers: number
  hits: number
  parked: number
}

// log reads one page of this player's flights, newest first: the first page,
// or the one after `after`, the last row already shown (#57). more says
// whether older flights remain. It throws on failure: swallowing it here
// rendered a 401 as the legitimate "No flights yet" empty state.
export async function log(after?: MatchRow): Promise<{
  matches: MatchRow[]
  more: boolean
  totals: MatchTotals | null
}> {
  await authenticated()
  const res = (await client.get('-/match/list', {
    params: after ? { before: String(after.started), id: after.id } : {},
  })) as {
    data?: { matches?: MatchRow[]; more?: boolean; totals?: MatchTotals }
    matches?: MatchRow[]
    more?: boolean
    totals?: MatchTotals
  }
  const body = res?.data ?? res
  return {
    matches: body?.matches ?? [],
    more: !!body?.more,
    totals: body?.totals ?? null,
  }
}
