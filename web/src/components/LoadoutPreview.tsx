// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The setup dialog's live jet: a render of the airframe wearing the edited
// loadout, from the direction its points file's `preview` names. The models come parsed from the library, shared with the
// flight and warmed by the menu; the posed clones are kept at module scope so
// reopening the dialog costs one scene assembly; rendering is on demand, one
// frame per loadout change. Until the first render the box says it is loading.
import { useEffect, useRef, useState } from 'react'
import { Trans } from '@lingui/react/macro'
import { flushSync } from 'react-dom'
import * as THREE from 'three'
import fa18c_points from '../assets/fa18c.json'
import fa18c_model_url from '../assets/fa18c.glb?url'
import aim120c_points from '../assets/aim120c.json'
import aim120c_model_url from '../assets/aim120c.glb?url'
import aim9m_points from '../assets/aim9m.json'
import aim9m_model_url from '../assets/aim9m.glb?url'
import { STANDARD } from '../game/airframes'
import { available } from '../game/ground'
import { built, outfit, rounds, type Carriage, type Fittings, type Hardpoint, type Kind } from '../game/hang'
import { pose, rig, type Joint } from '../game/joints'
import { model } from '../game/library'
import { row as shark } from '../game/j15t'
import { row as j35 } from '../game/j35'
import { rows as lightnings } from '../game/lightning'
import { row as rafale } from '../game/rafale'
import { row as raptor } from '../game/raptor'
import { copy } from '../game/skins'
import { normalize, ORDNANCE, setup } from '../game/stores'
import { row as felon } from '../game/su57'
import type { StationSlot } from '../lib/config'
import { developing } from '../lib/developer'

// Each round's own mount (its points file's), where its model is built.
const MOUNTS: Fittings['mounts'] = {
  aim9m: (aim9m_points as unknown as { points: { mount: number[] } }).points.mount,
  aim120c: (aim120c_points as unknown as { points: { mount: number[] } }).points.mount,
  ...Object.fromEntries(Object.entries(built).map(([kind, made]) => [kind, made.points.points.mount])),
}
const ROUNDS: Partial<Record<Kind, string>> = { aim9m: aim9m_model_url, aim120c: aim120c_model_url, ...Object.fromEntries(Object.entries(built).map(([kind, made]) => [kind, made.url])) }

// FULLEST is the F/A-18C's maximal carriage envelope. The camera is framed once
// against it and then fixed, so the airframe never shifts or rescales as
// stations change. The panel aspect makes this fit width-limited.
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

