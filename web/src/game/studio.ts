// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The studio the setup pages' pictures of aircraft are taken in: one WebGL renderer
// behind all of them, each aircraft stood in a scene of its own that is kept for
// the session. A renderer compiles its shaders and sends its textures to the
// graphics card before its first picture, which holds the page for most of a
// second, so the menu has the aircraft its settings name stood and drawn once
// ahead (rehearse), a step whenever the browser has a moment, and a page that
// opens draws at once. It is let go of when nobody holds it, as a flight starts,
// since its memory on the card would be taken from the game's.
import * as THREE from 'three'
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import fa18c_points from '../assets/fa18c.json'
import fa18c_model_url from '../assets/fa18c.glb?url'
import aim120c_points from '../assets/aim120c.json'
import aim120c_model_url from '../assets/aim120c.glb?url'
import aim9m_points from '../assets/aim9m.json'
import aim9m_model_url from '../assets/aim9m.glb?url'
import type { StationSlot } from '../lib/config'
import { developing } from '../lib/developer'
import { aim, outline, pivot, type Pivot, type View } from '../lib/orbit'
import { STANDARD } from './airframes'
import { available } from './ground'
import { built, needed, outfit, rounds, type Carriage, type Fittings, type Hardpoint, type Kind } from './hang'
import { pose, rig, stand, type Joint } from './joints'
import { later, model } from './library'
import { tinted } from './model'
import { ROWS, type Row } from './rows'
import { copy } from './skins'
import { normalize, ORDNANCE, setup } from './stores'

// SHAPE is a picture's width to its height, the same on every page, so that each
// aircraft is framed once.
export const SHAPE = 2.9

type Loadout = Record<string, StationSlot>

// Tools are what the studio works with, injectable so that it can be tested
// without a graphics card or a model.
export interface Tools {
  renderer: () => THREE.WebGLRenderer | null // null where WebGL is missing
  model: (url: string, renderer: THREE.WebGLRenderer, ahead: boolean) => Promise<GLTF>
  idle: (work: () => void) => void // when the browser has a moment
}
const TOOLS: Tools = {
  renderer: () => {
    try {
      return new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true })
    } catch {
      return null // no WebGL 2 (#55): the setup pages stand without their pictures; the menu banner explains
    }
  },
  model: (url, renderer, ahead) => model(url, renderer, undefined, ahead),
  idle: later,
}

// Each round's own mount (its points file's), where its model is built.
const MOUNTS: Fittings['mounts'] = {
  aim9m: (aim9m_points as unknown as { points: { mount: number[] } }).points.mount,
  aim120c: (aim120c_points as unknown as { points: { mount: number[] } }).points.mount,
  ...Object.fromEntries(Object.entries(built).map(([kind, made]) => [kind, made.points.points.mount])),
}
const ROUNDS: Partial<Record<Kind, string>> = { aim9m: aim9m_model_url, aim120c: aim120c_model_url, ...Object.fromEntries(Object.entries(built).map(([kind, made]) => [kind, made.url])) }

// FULLEST is the F/A-18C's maximal carriage envelope. The camera is framed
// against it, whatever is loaded, so the airframe never shifts or rescales as
// stations change.
const FULLEST = normalize({
  1: { fixture: 'rail', stores: ['9m'] },
  2: { fixture: 'twin', stores: ['120c', '120c'] },
  3: { fixture: 'twin', stores: ['120c', '120c'] },
  4: { fixture: 'rail', stores: ['120c'] },
  5: { fixture: 'pylon', stores: ['tank'] },
  6: { fixture: 'rail', stores: ['120c'] },
  7: { fixture: 'twin', stores: ['120c', '120c'] },
  8: { fixture: 'twin', stores: ['120c', '120c'] },
  9: { fixture: 'rail', stores: ['9m'] },
})

// Drawn is an aircraft that has a model here: its url, the store parts it
// carries and where each round hangs (its points file's), the loadout the camera
// is framed against, its joints where its weapon bays stand open to show what
// they hold, and the direction its points file has it pictured from.
interface Drawn {
  url: string
  fittings: Fittings
  fullest: Record<string, StationSlot>
  joints?: Record<string, Joint>
  preview?: View
}

// viewed is the direction an aircraft is pictured from: its points file's, or
// where that names none from behind and a little below, which keeps the
// centreline tank in sight, and further below where the bays stand open. With
// Development features on, &azimuth= and &elevation= try another.
export function viewed(aircraft: string): View {
  const { preview, joints } = DRAWN[aircraft]
  const view = preview ?? { azimuth: 0, elevation: joints ? -15 : -3 }
  if (!developing()) return view
  const search = new URLSearchParams(window.location.search)
  const tried = (name: keyof View) => {
    const degrees = parseFloat(search.get(name) ?? '')
    return Number.isFinite(degrees) ? degrees : view[name]
  }
  return { azimuth: tried('azimuth'), elevation: tried('elevation') }
}

