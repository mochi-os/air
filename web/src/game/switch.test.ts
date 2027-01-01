// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'

// The first switch to a view held the game for seconds while the graphics card's
// programs for it were made. three makes every program again for another count of
// lights, so the count stays the same in every view, and what the other views need
// is made ready once the flight is under way (views_ready).
// engine.ts cannot be imported (WebGL at module scope): what is tested is lifted out.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.search(new RegExp(`(?<=\\n)(?:function\\*? ${name}\\(|const ${name}=)`))
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=[^\s}])/.exec(rest.slice(1))
  return ts.transpileModule(end ? rest.slice(0, end.index + 1) : rest, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText
}
const PIT = 5, PROBE = 6
const material = (name: string, more: object = {}) => Object.assign(new THREE.MeshStandardMaterial(), { name, ...more })
const mesh = (name: string, layer = 0, more: object = {}) => {
  const m = new THREE.Mesh(new THREE.BoxGeometry(), material(name))
  m.name = name
  m.layers.set(layer)
  return Object.assign(m, more)
}

describe('the lights in each view', () => {
  it('shows the cockpit\'s own lamps from the seat alone, so every other view has the same count', () => {
    const run = new Function('view', `const lamp=()=>({ visible:true }), cfg={ view }, cockpit_flood=lamp(), chart_light=lamp(), console_lights=[lamp(),lamp()], ownship={ gun:{ light:lamp() } }, landing=lamp();
      ${lift('airframe_show')} ${lift('airframe_seen')} ${lift('seat_lamps')}
      airframe_show({ userData:{ player:true, exterior:{ object:{}, airframe:[] }, pitnew:[{}] } },true);
      return [cockpit_flood,chart_light,...console_lights,ownship.gun.light].map(l=>l.visible);`) as (view: string) => boolean[]
    expect(run('cockpit')).toEqual(Array(5).fill(true))
    for (const view of ['hud', 'chase', 'flyby', 'map']) expect(run(view), view).toEqual(Array(5).fill(false))
    const bare = new Function(`const cockpit_flood=null, chart_light=null, console_lights=null, ownship={}; ${lift('seat_lamps')} seat_lamps(true);`)
    expect(bare).not.toThrow() // before any is made
  })

  it('shows them as they are made too, whatever view the flight opens in', () => {
    expect(lift('update_aircraft_lights')).toMatch(/\bseat_lamps\(pit\);/)
  })
})

// What tells a mesh not drawn yet.
const first = ['drawn_as', 'undrawn', 'drawn_first'].map(lift).join(' ')

// What shapes_ready keeps, and a renderer with no programs.
const sets = /\nconst shapes_sent=[^\n]*/.exec(source)?.[0] ?? ''
const unmade = { properties: { get: () => ({}) } }

// A graphics card that takes up what it is sent so many frames after.
function card(slow = 0) {
  const list: { size: number; due: number }[] = []
  return {
    frames: 0,
    frame() { this.frames++ },
    add(size: number) { const load = { size, due: this.frames + slow }; list.push(load); return () => this.frames >= load.due },
    get left() { return list.reduce((sum, load) => sum + (load.due > this.frames ? load.size : 0), 0) },
  }
}