// View is the direction an aircraft is pictured from: degrees round from its
// nose towards its right side, and degrees above level.
interface View {
  azimuth: number
  elevation: number
}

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
// where that names none from ahead and a little below, which keeps the
// centreline tank in sight, and further below where the bays stand open. With
// Development features on, &azimuth= and &elevation= try another.
function viewed({ preview, joints }: Drawn): View {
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
function entered(kind: string, row: { exterior: { url: string; points: unknown } } | null | undefined): [string, Drawn][] {
  if (!row) return []
  const { points, joints, preview } = row.exterior.points as { points: { stores?: string[]; hardpoints: Record<string, Hardpoint>; carriage: Carriage['parts'] }; joints: Record<string, Joint>; preview?: View }
  const parts = points.stores ?? Object.keys(joints).filter((name) => joints[name].drive === 'stores')
  const fittings = { stores: parts, hardpoints: points.hardpoints, mounts: MOUNTS, carriage: { aircraft: kind, parts: points.carriage } }
  return [[kind, { url: row.exterior.url, fittings, joints, preview, fullest: setup(kind).presets.fox3 }]]
}

const DRAWN: Record<string, Drawn> = {
  [STANDARD]: { url: fa18c_model_url, fittings: { ...(fa18c_points as unknown as { points: Omit<Fittings, 'mounts'> }).points, mounts: MOUNTS }, preview: (fa18c_points as { preview?: View }).preview, fullest: FULLEST },
  ...Object.fromEntries(Object.entries({ ...lightnings, f22: raptor, j15t: shark, j35, rafale, su57: felon }).flatMap(([kind, row]) => entered(kind, row))),
}

const airframes: Record<string, THREE.Group> = {}
const missiles: Partial<Record<Kind, THREE.Group>> = {}
const loading: Record<string, Promise<void>> = {}

// fetched gives a url's model to `keep`, once: a failed download must not be
// kept. preload.ts already drops its own entry so the next open refetches;
// holding the rejected promise here would defeat that for the rest of the
// session.
function fetched(url: string, renderer: THREE.WebGLRenderer, keep: (scene: THREE.Group) => void): Promise<void> {
  return (loading[url] ??= model(url, renderer).then(
    (gltf) => keep(copy(gltf.scene) as THREE.Group),
    (error) => {
      delete loading[url]
      throw error
    }
  ))
}

const fetch_round = (kind: Kind, renderer: THREE.WebGLRenderer) => fetched(ROUNDS[kind]!, renderer, (scene) => void (missiles[kind] = scene))

// carried is the kinds of round a loadout hangs that have a model.
function carried(stores: Record<string, StationSlot>, { fittings }: Drawn): Kind[] {
  const loadout = normalize(stores, fittings.carriage?.aircraft)
  const kinds = Object.entries(loadout).flatMap(([station, slot]) => rounds(Number(station), slot, fittings.carriage).map((round) => round.kind))
  return [...new Set(kinds)].filter((kind) => ROUNDS[kind])
}

// fetch_models fetches the jet and the missiles of its fullest loadout.
async function fetch_models(aircraft: string, renderer: THREE.WebGLRenderer): Promise<void> {
  const drawn = DRAWN[aircraft]
  await Promise.all([fetched(drawn.url, renderer, (scene) => void (airframes[aircraft] = dressed(scene, drawn))), ...carried(drawn.fullest, drawn).map((kind) => fetch_round(kind, renderer))])
}

// dressed is a jet as it stands here: its weapon bays open, and without the
// radar reflectors it wears only where it need not hide.
function dressed(scene: THREE.Group, drawn: Drawn): THREE.Group {
  if (!drawn.joints) return scene
  pose(rig(scene, drawn.joints), (drive) => (drive.startsWith('bay.') ? 1 : undefined))
  const reflectors = scene.getObjectByName('reflectors')
  if (reflectors) reflectors.visible = false
  return scene
}

// fetch_rest fetches the model of each round the loadout carries and that has
// none yet, a bomb's only where air-to-ground is open, as the flight fetches a
// store on its first need: true when one was added. A failed one is asked again
// next time.
async function fetch_rest(stores: Record<string, StationSlot>, drawn: Drawn, renderer: THREE.WebGLRenderer): Promise<boolean> {
  const wanted = carried(stores, drawn).filter((kind) => !missiles[kind] && (available() || !(kind in ORDNANCE)))
  await Promise.allSettled(wanted.map((kind) => fetch_round(kind, renderer)))
  return wanted.some((kind) => missiles[kind])
}

// extent projects the visible meshes' vertices through the camera and reports
// the silhouette's NDC half-width, half-height and middle. Uses the
// INDEX (the split stores models share one vertex buffer across stations).
// Bounding-box corners overshoot the silhouette and pixel readback fails
// silently on some machines, so sampled geometry it is.
function extent(
  wrap: THREE.Group,
  camera: THREE.PerspectiveCamera
): { width: number; height: number; across: number; up: number } | null {
  camera.updateMatrixWorld(true)
  wrap.updateMatrixWorld(true)
  const v = new THREE.Vector3()
  let left = Infinity
  let right = -Infinity
  let low = Infinity
  let high = -Infinity
  wrap.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh || !mesh.visible) return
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
      v.fromBufferAttribute(pos, idx ? idx.getX(k) : k)
      v.applyMatrix4(world).project(camera)
      if (v.x < left) left = v.x
      if (v.x > right) right = v.x
      if (v.y < low) low = v.y
      if (v.y > high) high = v.y
    }
  })
  if (right < left) return null
  return { width: (right - left) / 2, height: (high - low) / 2, across: (left + right) / 2, up: (low + high) / 2 }
}

