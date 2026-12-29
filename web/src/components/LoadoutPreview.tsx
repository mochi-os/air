// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The setup dialog's live jet: a render of the airframe wearing the edited
// loadout, from behind, so that its wings lie as the editor's columns do, by the
// direction its points file's `preview` names. A drag turns it, and a double-click
// turns it back. The models come parsed from the library, shared with the
// flight and warmed by the menu; the posed clones are kept at module scope so
// reopening the dialog costs one scene assembly; rendering is on demand, one
// frame per loadout change or turn. Until the first render the box says it is loading.
import { useEffect, useRef, useState, type PointerEvent } from 'react'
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
import { built, needed, outfit, rounds, type Carriage, type Fittings, type Hardpoint, type Kind } from '../game/hang'
import { pose, rig, stand, type Joint } from '../game/joints'
import { model } from '../game/library'
import { tinted } from '../game/model'
import { ROWS, type Row } from '../game/rows'
import { copy } from '../game/skins'
import { normalize, ORDNANCE, setup } from '../game/stores'
import type { StationSlot } from '../lib/config'
import { developing } from '../lib/developer'
import { aim, outline, pivot, turned, type Pivot, type View } from '../lib/orbit'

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

// carried is the kinds of round a loadout hangs that have a model, a pod's rockets
// with it.
function carried(stores: Record<string, StationSlot>, { fittings }: Drawn): Kind[] {
  const loadout = normalize(stores, fittings.carriage?.aircraft)
  const kinds = Object.entries(loadout).flatMap(([station, slot]) => rounds(Number(station), slot, fittings.carriage).flatMap((round) => needed(round.kind)))
  return [...new Set(kinds)].filter((kind) => ROUNDS[kind])
}

// fetch_models fetches the jet and the missiles of its fullest loadout.
async function fetch_models(aircraft: string, renderer: THREE.WebGLRenderer): Promise<void> {
  const drawn = DRAWN[aircraft]
  await Promise.all([fetched(drawn.url, renderer, (scene) => void (airframes[aircraft] = dressed(scene, drawn))), ...carried(drawn.fullest, drawn).map((kind) => fetch_round(kind, renderer))])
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

// fetch_rest fetches the model of each round the loadout carries and that has
// none yet, a bomb's only where air-to-ground is open, as the flight fetches a
// store on its first need: true when one was added. A failed one is asked again
// next time.
async function fetch_rest(stores: Record<string, StationSlot>, drawn: Drawn, renderer: THREE.WebGLRenderer): Promise<boolean> {
  const wanted = carried(stores, drawn).filter((kind) => !missiles[kind] && (available() || !(kind in ORDNANCE)))
  await Promise.allSettled(wanted.map((kind) => fetch_round(kind, renderer)))
  return wanted.some((kind) => missiles[kind])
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

// outlines keeps each aircraft's outline in its fullest loadout for the session,
// which its camera is framed against.
const outlines: Record<string, THREE.Vector3[]> = {}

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
    about: Pivot
  } | null>(null)
  const wanted = useRef(stores)
  wanted.current = stores
  const view = useRef(viewed(drawn))
  const held = useRef<{ pointer: number; x: number; y: number } | null>(null) // where a drag has got to
  const frame = useRef(0)
  const shape = JSON.stringify(normalize(stores, aircraft))
  const [ready, setReady] = useState(false) // the first render is in, or the models failed and the box stays blank as before

  useEffect(() => {
    const host = mount.current
    if (!host) return
    let gone = false
    const width = host.clientWidth || 480
    // The box is CSS aspect-locked, so that the picture is framed the same at
    // any dialog width.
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
        scene.add(new THREE.HemisphereLight(0xdfe8f2, 0xb8bcc0, 1.9)) // the undersides lit, since the stores hang there, and a white wing short of the page's own white
        const jet = copy(airframe) as THREE.Group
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
        const camera = new THREE.PerspectiveCamera(8, width / height, 10, 300)
        const sun = new THREE.DirectionalLight(0xffffff, 2.1) // over the viewer's left shoulder, whichever side is turned to them
        sun.position.set(-1, 2, 3)
        camera.add(sun, sun.target)
        scene.add(camera)
        outfit(jet, drawn.fullest, missiles, drawn.fittings)
        const about = pivot(camera, (outlines[aircraft] ??= outline(sampled(wrap))))
        aim(camera, about, view.current)
        state.current = { renderer, scene, camera, jet, about }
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
      cancelAnimationFrame(frame.current)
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
    s.renderer.render(s.scene, s.camera) // the camera stays where the fullest loadout and the last turn have it: the jet never moves
    // a round newly carried hangs once its model lands, drawn then
    void fetch_rest(wanted.current, drawn, s.renderer).then((added) => {
      if (!added || state.current !== s) return
      outfit(s.jet, wanted.current, missiles, drawn.fittings, available())
      s.renderer.render(s.scene, s.camera)
    })
  }, [shape, drawn])

  // see draws the aircraft from another direction, once a frame however often the
  // pointer moves
  const see = (next: View) => {
    view.current = next
    cancelAnimationFrame(frame.current)
    frame.current = requestAnimationFrame(() => {
      const s = state.current
      if (!s) return
      aim(s.camera, s.about, view.current)
      s.renderer.render(s.scene, s.camera)
    })
  }
  const down = (event: PointerEvent) => {
    if (!event.isPrimary || event.button !== 0 || !state.current) return
    event.currentTarget.setPointerCapture(event.pointerId)
    held.current = { pointer: event.pointerId, x: event.clientX, y: event.clientY }
  }
  // Up and down is a mouse's to tilt with: a finger scrolls the page by it.
  const move = (event: PointerEvent) => {
    const from = held.current
    if (event.pointerId !== from?.pointer) return
    see(turned(view.current, event.clientX - from.x, event.pointerType === 'mouse' ? event.clientY - from.y : 0, event.currentTarget.clientWidth))
    held.current = { ...from, x: event.clientX, y: event.clientY }
  }

  return (
    <div className='relative w-full'>
      <div
        ref={mount}
        className='aspect-[29/10] w-full cursor-grab touch-pan-y overflow-hidden select-none active:cursor-grabbing'
        onPointerDown={down}
        onPointerMove={move}
        onLostPointerCapture={() => (held.current = null)}
        onDoubleClick={() => see(viewed(drawn))}
      />
      {!ready && (
        <div className='text-muted-foreground pointer-events-none absolute inset-0 flex items-center justify-center font-mono text-xs'>
          <Trans>Loading aircraft</Trans>
        </div>
      )}
    </div>
  )
}