// entered is an aircraft from its entry in the engine's table: null where its
// model is not built. The store parts are those its points file lists, or whose
// joints the stores show.
function entered(kind: string, row: Row | null): [string, Drawn][] {
  if (!row) return []
  const { points, joints, preview } = row.exterior.points as { points: { stores?: string[]; hardpoints: Record<string, Hardpoint>; carriage: Carriage['parts'] }; joints: Record<string, Joint>; preview?: View }
  const parts = points.stores ?? Object.keys(joints).filter((name) => joints[name].drive === 'stores')
  const fittings = { stores: parts, hardpoints: points.hardpoints, mounts: MOUNTS, carriage: { aircraft: kind, parts: points.carriage }, joints }
  return [[kind, { url: row.exterior.url, fittings, joints, preview, fullest: setup(kind).presets.fox3 }]]
}

const DRAWN: Record<string, Drawn> = {
  [STANDARD]: { url: fa18c_model_url, fittings: { ...(fa18c_points as unknown as { points: Omit<Fittings, 'mounts'> }).points, mounts: MOUNTS }, preview: (fa18c_points as { preview?: View }).preview, fullest: FULLEST },
  ...Object.fromEntries(Object.entries(ROWS).flatMap(([kind, row]) => entered(kind, row))),
}

// pictured reports whether an aircraft has a model here.
export const pictured = (aircraft: string): boolean => aircraft in DRAWN

// Stage is an aircraft stood in its own scene, and the loadout it wears there.
interface Stage {
  scene: THREE.Scene
  camera: THREE.PerspectiveCamera
  jet: THREE.Group
  about: Pivot
  worn: string
}
const airframes: Record<string, THREE.Group> = {}
const missiles: Partial<Record<Kind, THREE.Group>> = {}
const stages: Record<string, Stage> = {}

// Studio is the renderer in use and the aircraft made ready on it. urgent is
// whether a page waits for one: until then its steps wait for the browser.
interface Work {
  urgent: boolean
  done: Promise<boolean>
}
interface Studio {
  renderer: THREE.WebGLRenderer
  works: Map<string, Work>
  ready: Set<string>
  compiling: Set<Promise<unknown>>
}
let studio: Studio | null = null
let holders = 0

// opened is the studio, set up on the first call and again after the browser has
// taken its context away, which it does to the oldest of too many. A picture
// already on a page stays there, being the page's own.
function opened(tools: Tools): Studio | null {
  if (studio) return studio
  const renderer = tools.renderer()
  if (!renderer) return null
  renderer.setPixelRatio(1)
  const made: Studio = { renderer, works: new Map(), ready: new Set(), compiling: new Set() }
  renderer.domElement.addEventListener('webglcontextlost', () => {
    if (studio === made) studio = null
  })
  return (studio = made)
}

// hold keeps the studio until what it returns is called: by the menu while no
// flight runs, and by each picture. With the last one gone so is the renderer.
export function hold(): () => void {
  let held = true
  holders++
  return () => {
    if (!held) return
    held = false
    if (--holders > 0 || !studio) return
    const { renderer, compiling } = studio
    studio = null
    // dispose() does NOT hand the context back, and a page is allowed about
    // sixteen live ones before the browser force-loses the OLDEST, which once
    // the player is flying is the game's. forceContextLoss first, the order
    // three's own TextureUtils uses.
    renderer.forceContextLoss()
    // three asks after the programs it is compiling until each is done, and
    // cannot once it is disposed of; those of a lost context all say they are
    void Promise.allSettled(compiling).then(() => renderer.dispose())
  }
}

// carried is the kinds of round a loadout hangs that have a model, a pod's rockets
// with it.
function carried(stores: Record<string, StationSlot>, { fittings }: Drawn): Kind[] {
  const loadout = normalize(stores, fittings.carriage?.aircraft)
  const kinds = Object.entries(loadout).flatMap(([station, slot]) => rounds(Number(station), slot, fittings.carriage).flatMap((round) => needed(round.kind)))
  return [...new Set(kinds)].filter((kind) => ROUNDS[kind])
}

// fetch_round fetches a round's model, asked for ahead where nobody waits on it.
async function fetch_round(kind: Kind, renderer: THREE.WebGLRenderer, tools: Tools, ahead = false): Promise<void> {
  const { scene } = await tools.model(ROUNDS[kind]!, renderer, ahead)
  missiles[kind] ??= copy(scene) as THREE.Group
}