// framed keeps where frame put the camera for each aircraft and panel shape, for
// the session: it frames the same jet in the same fullest loadout every time, so
// a later opening takes the camera from here without the passes.
const framed = new Map<string, { position: THREE.Vector3; target: THREE.Vector3 }>()

// frame sets the camera on the aircraft's view and zooms it so the dressed jet
// fills the panel: a bounding-box fit seeds the distance, then
// projected-geometry passes settle zoom and centring (each correction changes
// what it corrected, so it loops to convergence).
function frame(
  camera: THREE.PerspectiveCamera,
  wrap: THREE.Group,
  aspect: number,
  aircraft: string
): void {
  const { azimuth, elevation } = viewed(DRAWN[aircraft])
  const shape = `${aircraft} ${azimuth} ${elevation} ${Math.round(aspect * 100)}` // to the hundredth: the box's pixels round
  const kept = framed.get(shape)
  if (kept) {
    camera.position.copy(kept.position)
    camera.lookAt(kept.target)
    return
  }
  const box = new THREE.Box3().setFromObject(wrap)
  const target = box.getCenter(new THREE.Vector3())
  const size = box.getSize(new THREE.Vector3())
  const vertical = Math.tan((camera.fov * Math.PI) / 360)
  const [round, above] = [azimuth, elevation].map((degrees) => (degrees * Math.PI) / 180)
  // from the jet to the camera, and the picture's own right and up: the nose is
  // along +x and the right wing along +z
  const toward = new THREE.Vector3(Math.cos(above) * Math.cos(round), Math.sin(above), Math.cos(above) * Math.sin(round))
  const right = new THREE.Vector3(Math.sin(round), 0, -Math.cos(round))
  const up = new THREE.Vector3().crossVectors(toward, right)
  const half = (axis: THREE.Vector3) => (Math.abs(axis.x) * size.x + Math.abs(axis.y) * size.y + Math.abs(axis.z) * size.z) / 2
  let distance = Math.max(half(right) / (vertical * aspect), half(up) / vertical) * 1.06 + half(toward) / 2
  const aim = () => {
    camera.position.copy(target).addScaledVector(toward, distance)
    camera.lookAt(target)
  }
  aim()
  for (let pass = 0; pass < 6; pass++) {
    const seen = extent(wrap, camera)
    if (!seen) break
    const fill = Math.max(seen.width, seen.height)
    if (Math.abs(fill - 0.93) < 0.015 && Math.abs(seen.across) < 0.04 && Math.abs(seen.up) < 0.04) break
    target.addScaledVector(right, seen.across * distance * vertical * aspect).addScaledVector(up, seen.up * distance * vertical)
    distance *= fill / 0.93
    aim()
  }
  framed.set(shape, { position: camera.position.clone(), target })
}

// LoadoutPreview draws an aircraft that has a model here, and leaves the box
// empty for one that has none yet.
export function LoadoutPreview({ stores, aircraft = STANDARD }: { stores: Record<string, StationSlot>; aircraft?: string }) {
  return DRAWN[aircraft] ? <Preview key={aircraft} stores={stores} aircraft={aircraft} /> : <div className='aspect-[29/10] w-full' />
}