describe('the views a flight did not open in', () => {
  // The pilot's jet, its cockpit and the world's sun and a lamp, a renderer that
  // records what it is asked to make and draw, and the readying itself.
  const kit = (o: { view?: string; cockpit?: boolean; clouds?: boolean; metered?: boolean; probe?: boolean } = {}) => {
    const scene = new THREE.Scene(), g = new THREE.Group(), root = new THREE.Group(), holder = new THREE.Group()
    const sun = Object.assign(new THREE.DirectionalLight(), { name: 'sun' }), hemi = Object.assign(new THREE.HemisphereLight(), { name: 'hemi' }), amb = Object.assign(new THREE.AmbientLight(), { name: 'amb' })
    const pit_sun = Object.assign(new THREE.DirectionalLight(), { name: 'pit_sun', visible: false }), lamp = Object.assign(new THREE.PointLight(), { name: 'lamp' }), flood = Object.assign(new THREE.PointLight(), { name: 'flood', visible: false })
    pit_sun.layers.set(PIT)
    for (const light of [sun, hemi, amb]) light.layers.enable(PROBE)
    const wing = mesh('wing', 0, { castShadow: true }), twin = mesh('twin'), pilot = mesh('pilot', 0, { castShadow: true, visible: false }), distant = mesh('distant'), dial = mesh('dial', PIT, { castShadow: true }), frame = mesh('frame', PIT)
    twin.geometry = wing.geometry // one shape under two paints, as a pane's and its reflection's: drawn in each
    holder.add(distant)
    root.add(dial, frame)
    g.add(wing, twin, pilot, holder, root, lamp, flood)
    scene.add(sun, hemi, amb, pit_sun, g)
    Object.assign(g.userData, { exterior: { object: wing, airframe: [pilot] }, pitnew: [root], stages: { holder } })
    const pit_new = { root: o.cockpit === false ? null : root, dark: material('dark') }, cockpit_cam = new THREE.PerspectiveCamera(), camera = new THREE.PerspectiveCamera(), glare_view = new THREE.Camera()
    cockpit_cam.layers.enable(PIT)
    const screen = { name: 'screen' }, held = { name: 'held' }, planes = [new THREE.Plane()], world_view = { name: 'eye' }
    let into: unknown = held
    type Made = { into: unknown; meshes: string[]; materials: string[]; lights: string[] }
    type Drawn = { mesh: string; lights: string[]; into: unknown; clear: boolean; auto: boolean; culled: boolean }
    const made: Made[] = [], drawn: Drawn[] = []
    const wearing = (m: THREE.Mesh) => [m.material].flat().map((w) => w.name || w.type)
    const renderer = {
      clippingPlanes: planes, autoClear: true, shadowMap: { needsUpdate: true }, info: { programs: [] }, initTexture() {},
      getRenderTarget: () => into, setRenderTarget: (t: unknown) => { into = t },
      render: (what: THREE.Scene, eye: THREE.Camera) => {
        if (what !== scene) return
        const lights = scene.children.filter((x) => (x as THREE.Light).isLight && x.visible && x.layers.test(eye.layers)).map((x) => x.name)
        for (const x of scene.children) if ((x as THREE.Mesh).isMesh && x.visible && x.layers.test(eye.layers)) drawn.push({ mesh: x.name, lights, into, clear: renderer.autoClear, auto: scene.matrixWorldAutoUpdate, culled: x.frustumCulled })
      },
      compile: (object: THREE.Object3D, eye: THREE.Camera, lit: THREE.Object3D | null) => {
        const meshes: THREE.Mesh[] = [], lights: string[] = []
        for (const from of new Set([lit, object])) from?.traverseVisible((l) => { if ((l as THREE.Light).isLight && l.layers.test(eye.layers)) lights.push(l.name) })
        object.traverse((x) => { if ((x as THREE.Mesh).isMesh) meshes.push(x as THREE.Mesh) })
        made.push({ into, meshes: meshes.map((m) => m.name), materials: meshes.flatMap(wearing), lights })
        return new Set(meshes.flatMap((m) => m.material))
      },
    }
    const log: string[] = [], eye = { measured: o.metered ? {} : null, scene: new THREE.Scene(), waits: 2 }
    const pit_seen = (into_set: Set<unknown>, make: (pass: unknown) => void) => {
      const was = [sun.visible, pit_sun.visible, flood.visible]
      flood.visible = true
      const pass = (object: THREE.Object3D, view: THREE.Camera, target: unknown, _cut: unknown, lit: boolean) => { renderer.setRenderTarget(target); for (const m of renderer.compile(object, view, lit ? scene : null)) into_set.add(m) }
      make(pass); [sun.visible, pit_sun.visible, flood.visible] = was
    }
    const pit_drawn = () => ({ traverse: (f: (x: THREE.Object3D) => void) => [wing, twin, dial, frame].forEach(f) }) // the pilot is not seen from his own seat
    const constant = /\nconst lone_view=[^\n]*/.exec(source)?.[0] ?? '', caster = /\nconst shadow_caster=[^\n]*/.exec(source)?.[0] ?? ''
    const ready = new Function('THREE', 'renderer', 'scene', 'ownship', 'pit_new', 'cockpit_cam', 'camera', 'glare_view', 'sun', 'pit_sun', 'hemi', 'amb', 'cfg', 'frame_target', 'rt', 'cloud_active', 'depth_override', 'pit_seen', 'pit_drawn', 'glazing_solid', 'mirror', 'eye_view', 'eye_sums', 'eye_gl', 'eye_ahead', 'eye_read', 'eye', 'mirror_ready', 'pit_blank', 'warm_hold', 'material_images', 'probe_parts', 'probe_alone',
      `${lift('warm_pass')} ${lift('drawn_ready')} ${lift('world_lights')} ${constant} ${caster} ${lift('lone_draw')} ${lift('lent')} ${lift('shadow_worn')} ${first} ${lift('views_ready')} return views_ready;`)(
      THREE, renderer, scene, { group: g }, pit_new, cockpit_cam, camera, glare_view, sun, pit_sun, hemi, amb, { view: o.view ?? 'hud' }, screen, { name: 'cloud depth' }, () => !!o.clouds, material('depth'), pit_seen, pit_drawn, (_m: unknown, w: THREE.Material) => material(`solid ${w.name}`),
      { faces: [{ mesh: mesh('mirror', PIT) }] }, () => world_view, () => ({ name: 'sums' }), () => ({}), () => log.push('metered'), () => { log.push('read'); return !--eye.waits }, eye, () => renderer.compile(mesh('the mirrors'), glare_view, null), new THREE.Scene(), (make: () => void) => { make(); return [] }, () => [], () => (o.probe ? [{ mesh: twin }] : []), (draw: (list: THREE.Mesh[]) => void) => { const was = cockpit_cam.layers.mask; cockpit_cam.layers.set(PROBE); twin.layers.set(PROBE); draw([twin]); twin.layers.set(PIT); cockpit_cam.layers.mask = was }) as () => Generator
    return { ready, scene, g, made, drawn, log, renderer, held, planes, pit_new, sun, pit_sun, flood, wing, into: () => into }
  }
  const world = ['sun', 'hemi', 'amb', 'lamp'], seat = ['pit_sun', 'hemi', 'amb', 'lamp', 'flood']

  it('readies the jet from outside under the world\'s lights, and each of its shapes once in each paint', () => {
    const k = kit()
    ;[...k.ready()]
    expect(k.made[0]).toEqual({ into: { name: 'screen' }, meshes: ['wing', 'twin', 'pilot'], materials: ['wing', 'twin', 'pilot'], lights: world }) // not the detailed cockpit, nor the distant stages
    expect(k.drawn.slice(0, 3)).toEqual(['wing', 'twin', 'pilot'].map((name) => ({ mesh: name, lights: world, into: { name: 'screen' }, clear: false, auto: false, culled: false }))) // the pilot too, hidden from the seat the flight opened in
  })

  it('readies the probe the HUD view shows by itself, under the sky\'s lights alone', () => {
    const k = kit({ probe: true })
    ;[...k.ready()]
    expect(k.made[1]).toEqual({ into: { name: 'screen' }, meshes: ['twin'], materials: ['twin'], lights: ['sun', 'hemi', 'amb'] })
    expect(k.drawn[3]).toMatchObject({ mesh: 'twin', lights: ['sun', 'hemi', 'amb'], into: { name: 'screen' } })
  })

  it('makes them for the clouds\' depth as well, where there are clouds', () => {
    const k = kit({ clouds: true })
    ;[...k.ready()]
    expect(k.made[1]).toMatchObject({ into: { name: 'cloud depth' }, meshes: ['wing', 'twin', 'pilot'], materials: ['depth', 'depth', 'depth'] })
    expect(k.wing.material).toMatchObject({ name: 'wing' }) // the jet's own paint left on it
  })

  it('readies what the seat shows, its reflections and its shadows, and nothing the seat does not', () => {
    const k = kit()
    ;[...k.ready()]
    const inside = k.made.slice(1)
    expect(inside[0]).toMatchObject({ into: { name: 'eye' }, meshes: ['wing', 'twin', 'dial', 'frame', 'mirror'], materials: ['solid wing', 'solid twin', 'solid dial', 'solid frame', 'dark'] })
    expect([...new Set(inside[0].lights)].sort()).toEqual([...seat].sort())
    expect(inside.slice(1, 3)).toMatchObject([{ into: { name: 'sums' }, meshes: [], lights: [] }, { meshes: ['the mirrors'] }])
    const shadows = inside.slice(3)
    expect(shadows.map((p) => p.meshes)).toEqual(Array(3).fill(['wing', 'dial'])) // what casts one
    expect(shadows.flatMap((p) => p.materials)).toEqual(Array(6).fill('MeshDepthMaterial'))
    expect(k.drawn.slice(3).map((d) => [d.mesh, d.lights])).toEqual(['wing', 'twin', 'dial', 'frame'].map((name) => [name, seat])) // no pilot; and the wing again, whose program under these lights is another
    expect(k.flood.visible).toBe(false)
  })

  it('counts the light that casts a shadow among none, and draws one in what three would', () => {
    const { caster, worn } = new Function('THREE', `${/\nconst shadow_caster=[^\n]*/.exec(source)?.[0] ?? ''} ${lift('shadow_worn')} return { caster:shadow_caster, worn:shadow_worn };`)(THREE) as { caster: Record<string, unknown>; worn: (m: THREE.Material) => THREE.MeshDepthMaterial }
    expect(Object.keys(caster).filter((k) => /^is/.test(k))).toEqual(['isLight']) // no sort of light three counts
    expect([caster.castShadow, caster.intensity]).toEqual([true, 0])
    const map = new THREE.Texture()
    expect([THREE.FrontSide, THREE.BackSide, THREE.DoubleSide].map((side) => worn(material('m', { side })).side)).toEqual([THREE.BackSide, THREE.FrontSide, THREE.DoubleSide])
    expect(worn(material('m', { map, alphaTest: 0.5, shadowSide: THREE.DoubleSide }))).toMatchObject({ map, alphaMap: null, alphaTest: 0.5, side: THREE.DoubleSide, depthPacking: THREE.RGBADepthPacking })
  })

  it('meters the cockpit ahead and waits for the read, unless it was metered', () => {
    const k = kit()
    ;[...k.ready()]
    expect(k.log).toEqual(['metered', 'read', 'read'])
    const metered = kit({ metered: true })
    ;[...metered.ready()]
    expect(metered.log).toEqual([])
  })

  it('leaves the cockpit alone where the flight opened in it, or has none', () => {
    for (const o of [{ view: 'cockpit' }, { cockpit: false }]) {
      const k = kit(o)
      ;[...k.ready()]
      expect([k.made.length, k.drawn.map((d) => d.mesh), k.log], JSON.stringify(o)).toEqual([1, ['wing', 'twin', 'pilot'], []])
    }
  })

  it('puts back all it changes at every step, and stops for a jet that has changed', () => {
    const k = kit(), children = k.scene.children, order = [...children]
    let steps = 0
    for (const work = k.ready(); !work.next().done; steps++) {
      expect(k.scene.children).toBe(children)
      expect([...children]).toEqual(order)
      expect([k.into(), k.renderer.clippingPlanes, k.renderer.autoClear, k.scene.matrixWorldAutoUpdate, k.sun.visible, k.pit_sun.visible]).toEqual([k.held, k.planes, true, true, true, false])
    }
    expect(steps).toBeGreaterThan(4) // a shape a step, none of it felt
    const gone = kit(), work = gone.ready()
    work.next()
    gone.pit_new.root = null
    expect(work.next().done).toBe(true)
    expect(gone.drawn).toHaveLength(1)
  })

  // Asking three about a program waits for all the graphics card has been sent: about one while the rest are still
  // being made, for those too, a second or two for a ship; about each in a frame of its own, for every such frame.
  // And it may show no frame while it makes them, so they are begun one after another.
  it('has the programs made one at a time, and asks about none until all are, then about as many a frame as there is time for', () => {
    const log: string[] = [], budget = Number(/\bREADYING=(\d+)/.exec(source)?.[1])
    let now = 0
    const program = (name: string, polls: number) => ({ name, isReady: () => { log.push(`poll ${name}`); return polls-- <= 0 }, getUniforms: () => { log.push(`uniforms ${name}`); now += budget * 0.6 }, getAttributes: () => log.push(`attributes ${name}`) })
    const list = [program('a', 1), program('b', 3), program('gone', 9), program('c', 0), program('d', 0), program('e', 0)], images = ['paint', 'panel']
    const renderer = { info: { programs: list.filter((p) => p.name !== 'gone') }, getRenderTarget: () => null, setRenderTarget() {}, clippingPlanes: [], autoClear: true }
    const upload = function* (_renderer: unknown, t: string) { log.push(`image ${t}`); yield 1 }
    const ready = new Function('renderer', 'warm_hold', 'material_images', 'performance', 'READYING', 'SENDING', 'upload', 'WAITING', 'backlog', `${lift('drawn_ready')} return drawn_ready;`)(
      renderer, (make: () => void) => { make(); return list }, () => images, { now: () => now }, budget, 4e6, upload, 12e6, card()) as (make: (drawn: Set<unknown>) => void) => Generator
    const steps: { did: string[]; waits: boolean }[] = []
    for (const work = ready((drawn) => drawn.add('steel')); ; ) { log.length = 0; const { value, done } = work.next(); steps.push({ did: [...log], waits: value === true }); if (done) break }
    const first = steps.findIndex((s) => s.did.some((l) => l.startsWith('uniforms')))
    expect(steps.slice(0, first).map((s) => s.did)).toEqual([['poll a'], ['poll a', 'poll b'], ['poll b'], ['poll b']]) // none begun while another is being made
    expect(steps.slice(0, first).map((s) => s.waits)).toEqual([true, true, true, true]) // the frame given up meanwhile, not spun away
    const taken = steps.slice(first).map((s) => s.did.filter((l) => !l.startsWith('poll')))
    expect(taken).toEqual([['a', 'b', 'c'], ['d', 'e']].map((names) => names.flatMap((n) => [`uniforms ${n}`, `attributes ${n}`])).concat([[]]).map((did, k) => [...did, ...(k === 1 ? ['image paint'] : k === 2 ? ['image panel'] : [])]).concat([[]]))
  })

  // What is sent waits on the way until the graphics card has taken up what went before it, and a call with no room
  // for more holds the game until there is.
  it('sends the images a few megabytes a frame, and the small ones together', () => {
    const most = Number(/\bSENDING=([\de.]+)/.exec(source)?.[1])
    const sizes: Record<string, number[]> = { hull: [2e6, 2e6, 2e6, 1e6], dots: [1000], deck: [2e6, 1e6], there: [] }, sent: number[] = []
    const upload = function* (_renderer: unknown, t: string) { for (const size of sizes[t]) { sent.push(size); yield size } }
    const ready = new Function('renderer', 'warm_hold', 'material_images', 'performance', 'READYING', 'SENDING', 'upload', 'WAITING', 'backlog', `${lift('drawn_ready')} return drawn_ready;`)(
      { info: { programs: [] }, getRenderTarget: () => null, setRenderTarget() {} }, (make: () => void) => { make(); return [] }, () => Object.keys(sizes), { now: () => 0 }, 8, most, upload, 12e6, card()) as (make: (drawn: Set<unknown>) => void) => Generator
    const frames: number[] = []
    for (const work = ready((drawn) => drawn.add('steel')); ; ) {
      sent.length = 0
      let step
      do step = work.next()
      while (!step.done && step.value !== true) // a frame takes steps until it is told to stop, or has no time left
      frames.push(sent.reduce((a, b) => a + b, 0))
      if (step.done) break
    }
    expect(frames).toEqual([4e6, 5.001e6, 1e6])
    expect(Math.max(...frames)).toBeLessThan(most + 2e6)
  })

  // The Su-57's images went faster than the card took them up: fifty parts were on their way at once, and a call for the
  // next held a frame for 190 ms.
  it('sends nothing more while the card has enough on its way, and asks about no program until it has taken up what went before', () => {
    const log: string[] = [], most = Number(/\bWAITING=([\de.]+)/.exec(source)?.[1]), chip = card(3)
    const upload = function* () { for (let n = 0; n < 12; n++) { log.push('part'); yield 2e6 } }
    const program = { isReady: () => true, getUniforms: () => log.push('asked'), getAttributes() {} }
    const ready = new Function('renderer', 'warm_hold', 'material_images', 'performance', 'READYING', 'SENDING', 'upload', 'WAITING', 'backlog', `${lift('drawn_ready')} return drawn_ready;`)(
      { info: { programs: [program] }, getRenderTarget: () => null, setRenderTarget() {} }, (make: () => void) => { make(); return [program] }, () => ['hull'], { now: () => 0 }, 8, 4e6, upload, most, chip) as (make: (drawn: Set<unknown>) => void) => Generator
    chip.add(9e6)
    let asked = 0
    for (const work = ready((drawn) => drawn.add('steel')); ; chip.frame()) {
      let step
      do step = work.next()
      while (!step.done && step.value !== true)
      expect(chip.left).toBeLessThan(most + 4e6)
      if (!asked && log.includes('asked')) asked = chip.frames
      if (step.done) break
    }
    expect([asked >= 3, log[0], log.filter((l) => l === 'part').length]).toEqual([true, 'asked', 12])
    // One being made stops the card for a tenth of a second and more, so till it is through nothing else goes, whoever's.
    const busy = card(3), begun: string[] = [], made = (name: string) => ({ isReady: () => { const first = !begun.includes(name); if (first) begun.push(name); return !first && busy.left === 0 }, getUniforms() {}, getAttributes() {} })
    const [one, other] = ['one', 'other'].map((name) => {
      const p = made(name)
      return (new Function('renderer', 'warm_hold', 'material_images', 'performance', 'READYING', 'SENDING', 'upload', 'WAITING', 'backlog', `${lift('drawn_ready')} return drawn_ready;`)(
        { info: { programs: [p] }, getRenderTarget: () => null, setRenderTarget() {} }, (make: () => void) => { make(); return [p] }, () => [], { now: () => 0 }, 8, 4e6, upload, most, busy) as (make: (drawn: Set<unknown>) => void) => Generator)(() => {})
    })
    expect([one.next().value, other.next().value, begun]).toEqual([true, true, ['one']])
    for (let n = 0; n < 3; n++) busy.frame()
    other.next()
    expect(begun).toEqual(['one', 'other'])
    const drawn: string[] = [], group = new THREE.Group(), slow = card(3)
    for (const name of ['hull', 'island']) { const m = new THREE.Mesh(new THREE.BufferGeometry()); m.name = name; group.add(m) }
    const shapes = new Function('scene', 'lone_draw', 'performance', 'SENDING', 'ARRIVING', 'WAITING', 'backlog', 'renderer', `${sets} const shape_size=()=>100; ${lift('world_lights')} ${first} ${lift('programs_new')} ${lift('shapes_ready')} return shapes_ready;`)(
      { layers: new THREE.Layers(), traverseVisible() {} }, (o: THREE.Object3D) => drawn.push(o.name), { now: () => 0 }, 4e6, 4, most, slow, unmade) as (o: THREE.Object3D) => Generator
    slow.add(most)
    const work = shapes(group)
    expect([work.next().value, drawn]).toEqual([true, []]) // the frame given up, and nothing sent
    for (let n = 0; n < 3; n++) slow.frame()
    expect([work.next().done, drawn]).toEqual([true, ['hull', 'island']])
  })

  // An aircraft's own shadow is drawn in one material, in a program for each sort of shape: the F-22's first held a frame for 145 ms.
  it('makes what an aircraft\'s own shadow is drawn with, one of each sort of shape, as the shadow\'s pass will ask for it', () => {
    const made: [string[], unknown, unknown, unknown][] = [], black = new THREE.MeshBasicMaterial(), jet_scene = Object.assign(new THREE.Scene(), { overrideMaterial: black }), cfg = { shadows: true }
    const bent = (count: number) => { const g = new THREE.BufferGeometry(); g.morphAttributes.position = Array.from({ length: count }, () => new THREE.BufferAttribute(new Float32Array(3), 3)); return g }
    const group = new THREE.Group(), part = (name: string, g: THREE.BufferGeometry, m: THREE.Material = new THREE.MeshStandardMaterial()) => group.add(Object.assign(new THREE.Mesh(g, m), { name }))
    part('body', new THREE.BufferGeometry()); part('door', new THREE.BufferGeometry()); part('wing', bent(1)); part('tail', bent(2)); part('tip', bent(1))
    const warm = new Function('cfg', 'jet_scene', 'jet_camera', 'jet_target', 'warm_pass', `${lift('lent')} ${lift('drawn_as')} ${lift('jet_warm')} return jet_warm;`)(cfg, jet_scene, 'eye', 'map', (_drawn: unknown, object: THREE.Object3D, view: unknown, into: unknown, lit: unknown) => {
      const names: string[] = []
      object.traverse((o) => { names.push(o.name); expect((o as THREE.Mesh).material).toBe(black) })
      made.push([names, view, into, lit])
    }) as (drawn: Set<unknown>, o: THREE.Object3D) => void
    warm(new Set(), group)
    expect(made).toEqual([[['body', 'wing', 'tail'], 'eye', 'map', jet_scene]])
    expect((group.children[0] as THREE.Mesh).material).not.toBe(black)
    cfg.shadows = false
    warm(new Set(), group)
    expect(made).toHaveLength(1)
    expect(lift('jets_shade')).toMatch(/c ?= ?jet_camera[^]*setRenderTarget\(jet_target\)[^]*renderer\.render\(jet_scene, ?c\)/)
  })

  // A ship's shapes, 40 MB of them, went with the first frame she was seen in full.
  it('sends a model\'s shapes before it is seen, each once, a few megabytes a frame', () => {
    const drawn: string[] = [], lights = [{ name: 'sun' }], sizes: Record<string, number> = { hull: 3e6, island: 1.5e6, mast: 100, rail: 1e6 }
    const shape = (size: number) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Uint8Array(size - 30), 1)); g.setIndex(new THREE.BufferAttribute(new Uint8Array(30), 1)); return g }
    const group = new THREE.Group()
    for (const [name, size] of Object.entries(sizes)) { const m = new THREE.Mesh(shape(size)); m.name = name; m.visible = name !== 'mast'; group.add(m) }
    const twin = new THREE.Mesh((group.children[0] as THREE.Mesh).geometry, (group.children[0] as THREE.Mesh).material); twin.name = 'twin'; group.add(twin)
    let now = 0
    const make = new Function('scene', 'lone_draw', 'performance', 'SENDING', 'ARRIVING', 'WAITING', 'backlog', 'renderer', `${sets} ${lift('shape_size')} ${lift('world_lights')} ${first} ${lift('programs_new')} ${lift('shapes_ready')} return shapes_ready;`)(
      { layers: new THREE.Layers(), traverseVisible: (f: (o: unknown) => void) => lights.forEach((l) => f({ ...l, isLight: true, layers: new THREE.Layers() })) },
      (o: THREE.Object3D, world: { name: string }[], layers: number) => { drawn.push(o.name); now += o.name === 'mast' ? 5 : 1; expect([world.map((l) => l.name), layers]).toEqual([['sun'], -1]) }, { now: () => now }, 4e6, 4, 12e6, card(), unmade) as (o: THREE.Object3D) => Generator
    const steps = (work: Generator) => { const out: [string[], unknown][] = []; for (;;) { drawn.length = 0; const { value, done } = work.next(); out.push([[...drawn], done ? 'done' : value]); if (done) return out } }
    expect(steps(make(group))).toEqual([[['hull', 'island'], true], [['mast'], undefined], [['rail'], 'done']]) // full, out of time, and in
    expect(steps(make(group))).toEqual([[[], 'done']]) // another of them has the shapes already
    expect(lift('model_ready')).toMatch(/drawn_ready\([^]*shapes_ready\(object\)/)
    expect(lift('model_ready')).toMatch(/if ?\(flown\)\s+jet_warm\(drawn, ?object\)/)
  })

  // A driver may finish a program only as it is first drawn with. A canopy's reflection has its pane's shape, so was never
  // drawn apart, and its two programs held the frame a Su-57 was first seen in full for 110 to 160 ms.
  it('draws a shape again in each paint it has, and waits for the graphics card after each program first drawn', () => {
    const drawn: string[] = [], slow = card(2), programs = new Map<unknown, unknown>(), group = new THREE.Group()
    const steel = new THREE.MeshStandardMaterial(), tint = new THREE.MeshStandardMaterial(), glaze = new THREE.MeshStandardMaterial(), other = new THREE.MeshStandardMaterial()
    for (const [m, name] of [[steel, 'painted'], [tint, 'clear'], [glaze, 'mirrored'], [other, 'painted']] as const) programs.set(m, { currentProgram: [...programs.values()].map((v) => (v as { currentProgram: { name: string } }).currentProgram).find((v) => v.name === name) ?? { name } })
    const hull = new THREE.BoxGeometry(), canopy = new THREE.BoxGeometry(), bent = new THREE.BoxGeometry()
    bent.morphAttributes.position = [new THREE.BufferAttribute(new Float32Array(3), 3)]
    const part = (name: string, g: THREE.BufferGeometry, m: THREE.Material) => group.add(Object.assign(new THREE.Mesh(g, m), { name }))
    part('hull', hull, steel); part('pane', canopy, tint); part('reflection', canopy, glaze); part('hatch', hull, other); part('wing', bent, steel); part('double', hull, steel)
    const make = new Function('scene', 'lone_draw', 'performance', 'SENDING', 'ARRIVING', 'WAITING', 'backlog', 'renderer', `${sets} ${lift('shape_size')} ${lift('world_lights')} ${first} ${lift('programs_new')} ${lift('shapes_ready')} return shapes_ready;`)(
      { layers: new THREE.Layers(), traverseVisible() {} }, (o: THREE.Object3D) => drawn.push(o.name), { now: () => 0 }, 4e6, 4, 12e6, slow, { properties: { get: (m: unknown) => programs.get(m) } }) as (o: THREE.Object3D) => Generator
    const steps: string[] = []
    for (const work = make(group); ; slow.frame()) { drawn.length = 0; const { value, done } = work.next(); steps.push(drawn.join(' ') + (value ? ' | waits' : '')); if (done) break }
    expect(steps).toEqual(['hull | waits', ' | waits', 'pane | waits', ' | waits', 'reflection | waits', ' | waits', 'hatch wing'])
    drawn.length = 0
    expect([make(group).next().done, drawn]).toEqual([true, []]) // another of them has it all already
  })

  // Three works out a program for every mesh it is handed, a ship's hundreds, and its first shadow waited for its own.
  it('makes a model\'s programs from one mesh of each kind, and its shadow\'s with them', () => {
    const made: { into: unknown; meshes: string[]; materials: string[]; lights: string[] }[] = [], cfg = { shadows: true }
    const compile = (object: THREE.Object3D, eye: THREE.Camera, lit: THREE.Object3D) => {
      const lights: string[] = [], meshes: THREE.Mesh[] = []
      for (const from of [lit, object]) from.traverseVisible((l) => { if ((l as THREE.Light).isLight && l.layers.test(eye.layers)) lights.push(l.name || (l.castShadow ? 'caster' : '?')) })
      object.traverse((o) => meshes.push(o as THREE.Mesh))
      made.push({ into, meshes: meshes.map((m) => m.name), materials: meshes.flatMap((m) => [m.material].flat().map((w) => w.name || w.type)), lights })
      return new Set(meshes.flatMap((m) => m.material))
    }
    let into: unknown
    const named = <T extends THREE.Object3D>(o: T, name: string) => Object.assign(o, { name })
    const scene = new THREE.Scene(), sun = named(new THREE.DirectionalLight(), 'sun'), lamp = named(new THREE.PointLight(), 'lamp'), steel = Object.assign(new THREE.MeshStandardMaterial(), { name: 'steel' }), net = Object.assign(new THREE.MeshBasicMaterial(), { name: 'net' })
    scene.add(sun)
    const plain = new THREE.BufferGeometry(), tangent = new THREE.BufferGeometry(), cut = Object.assign(new THREE.MeshDepthMaterial(), { name: 'cut' })
    tangent.setAttribute('tangent', new THREE.BufferAttribute(new Float32Array(4), 4))
    const group = new THREE.Group(), part = (name: string, g: THREE.BufferGeometry, m: THREE.Material, more = {}) => group.add(named(Object.assign(new THREE.Mesh(g, m), more), name))
    part('hull', plain, steel, { castShadow: true })
    part('mast', plain, steel, { castShadow: true })
    part('deck', tangent, steel)
    part('rail', plain, net, { customDepthMaterial: cut })
    group.add(named(new THREE.InstancedMesh(plain, steel, 2), 'chocks'), lamp)
    const constant = /\nconst lone_view=[^\n]*/.exec(source)![0], caster = /\nconst shadow_caster=[^\n]*/.exec(source)![0]
    const warm = new Function('THREE', 'renderer', 'scene', 'camera', 'frame_target', 'eye_view', 'cfg', 'pit_blank', `${constant} ${caster} ${lift('lent')} ${lift('shadow_worn')} ${lift('world_lights')} ${lift('warm_pass')} ${lift('drawn_as')} ${lift('model_warm')} return model_warm;`)(
      THREE, { compile, render() {}, setRenderTarget: (t: unknown) => { into = t } }, scene, new THREE.PerspectiveCamera(), 'screen', () => 'linear', cfg, null) as (drawn: Set<unknown>, o: THREE.Object3D) => void
    const drawn = new Set<unknown>()
    warm(drawn, group)
    expect(made).toEqual([
      { into: 'screen', meshes: ['hull', 'deck', 'rail', 'chocks'], materials: ['steel', 'steel', 'net', 'steel'], lights: ['sun', 'lamp'] },
      { into: 'linear', meshes: ['hull', 'rail'], materials: ['MeshDepthMaterial', 'cut'], lights: ['caster', 'sun'] },
    ])
    expect([drawn.has(steel), drawn.has(net)]).toEqual([true, true]) // their images follow
    cfg.shadows = false
    warm(drawn, group)
    expect(made).toHaveLength(3)
  })

  it('takes as many small steps of a drone\'s a frame as there is time for, and one that asks for the frame ends it', () => {
    let now = 0
    const step = new Function('performance', 'ARRIVING', `${lift('work_step')} return work_step;`)({ now: () => now }, 4) as (work: Generator<boolean | undefined>) => boolean
    let taken = 0
    const work = (function* (): Generator<boolean | undefined> {
      for (let i = 0; i < 9; i++) { taken++; now += 1; yield }
      taken++
      yield true
      taken++
    })()
    const frames = []
    for (let done = false; !done; ) { done = step(work); frames.push([taken, done]) }
    expect(frames).toEqual([[4, false], [8, false], [10, false], [11, true]]) // out of time, twice; told to stop; and through
  })

  // Three finds a skinned shape's sphere as it draws it, by all its bones, and keeps it on what it was handed.
  it('has a skinned shape\'s sphere found once, however often it is lent', () => {
    const lent = new Function(`${lift('lent')} return lent;`)() as (o: object, changes: object) => { boundingSphere: unknown; visible: boolean }
    let found = 0
    const pilot = { isSkinnedMesh: true, visible: false, boundingSphere: null as unknown, computeBoundingSphere() { found++; this.boundingSphere = 'sphere' } }
    expect([lent(pilot, { visible: true }), lent(pilot, {})].map((o) => [o.boundingSphere, o.visible])).toEqual([['sphere', true], ['sphere', false]])
    expect(found).toBe(1)
  })

  it('starts once, when the flight is under way', () => {
    expect(source).toMatch(/if\(running&&!loading&&opening\.phase===\"open\"\)\{ if\(!views_asked\)\{ views_asked=true; arrivals\.add\(gas_ready,\(\)=>1\); arrivals\.add\(views_ready,\(\)=>1\); \} arrivals\.step\(ARRIVING\); \}/)
  })
})