// fetch_models fetches the jet and the missiles of its fullest loadout.
async function fetch_models(aircraft: string, renderer: THREE.WebGLRenderer, tools: Tools, ahead: boolean): Promise<void> {
  const drawn = DRAWN[aircraft]
  const jet = async () => {
    const { scene } = await tools.model(drawn.url, renderer, ahead)
    airframes[aircraft] ??= dressed(copy(scene) as THREE.Group, drawn)
  }
  await Promise.all([jet(), ...carried(drawn.fullest, drawn).map((kind) => fetch_round(kind, renderer, tools, ahead))])
}

// dressed is a jet as it stands here: what it wears only in flight or on a
// catapult left off, its weapon bays open and their launchers lowered.
function dressed(scene: THREE.Group, drawn: Drawn): THREE.Group {
  if (!drawn.joints) return scene
  const posed = rig(scene, drawn.joints)
  for (const { object, position } of posed) object.userData.rest = position.toArray() // what outfit seats the rounds from
  stand(posed)
  pose(posed, (drive) => (/^(bay|launcher)\./.test(drive) ? 1 : undefined))
  return scene
}

// sampled is points of the visible meshes where they stand in the scene, x, y and
// z in turn. Uses the INDEX (the split stores models share one vertex buffer
// across stations). Bounding-box corners overshoot the silhouette and pixel
// readback fails silently on some machines, so sampled geometry it is.
function sampled(wrap: THREE.Group): number[] {
  wrap.updateMatrixWorld(true)
  const v = new THREE.Vector3()
  const points: number[] = []
  wrap.traverseVisible((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh) return
    const pos = mesh.geometry?.attributes?.position
    if (!pos) return
    const idx = mesh.geometry.index
    const total = idx ? idx.count : pos.count
    const stride = Math.max(1, Math.floor(total / 1500))
    // The world matrix updated above, read once: localToWorld recomputes it
    // from every parent on each call, which over the jet's hundreds of meshes
    // took seconds.
    const world = mesh.matrixWorld
    for (let k = 0; k < total; k += stride) {
      v.fromBufferAttribute(pos, idx ? idx.getX(k) : k).applyMatrix4(world)
      points.push(v.x, v.y, v.z)
    }
  })
  return points
}

// set_up stands an aircraft in a scene of its own, its camera framed against
// its fullest loadout.
function set_up(aircraft: string): Stage {
  const drawn = DRAWN[aircraft]
  const scene = new THREE.Scene()
  scene.add(new THREE.HemisphereLight(0xdfe8f2, 0xb8bcc0, 1.9)) // the undersides lit, since the stores hang there, and a white wing short of the page's own white
  const jet = copy(airframes[aircraft]) as THREE.Group
  tinted(jet) // the page shows through the canopy
  jet.traverse((node) => {
    if (node instanceof THREE.SkinnedMesh) node.computeBoundingBox() // as it stands here, without copy's room for what moves
  })
  // Centred, its nose along +x as it is built.
  const box = new THREE.Box3().setFromObject(jet)
  const size = box.getSize(new THREE.Vector3())
  const centre = box.getCenter(new THREE.Vector3())
  jet.position.set(-centre.x, -centre.y, -centre.z)
  const wrap = new THREE.Group()
  wrap.add(jet)
  wrap.scale.setScalar(10 / Math.max(size.x, size.y, size.z, 1e-3))
  scene.add(wrap)
  const camera = new THREE.PerspectiveCamera(8, SHAPE, 10, 300)
  const sun = new THREE.DirectionalLight(0xffffff, 2.1) // over the viewer's left shoulder, whichever side is turned to them
  sun.position.set(-1, 2, 3)
  camera.add(sun, sun.target)
  scene.add(camera)
  outfit(jet, drawn.fullest, missiles, drawn.fittings)
  return { scene, camera, jet, about: pivot(camera, outline(sampled(wrap))), worn: '' }
}

// textures is every picture the materials under a scene wear, once each.
function textures(scene: THREE.Scene): THREE.Texture[] {
  const found = new Set<THREE.Texture>()
  scene.traverse((node) => {
    const { material } = node as THREE.Mesh
    for (const one of material ? [material].flat() : []) for (const value of Object.values(one)) if ((value as THREE.Texture | null)?.isTexture) found.add(value as THREE.Texture)
  })
  return [...found]
}

// BREATH is how long the steps a page waits on may hold it before it is let draw.
const BREATH = 12 // ms