function Preview({
  stores,
  aircraft,
}: {
  stores: Record<string, StationSlot>
  aircraft: string
}) {
  const drawn = DRAWN[aircraft]
  const mount = useRef<HTMLDivElement>(null)
  const state = useRef<{
    renderer: THREE.WebGLRenderer
    scene: THREE.Scene
    camera: THREE.PerspectiveCamera
    jet: THREE.Group
    wrap: THREE.Group
  } | null>(null)
  const wanted = useRef(stores)
  wanted.current = stores
  const shape = JSON.stringify(normalize(stores, aircraft))
  const [ready, setReady] = useState(false) // the first render is in, or the models failed and the box stays blank as before

  useEffect(() => {
    const host = mount.current
    if (!host) return
    let gone = false
    const width = host.clientWidth || 480
    // The box is CSS aspect-locked just below the fullest fit's silhouette
    // aspect (~3.1) so the fixed frame stays width-limited at any dialog width;
    // a fixed height went height-limited on wide dialogs.
    const height = host.clientHeight || Math.round(width / 2.9)
    let renderer: THREE.WebGLRenderer
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        preserveDrawingBuffer: true,
      })
    } catch {
      return // no WebGL 2 (#55): the setup dialog stands without its preview; the menu banner explains
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(width, height)
    renderer.domElement.style.width = '100%'
    renderer.domElement.style.height = '100%'
    renderer.domElement.dataset.preview = 'loadout'
    host.appendChild(renderer.domElement)
    // The box keeps its shape at any width, so the camera stands: only the
    // pixels are drawn again, when the window's size changes the box's.
    const watch = new ResizeObserver(() => {
      const s = state.current
      if (!s || !host.clientWidth || !host.clientHeight) return
      s.renderer.setSize(host.clientWidth, host.clientHeight, false)
      s.renderer.render(s.scene, s.camera)
    })
    watch.observe(host)
    let settled = false
    void fetch_models(aircraft, renderer)
      // A failed download still has to hand the context back: an unhandled
      // rejection would skip the body below, leave settled false, and the
      // cleanup would then keep the context live for the rest of the session.
      .catch(() => {})
      .then(() => {
        settled = true
        flushSync(() => setReady(true)) // committed now, not a frame later: the line must not sit over the jet drawn below
        // Closed before the models arrived: the cleanup below already ran and had
        // to leave the context alone, so release it here instead. dispose() does
        // not touch the extension registry, so this still reaches it.
        if (gone) return void renderer.forceContextLoss()
        // Every one, not the airframe alone: a run that parsed the jet and
        // then failed on a missile would otherwise draw a bare jet and frame
        // the camera against it, which reads as an empty loadout rather than a
        // preview that could not be built.
        const airframe = airframes[aircraft]
        if (!airframe || carried(drawn.fullest, drawn).some((kind) => !missiles[kind])) return
        const scene = new THREE.Scene()
        scene.add(new THREE.HemisphereLight(0xdfe8f2, 0x54595e, 2.4))
        const sun = new THREE.DirectionalLight(0xffffff, 2.2)
        sun.position.set(3, 4, 2)
        scene.add(sun)
        const jet = copy(airframe) as THREE.Group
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
        const camera = new THREE.PerspectiveCamera(18, width / height, 0.1, 100)
        state.current = { renderer, scene, camera, jet, wrap }
        outfit(jet, drawn.fullest, missiles, drawn.fittings)
        frame(camera, wrap, width / height, aircraft)
        outfit(jet, wanted.current, missiles, drawn.fittings, available())
        renderer.render(scene, camera)
        const shown = state.current
        void fetch_rest(wanted.current, drawn, renderer).then((added) => {
          if (!added || gone || state.current !== shown) return
          outfit(jet, wanted.current, missiles, drawn.fittings, available())
          renderer.render(scene, camera)
        })
      })
    return () => {
      gone = true
      state.current = null
      watch.disconnect()
      // dispose() does NOT hand the context back, and a page is allowed about
      // sixteen live ones before the browser force-loses the OLDEST, which once
      // the player is flying is the game's. forceContextLoss first, the order
      // three's own TextureUtils uses.
      if (settled) renderer.forceContextLoss()
      renderer.dispose()
      renderer.domElement.remove()
    }
  }, [aircraft, drawn])

  useEffect(() => {
    const s = state.current
    if (!s) return
    outfit(s.jet, wanted.current, missiles, drawn.fittings, available())
    s.renderer.render(s.scene, s.camera) // the camera stays where the fullest loadout framed it — the jet never moves
    // a round newly carried hangs once its model lands, drawn then
    void fetch_rest(wanted.current, drawn, s.renderer).then((added) => {
      if (!added || state.current !== s) return
      outfit(s.jet, wanted.current, missiles, drawn.fittings, available())
      s.renderer.render(s.scene, s.camera)
    })
  }, [shape, drawn])

  return (
    <div className='relative w-full'>
      <div ref={mount} className='aspect-[29/10] w-full overflow-hidden' />
      {!ready && (
        <div className='text-muted-foreground pointer-events-none absolute inset-0 flex items-center justify-center font-mono text-xs'>
          <Trans>Loading aircraft</Trans>
        </div>
      )}
    </div>
  )
}