// made_ready fetches an aircraft, stands it, and has the graphics card take its
// shaders and textures, a step at a time.
async function made_ready(own: Studio, aircraft: string, work: Work, tools: Tools): Promise<boolean> {
  const { renderer } = own
  let since = performance.now()
  const step = async (): Promise<boolean> => {
    if (!work.urgent) await new Promise<void>(tools.idle)
    else if (performance.now() - since > BREATH) await new Promise((resolve) => setTimeout(resolve))
    since = performance.now()
    return studio === own
  }
  if (!(await step())) return false
  await fetch_models(aircraft, renderer, tools, !work.urgent)
  if (!(await step())) return false
  const { scene, camera } = (stages[aircraft] ??= set_up(aircraft))
  if (!(await step())) return false
  const compiling = renderer.compileAsync(scene, camera)
  own.compiling.add(compiling)
  await compiling.finally(() => own.compiling.delete(compiling))
  for (const texture of textures(scene)) {
    if (!(await step())) return false
    renderer.initTexture(texture)
  }
  if (!(await step())) return false
  own.ready.add(aircraft)
  taken(own, aircraft, DRAWN[aircraft].fullest, viewed(aircraft), Math.round(SHAPE * 10), 10) // its shapes too, which only a picture sends
  return true
}

// raise has an aircraft ready to be drawn: false where it cannot be, or where
// nobody holds the studio, a flight having started meanwhile. A page that asks for one being made ready ahead has the rest of it done without waiting for
// the browser.
export function raise(aircraft: string, ahead = false, tools: Tools = TOOLS): Promise<boolean> {
  const own = holders ? opened(tools) : null
  if (!own) return Promise.resolve(false)
  const going = own.works.get(aircraft)
  if (going) {
    if (!ahead && !going.urgent) {
      going.urgent = true
      if (!own.ready.has(aircraft)) void fetch_models(aircraft, own.renderer, tools, false).catch(() => {}) // its downloads are waited on now
    }
    return going.done
  }
  const work: Work = { urgent: !ahead, done: Promise.resolve(false) }
  own.works.set(aircraft, work)
  // one that failed is asked for again by the next page
  return (work.done = made_ready(own, aircraft, work, tools).catch(() => false).then((ready) => {
    if (!ready) own.works.delete(aircraft)
    return ready
  }))
}

// ready reports whether an aircraft can be drawn at once.
export const ready = (aircraft: string): boolean => studio?.ready.has(aircraft) ?? false

// rehearse has the aircraft a page would open on ready before it does, one after
// another, until stale says to stop.
export async function rehearse(kinds: string[], stale: () => boolean, tools: Tools = TOOLS): Promise<void> {
  for (const aircraft of new Set(kinds)) {
    if (stale()) return
    if (pictured(aircraft)) await raise(aircraft, true, tools)
  }
}

// fetch_rest fetches the model of each round the loadout carries and that has
// none yet, a bomb's only where air-to-ground is open, as the flight fetches a
// store on its first need: true when one was added. A failed one is asked again
// next time.
export async function fetch_rest(aircraft: string, stores: Loadout, tools: Tools = TOOLS): Promise<boolean> {
  const own = studio
  const wanted = own ? carried(stores, DRAWN[aircraft]).filter((kind) => !missiles[kind] && (available() || !(kind in ORDNANCE))) : []
  await Promise.allSettled(wanted.map((kind) => fetch_round(kind, own!.renderer, tools)))
  return wanted.some((kind) => missiles[kind])
}

// taken takes a picture of an aircraft in a loadout, on the renderer's own canvas.
function taken(own: Studio, aircraft: string, stores: Loadout, view: View, width: number, height: number): HTMLCanvasElement {
  const { renderer } = own
  const drawn = DRAWN[aircraft]
  const stage = stages[aircraft]
  // two pictures of one aircraft share its stage, each in its own loadout
  const worn = JSON.stringify([normalize(stores, aircraft), available(), carried(stores, drawn).filter((kind) => missiles[kind])])
  if (stage.worn !== worn) {
    outfit(stage.jet, stores, missiles, drawn.fittings, available())
    stage.worn = worn
  }
  aim(stage.camera, stage.about, view)
  const { domElement } = renderer
  if (domElement.width !== width || domElement.height !== height) renderer.setSize(width, height, false)
  renderer.render(stage.scene, stage.camera)
  return domElement
}

// draw puts a picture of an aircraft that is ready on a page's own canvas, over
// the whole of it.
export function draw(canvas: HTMLCanvasElement, aircraft: string, stores: Loadout, view: View): void {
  if (!studio?.ready.has(aircraft) || !canvas.width || !canvas.height) return
  const picture = taken(studio, aircraft, stores, view, canvas.width, canvas.height)
  const context = canvas.getContext('2d')
  if (!context) return
  context.clearRect(0, 0, canvas.width, canvas.height)
  context.drawImage(picture, 0, 0)
}
