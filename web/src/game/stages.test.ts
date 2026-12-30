// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import nine from '../assets/aim9m.json'
import amraam from '../assets/aim120c.json'
import points from '../assets/fa18c.json'
import ship from '../assets/ford.json'
import { kit, takes } from './kit'

// Distance stages (#3): another aircraft is drawn in full, then as a merged
// medium model, a far silhouette and a dot as it shrinks on screen, and the
// carrier swaps to its far model, each at the sizes measured into its own data
// file. engine.ts cannot be imported (WebGL at module scope), so the functions
// are lifted from its text and run with stand-ins.
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), // AIR_ENGINE_SOURCE: a negative control's scratch copy
  'utf8'
)

// one function's whole text, from its keyword to its matching brace
function lift(name: string): string {
  const start = source.search(new RegExp(`(async )?function\\*? ${name}\\(`))
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  let depth = 0
  for (let i = source.indexOf('{', start); i < source.length; i++) {
    if (source[i] === '{') depth++
    else if (source[i] === '}' && --depth === 0)
      return source.slice(start, i + 1)
  }
  throw new Error(`${name} never closes`)
}
// a number the engine's text holds, the first group of pattern
function number(pattern: RegExp): number {
  const found = pattern.exec(source)?.[1]
  if (found === undefined) throw new Error(`${pattern} not found in engine.ts`)
  return Number(found)
}
function line(pattern: RegExp): string {
  const found = pattern.exec(source)?.[0]
  if (!found) throw new Error(`${pattern} not found in engine.ts`)
  return found
}
// each model's stage sizes, as stagemeasure.py measured them into its data file (reference pixels of its length)
type Sizes = { stages: Record<string, number> }
const measured = {
  jet: (points as unknown as Sizes).stages,
  carrier: (ship as unknown as Sizes).stages,
  aim9m: (nine as unknown as Sizes).stages,
  aim120c: (amraam as unknown as Sizes).stages,
}
// the stage machinery runs here on sizes of its own, each stage in use: a measured size may leave one unused (the
// jet's medium below its far); the carrier swaps at her own
const jet = { medium: 80, far: 8 }, rounds = { aim9m: { far: 80 }, aim120c: { far: 80 } }
const carrier = { far: measured.carrier.far }
const DOT = number(/\bDOT_LIMIT=([\d.]+)/), MARGIN = number(/\bSTAGE_MARGIN=([\d.]+)/)
// the distance at which length metres are pixels reference pixels long, at a 45-degree view
const distance = (length: number, pixels: number) => (length * 1080) / (2 * pixels * Math.tan((22.5 * Math.PI) / 180))
const LIMITS = `${line(/^const stage_cache=[^\n]*/m)}\n${lift('stage_limits')}`

type Part = { visible: boolean }
interface Stages {
  root: Part
  parts: Part[]
  albedo: THREE.Color
  airframe: Part
  up: Part
  down: Part
  burner: Part
  far: Part
  loadout: Part
}
interface Jet {
  gear?: number
  group: {
    visible: boolean
    position: THREE.Vector3
    userData: { stages: Stages; stage: number; hasModel: string }
  }
}
interface Harness {
  update_stages(): void
  stage_for(size: number, current: number, limits: number[]): number
  screen_size(length: number, distance: number): number
  limits: number[]
  jet: Jet
  posed: Jet[]
  dots(): THREE.Points | null
  pod(near: number): void
  carrier(far: unknown): void
  sail(x: number): void
  whole(on: boolean): void // her full model loaded, or still to come
  called: (() => Iterator<unknown>)[] // what the arrivals were asked for
  made: THREE.BufferGeometry[] // the shapes a speck was made of
  speck_limit: number
}

const part = () => ({ visible: true })
const staged = (): Stages => ({
  root: part(),
  parts: [part(), part()],
  albedo: new THREE.Color(0.27, 0.27, 0.27),
  airframe: part(),
  up: part(),
  down: part(),
  burner: part(),
  far: part(),
  loadout: part(),
})

// harness runs the stages over the bandit and, where given, the wrecks (#185)
function harness(wrecks: Jet[] = []): Harness {
  const stages = staged()
  return new Function(
    'THREE',
    'stages',
    'wrecks',
    'jet',
    'carrier',
    `${line(/^const STAGES=[^\n]*/m)}
    ${line(/^const DOT_SIZE=[^\n]*/m)}
    ${line(/^const CARRIER_KEEP=[^\n]*/m)}
    ${LIMITS}
    ${line(/^const _stage_eye=[^\n]*/m)}
    const D2R=Math.PI/180, camera={ fov:45, getWorldPosition:(v)=>v.set(0,0,0) }, scene={ add(){} };
    const sun={ color:new THREE.Color(1,1,1), intensity:2.4 }, sun_dir=new THREE.Vector3(0,1,0);
    const hemi={ color:new THREE.Color(1,1,1), groundColor:new THREE.Color(0.5,0.5,0.5), intensity:0.9 }, amb={ color:new THREE.Color(1,1,1), intensity:0.4 };
    const AIRCRAFT_MODELS={ fa18c:{ length:17.07, stages:jet } }, SHIP={ length:333, stages:carrier }, presenting=true, posed=[];
    const screen_point=(m,s)=>{ m.size=s; return m; }, apply_anim=(st)=>posed.push(st);
    let stage_dots=null, carrier_far=null, podded=Infinity; const pod_near=()=>podded;   // as near as a targeting pod shows a thing, m
    const bandit={ gear:1, group:{ visible:true, position:new THREE.Vector3(), userData:{ stages, stage:-1, hasModel:"fa18c" } } }, remotes=new Map();   // -1: freshly attached, as stages_attach leaves it
    ${lift('screen_size')}
    ${lift('stage_for')}
    ${lift('stage_show')}
    ${lift('dots_build')}
    ${line(/^const _stage_sky=[^\n]*/m)}
    const jets_other=()=>[...new Set([bandit,...remotes.values()])];
    ${lift('stage_pass')}
    let carrier_model={}; const CARRIER={ x:0, z:0, deckY:0 }, hand={ SHIP, loading:true }, ships_each=(f)=>f(hand), loading=false, ship_call=()=>{ throw new Error('a ship already there loaded again'); };
    ${line(/^const SHIP_FAR=[^\n]*/m)}
    const running=true, arrivals={ add:(begin)=>called.push(begin) }, called=[], with_ship=(b,f)=>f(b), speck=function*(shape){ yield; made.push(shape); return shape.clone(); }, SPECK=128, made=[];
    ${lift('ship_kept')}
    ${lift('ship_size')}
    ${lift('ship_stage')}
    ${lift('ship_shown')}
    const specks=new WeakMap(); ${lift('speck_arrive')}
    ${lift('update_stages')}
    return { update_stages, stage_for, screen_size, limits:stage_limits(AIRCRAFT_MODELS.fa18c,["medium","far"]), jet:bandit, posed, pod:(near)=>{ podded=near; }, dots:()=>stage_dots, carrier:(far)=>{ carrier_far=far; }, sail:(x)=>{ CARRIER.x=x; }, whole:(on)=>{ carrier_model=on?{}:null; }, called, made, speck_limit:SHIP_SPECK };`
  )(THREE, stages, wrecks, jet, carrier) as Harness
}

// the jet's stage with it placed at metres from the eye, which looks at 45 degrees
function at(h: Harness, metres: number) {
  h.jet.group.position.set(metres, 0, 0)
  h.update_stages()
  return ['full', 'medium', 'far', 'dot'][h.jet.group.userData.stage]
}
// where the jet is drawn in each stage: past its size's margin, between two sizes, and under the dot's
const FULL = distance(17.07, jet.medium * MARGIN * 1.2), MEDIUM = distance(17.07, Math.sqrt(jet.medium * jet.far)),
  FAR = distance(17.07, Math.sqrt(jet.far * DOT)), DOTTED = distance(17.07, DOT * 0.75)

describe('a jet with a wing torn off', () => {
  it('is drawn in full at every range short of a dot, as the distant models have both wings', () => {
    const h = harness()
    const hurt = h.jet as unknown as { shorn?: Record<string, boolean> }
    expect([MEDIUM, FAR, DOTTED].map((range) => at(h, range))).toEqual(['medium', 'far', 'dot'])
    for (const side of ['left', 'right']) {
      hurt.shorn = { [side]: true }
      expect([MEDIUM, FAR, DOTTED].map((range) => at(h, range))).toEqual(['full', 'full', 'dot'])
    }
    hurt.shorn = { left: false, right: false }
    expect(at(h, FAR)).toBe('far')
  })
})

describe('distance stages', () => {
  it('measures size on screen in reference pixels, 1/1080 of the view height, at the view the camera has', () => {
    const h = harness()
    // 17.07 m at 280 m fills 17.07/(2*280*tan 22.5°) of the 1080-pixel height
    expect(h.screen_size(17.07, 280)).toBeCloseTo(
      (17.07 * 1080) / (2 * 280 * Math.tan(Math.PI / 8)),
      9
    )
    expect(h.screen_size(17.07, 280)).toBeGreaterThan(79)
    expect(h.screen_size(17.07, 280)).toBeLessThan(80)
  })

  it("draws a jet in full down to its points file's medium size, medium to its far size, far to DOT_LIMIT, then a dot", () => {
    const h = harness()
    expect(jet.medium).toBeGreaterThan(jet.far * MARGIN)
    expect(jet.far).toBeGreaterThan(DOT * MARGIN)
    expect(h.limits).toEqual([jet.medium, jet.far, DOT])
    expect(at(h, FULL)).toBe('full')
    expect(at(h, MEDIUM)).toBe('medium')
    expect(at(h, FAR)).toBe('far')
    expect(at(h, DOTTED)).toBe('dot')
  })

  it("draws a jet a targeting pod looks at by how near the pod's field brings it, and leaves the eye its dot", () => {
    const h = harness()
    expect(at(h, DOTTED)).toBe('dot')
    h.pod(FULL)
    expect(at(h, DOTTED)).toBe('full')
    const dots = h.dots()!
    expect([dots.geometry.drawRange.count, dots.geometry.attributes.color.getW(0)]).toEqual([1, 1]) // as bright as from his own seat
    h.pod(Infinity)
    expect(at(h, DOTTED)).toBe('dot')
  })

  it('moves a jet back to a nearer stage only past a 15% margin, so it cannot flicker at a limit', () => {
    const h = harness(), l = h.limits
    expect(h.stage_for(jet.medium * 0.99, 0, l)).toBe(1) // shrinking: out of full at once
    expect(h.stage_for(jet.medium * 1.1, 1, l)).toBe(1) // growing: still medium within the margin
    expect(h.stage_for(jet.medium * 1.16, 1, l)).toBe(0) // and full past it
    expect(h.stage_for(DOT * 1.1, 3, l)).toBe(3)
    expect(h.stage_for(DOT * 1.16, 3, l)).toBe(2)
    expect(h.stage_for(jet.medium * 2, 3, l)).toBe(0) // a jump straight back to full
  })

  it('draws a model with no measured sizes in full at every range', () => {
    const h = harness(), limits = new Function(`${line(/^const STAGES=[^\n]*/m)}\n${LIMITS}\nreturn stage_limits`)()({ length: 17 }, ['medium', 'far'])
    expect(limits).toEqual([0, 0, DOT])
    for (const size of [1000, 1, 0.01]) expect(h.stage_for(size, 2, limits)).toBe(0)
  })

  it('shows each stage alone, the medium one with the gear part for where the gear is', () => {
    const h = harness()
    const s = h.jet.group.userData.stages
    const shown = () => ({
      parts: s.parts.every((p) => p.visible),
      root: s.root.visible,
      airframe: s.airframe.visible,
      up: s.up.visible,
      down: s.down.visible,
      far: s.far.visible,
      loadout: s.loadout.visible,
    })
    at(h, FULL)
    expect(shown()).toMatchObject({ parts: true, root: false })
    h.jet.gear = 1
    at(h, MEDIUM)
    expect(shown()).toEqual({
      parts: false,
      root: true,
      airframe: true,
      up: true,
      down: false,
      far: false,
      loadout: true,
    })
    h.jet.gear = 0
    at(h, MEDIUM)
    expect(shown()).toEqual({
      parts: false,
      root: true,
      airframe: true,
      up: false,
      down: true,
      far: false,
      loadout: true,
    })
    at(h, FAR)
    expect(shown()).toEqual({
      parts: false,
      root: true,
      airframe: false,
      up: false,
      down: false,
      far: true,
      loadout: false,
    })
    at(h, DOTTED)
    expect(shown()).toMatchObject({ parts: false, root: false })
  })

  it('poses the full model afresh as a jet comes back into full view, and not before', () => {
    const h = harness()
    at(h, MEDIUM)
    expect(h.posed).toHaveLength(0)
    at(h, FULL)
    expect(h.posed).toEqual([h.jet])
  })

  it('draws the dot at a fixed share of the view, in the jet colour under the light, fading out before its range', () => {
    const h = harness()
    at(h, 15000)
    const dots = h.dots()!
    expect(dots.geometry.drawRange.count).toBe(1)
    expect((dots.material as THREE.PointsMaterial).size).toBe(3) // POINT_HEIGHT pixels: screen_point keeps it 2 reference pixels
    expect((dots.material as THREE.PointsMaterial).sizeAttenuation).toBe(false)
    const colour = dots.geometry.attributes.color
    expect(colour.getW(0)).toBe(1)
    expect(colour.getX(0)).toBeGreaterThan(0)
    at(h, 22500) // inside the last 5 km before 25 km
    expect(h.dots()!.geometry.drawRange.count).toBe(1)
    expect(colour.getW(0)).toBeCloseTo(0.5, 9)
    at(h, 25500)
    expect(h.dots()!.geometry.drawRange.count).toBe(0)
    expect(h.dots()!.visible).toBe(false)
    h.jet.group.visible = false // a jet that is not there
    at(h, 15000)
    expect(h.dots()!.geometry.drawRange.count).toBe(0)
  })

  // A wreck the server collides the living with is an airframe like any other
  // at range: the full model close in, a dot far out, after the jets' dots.
  it('stages a wreck as it stages a jet, its dot after theirs', () => {
    const wreck: Jet = { gear: 1, group: { visible: true, position: new THREE.Vector3(18000, 0, 0), userData: { stages: staged(), stage: -1, hasModel: 'fa18c' } } }
    const h = harness([wreck])
    at(h, 15000)
    expect(h.dots()!.geometry.drawRange.count).toBe(2)
    expect(h.dots()!.geometry.attributes.position.getX(1)).toBe(18000)
    wreck.group.position.set(FULL, 0, 0)
    h.jet.group.visible = false
    at(h, 15000)
    expect(wreck.group.userData.stage).toBe(0)
    expect(h.dots()!.geometry.drawRange.count).toBe(0)
    expect(h.posed).toContain(wreck) // posed afresh coming back into full view, as a jet is
  })

  it("swaps the carrier to its far model under her ship file's far size and back past the margin, keeping the deck parts", () => {
    const h = harness()
    const near = [{ visible: true }, { visible: true }]
    const far = {
      group: Object.assign(new THREE.Group(), { visible: false }),
      near,
      far: false,
    }
    h.carrier(far)
    const place = (d: number) => {
      h.sail(d) // the stage reads where the ship is
      h.update_stages()
    }
    const limit = h.screen_size(333, 1) / carrier.far // the distance where the carrier is her far size long
    place(limit * 0.98)
    expect(far.far).toBe(false)
    place(limit * 1.02)
    expect(far).toMatchObject({ far: true, group: { visible: true } })
    expect(near.every((o) => !o.visible)).toBe(true)
    place(limit * 0.95) // inside the margin: still far
    expect(far.far).toBe(true)
    place(limit / 1.2)
    expect(far.far).toBe(false)
    expect(near.every((o) => o.visible)).toBe(true)
  })

  it('draws a far ship by its speck once it is small, made in flight once for every ship of her shapes, and never her own deck over the full one', () => {
    const h = harness(), paint = new THREE.MeshStandardMaterial()
    const [hull, deck] = [new THREE.BoxGeometry(), new THREE.BoxGeometry()]
    const model = () => {
      const group = new THREE.Group()
      for (const [name, shape] of [['far', hull], ['deck', deck]] as const) {
        const whole = new THREE.Mesh(shape, paint)
        whole.name = name
        whole.position.set(-170, -11, -51)
        whole.scale.setScalar(0.02)
        whole.renderOrder = 0.5
        group.add(whole)
      }
      group.updateMatrixWorld(true)
      return { group, near: [] as { visible: boolean }[], far: true, paired: false, small: undefined as boolean | undefined }
    }
    const far = model(), at = (size: number) => { h.sail(h.screen_size(333, 1) / size); h.update_stages() }
    const drawn = () => (far.group.children as THREE.Mesh[]).filter((o) => o.visible).map((o) => `${o.name} ${o.geometry === hull || o.geometry === deck ? 'whole' : 'speck'}`)
    h.carrier(far)
    h.whole(false)
    at(h.speck_limit * 1.6)
    expect(far.far).toBe(true)
    expect(h.called).toHaveLength(0) // not wanted yet
    h.whole(true)
    at(h.speck_limit * 0.9)
    at(h.speck_limit * 0.9)
    expect(h.called).toHaveLength(1) // asked for once
    expect(drawn()).toEqual(['far whole', 'deck whole']) // the far model until it is there
    const whole = (work: Iterator<unknown>) => { while (!work.next().done); }
    whole(h.called[0]())
    expect(h.made).toEqual([hull, deck])
    at(h.speck_limit * 0.9)
    expect(drawn()).toEqual(['far speck', 'deck speck'])
    const small = far.group.children[2] as THREE.Mesh
    expect([small.material, small.position.toArray(), small.scale.x, small.renderOrder, small.castShadow]).toEqual([paint, [-170, -11, -51], 0.02, 0.5, false])
    at(h.speck_limit * 1.05) // inside the margin: still the speck
    expect(drawn()).toEqual(['far speck', 'deck speck'])
    at(h.speck_limit * 1.2)
    expect(drawn()).toEqual(['far whole', 'deck whole'])
    // the full model in, whose deck is drawn from any distance
    far.paired = true
    at(h.speck_limit * 0.9)
    expect(drawn()).toEqual(['far speck'])
    // a sister ship shares the shapes, and what was made of them
    h.carrier(model())
    at(h.speck_limit * 0.9)
    whole(h.called[1]())
    expect(h.made).toHaveLength(2)
  })

})

describe('distance stages in the engine', () => {
  it('loads the stages after each airframe and hangs them on every other jet, never the ownship', () => {
    expect(source).toMatch(
      /fleet\[kind\]=\{ profile:exterior_profile\(fleet_exterior\[kind\]\) \};\n\t+void init_far_model\(kind\);/
    )
    expect(source).toMatch(/\n\tstages_attach\(g,kind\);\n\tairframe_show\(g,true\);/) // after the exterior is laid in the group
    expect(lift('stages_attach')).toMatch(
      /if\(g\.userData\.player\|\|!far\|\|far==="loading"\|\|\(!x&&!g\.userData\.drone\)\) return;/
    )
    expect(source).toMatch(/fa18c:\{ cockpit:true, far:fa18c_far_url, stages:fa18c_points\.stages, length:17\.07,/)
    expect(source).not.toMatch(/\n\t\tstages:\{/) // no frame of their own: they are cut from our model in its frame (#49)
  })

  it('hangs the stages where our model hangs, its store parts gathered apart from the airframe', () => {
    const run = new Function(
      'THREE',
      `const fleet_far={}, LAYER_MIRROR=3, AIRCRAFT_MODELS={ fa18c:{} };
      const stage_show=(g,i,gear)=>{ g.userData.shown=[i,gear]; };
      ${lift('stages_stores')}
      ${lift('stages_attach')}
      return { stages_attach, fleet_far };`
    )(THREE) as {
      stages_attach: (g: THREE.Group, kind: string) => void
      fleet_far: Record<string, THREE.Object3D>
    }
    const far = new THREE.Group()
    for (const name of ['airframe', 'up', 'down', 'burner', 'far', 'pylon_2', 'tank_5']) {
      const o = new THREE.Mesh()
      o.name = name
      far.add(o)
    }
    run.fleet_far.fa18c = far
    const g = new THREE.Group()
    const object = new THREE.Group()
    g.userData = { exterior: { object, points: { stores: ['pylon_2', 'tank_5', 'rack_7'] } } }
    run.stages_attach(g, 'fa18c')
    const s = g.userData.stages
    expect(s.holder.parent).toBe(g)
    expect(s.holder.position.toArray()).toEqual([0, 0, 0]) // at the group's origin: our model hangs in its true frame, the jet's, with no turn or scale
    expect(s.holder.quaternion.equals(new THREE.Quaternion())).toBe(true)
    expect(s.holder.scale.toArray()).toEqual([1, 1, 1])
    expect(s.root.parent).toBe(s.holder)
    expect(Object.keys(s.pieces).sort()).toEqual(['pylon_2', 'tank_5']) // a part the file lacks is left out
    expect(s.pieces.pylon_2.parent).toBe(s.loadout)
    expect(s.loadout.parent).toBe(s.root)
    expect(s.airframe.parent).toBe(s.root)
    expect(s.parts).toEqual([object])
    expect(g.userData.shown).toEqual([0, 1])
    // the player's own jet gets none
    const own = new THREE.Group()
    own.userData = { ...g.userData, player: true, stages: null }
    run.stages_attach(own, 'fa18c')
    expect(own.userData.stages).toBeNull()
  })

  it("gives the F/A-18C's distant models its paint's own gloss, or its sunlit top darkens as they take over", () => {
    const row = /\n\tfa18c:\{ cockpit:true[^\n]*?shine:(\{[^}]*\})/.exec(source)?.[1]
    const spec = { shine: row && new Function(`return ${row}`)() }
    const laid = new Function('THREE', 'spec', `${/\nfunction far_paint\([^\n]*/.exec(source)?.[0]}\n return far_paint(spec.shine)`)(THREE, spec)
    expect(laid).toMatchObject({ vertexColors: true, roughness: 0.61, metalness: 0.02 }) // the means of its surface map
  })
  it("reads each model's stage sizes from its own data file, as measured", () => {
    expect(kit('ford')).toMatchObject({ far: expect.stringContaining('ford-far'), stages: ship.stages })
    expect(lift('ship_stage')).toContain('stage_limits(SHIP,["far"])')
    expect(lift('stage_pass')).toContain('stage_limits(spec,["medium","far"])')
    expect(lift('round_stage')).toContain('stage_limits(points,[open>0?"open":"far"])')
    expect(source).toMatch(/MISSILE_POINTS=\{ aim9m:aim9m_points, aim120c:aim120c_points \}/)
    expect(source).not.toMatch(/STAGE_LIMITS|CARRIER_LIMIT/)
    // every model the engine stages carries each of its sizes, measured
    expect(Object.keys(measured.jet).sort()).toEqual(['far', 'medium'])
    for (const name of ['carrier', 'aim9m', 'aim120c'] as const) expect(Object.keys(measured[name]), name).toEqual(['far'])
    for (const [name, sizes] of Object.entries(measured))
      for (const [stage, size] of Object.entries(sizes)) expect(size, `${name} ${stage}`).toBeGreaterThan(0)
    // and the engine takes them as they are, the dot's last
    const limits = new Function(`${line(/^const STAGES=[^\n]*/m)}\n${LIMITS}\nreturn stage_limits`)()
    expect(limits({ stages: measured.jet }, ['medium', 'far'])).toEqual([measured.jet.medium, measured.jet.far, DOT])
  })

  it('retires the Distance LOD switch, dropping the value saved configs still carry', () => {
    expect(lift('sanitize_cfg')).toMatch(/\tdelete cfg\.lod;/)
    expect(source).not.toMatch(/\blod:true\b/)
  })

  it('retires the Exterior detail slider, which nothing read', () => {
    expect(lift('sanitize_cfg')).toMatch(/\tdelete cfg\.exterior_detail;/)
    expect(source.match(/exterior_detail/g)).toHaveLength(1)
  })

  it('picks the stages every presented frame and poses only jets drawn in full', () => {
    expect(source).toMatch(/\tupdate_stages\(\); drones_light\(\); update_papi\(ownship\.pos\);/)
    expect(source).toMatch(
      /if\(presenting&&!\(st\.group&&st\.group\.userData\.stage>0\)\) apply_anim\(st,dt\);/
    )
  })

  it('loads a ship far model outside carrier_model, placed as the full one on the same rig', () => {
    expect(lift('ship_dress')).toMatch(/carrier_model=grp; carrier_rig\.add\(grp\); ship_paired\(\);/)
    const far = lift('ship_far')
    expect(far).toMatch(/^function ship_far\(scene\)\{ const far=ship_group\(ship_copy\(scene\)\);/) // placed by the function that places the full one
    expect(far).toMatch(/carrier_rig\.add\(far\);/)
    expect(far).not.toMatch(/carrier_model\.add\(|grp\.add\(/)
    // drawn after her deck, which it stands on, and before the marks and the sea
    expect(far).toMatch(/if\(o\.isMesh&&!ship_kept\(o,far\)\) o\.renderOrder=SHIP_FAR_ORDER;/)
    const order = Number(/^const SHIP_FAR_ORDER=([\d.]+);/m.exec(source)![1])
    expect(order).toBeGreaterThan(0)
    expect(order).toBeLessThan(1)
  })

  it("takes a far ship's occlusion, her colours' fourth value, off the sky's light alone, where three takes the full model's", () => {
    expect(lift('ship_far')).toMatch(/ship_harm_receive\(mm\); ship_occlude\(mm\);/)
    const occlude = new Function(`const occlude_receivers = new WeakSet(); ${lift('ship_occlude')}; return ship_occlude`)() as (m: THREE.Material) => THREE.Material
    let before = 0
    const material = new THREE.MeshStandardMaterial()
    material.onBeforeCompile = () => void before++
    const shader = { fragmentShader: THREE.ShaderLib.physical.fragmentShader } as THREE.WebGLProgramParametersWithUniforms
    // once, though the ship and her deck share the material and each hands it over
    occlude(occlude(material)).onBeforeCompile(shader, null as never)
    expect(before).toBe(1)
    const term = '#ifdef USE_COLOR_ALPHA\n\treflectedLight.indirectDiffuse*=vColor.a;\n#endif'
    expect(shader.fragmentShader).toContain(`#include <aomap_fragment>\n${term}`)
    expect(shader.fragmentShader.replace(`\n${term}`, '')).toBe(THREE.ShaderLib.physical.fragmentShader)
    // the value would dim her whole colour if three let an opaque material's alpha through
    expect(THREE.ShaderChunk.color_fragment).toContain('diffuseColor *= vColor;')
    expect(THREE.ShaderChunk.opaque_fragment).toMatch(/#ifdef OPAQUE\s+diffuseColor\.a = 1\.0;/)
  })

  it("keeps an aircraft's far model out of the ships' program, and theirs out of its own", () => {
    const occlude = new Function(`const occlude_receivers = new WeakSet(); ${lift('ship_occlude')}; return ship_occlude`)() as (m: THREE.Material) => THREE.Material
    // worn as ship_harm_receive has it: by the text of its last change alone, three would take the two for one
    const worn = () => {
      const material = new THREE.MeshStandardMaterial(), own = material.onBeforeCompile
      material.onBeforeCompile = (shader, renderer) => own.call(material, shader, renderer)
      return occlude(material)
    }
    const plain = () => occlude(new THREE.MeshStandardMaterial())
    expect(plain().onBeforeCompile.toString()).toBe(worn().onBeforeCompile.toString())
    expect(plain().customProgramCacheKey()).not.toBe(worn().customProgramCacheKey())
    // and two of a kind still share one
    expect(plain().customProgramCacheKey()).toBe(plain().customProgramCacheKey())
    expect(worn().customProgramCacheKey()).toBe(worn().customProgramCacheKey())
    // nor is one with the term taken for one without
    expect(plain().customProgramCacheKey()).not.toBe(new THREE.MeshStandardMaterial().customProgramCacheKey())
  })

  it("draws a far model's own deck until the full model is there, and the full model's from then on", () => {
    const ship = (...names: string[]) => {
      const group = new THREE.Group()
      for (const name of names) {
        const node = new THREE.Group()
        node.name = name
        node.add(new THREE.Mesh()) // as the packer leaves a named node: its mesh in a child
        group.add(node)
      }
      return group
    }
    const full = ship('deck', 'deck_skirt', 'hull'), far = ship('far', 'deck')
    const shown = (group: THREE.Group) => group.children.filter((n) => n.children[0].visible).map((n) => n.name)
    const pair = (model: THREE.Group | null) =>
      new Function('carrier_model', 'carrier_far', `${line(/^const CARRIER_KEEP=[^\n]*/m)}\n${lift('ship_kept')}${lift('ship_paired')} ship_paired(); return carrier_far.near.length;`)(
        model, { group: far, near: [], far: true }
      )
    expect(pair(null)).toBe(0)
    expect(shown(far)).toEqual(['far', 'deck'])
    expect(pair(full)).toBe(1)
    expect(shown(far)).toEqual(['far'])
    expect(shown(full)).toEqual(['deck', 'deck_skirt'])
  })

  // The ships at sea in flight: the one his aircraft can land on comes in full at once, any other as he nears her.
  it("has the pilot's own ship come in full from the start, and another when she is near enough to be drawn in it", () => {
    const run = (o: { distance: number; far?: boolean; loaded?: boolean; shown?: boolean; own?: boolean; lands?: boolean; loading?: boolean; again?: number; lost?: boolean; podded?: number }) =>
      new Function('o', `const asked=[], full={ visible:true };
        const SHIP={ length:300, far:o.far===false?undefined:"far.glb" }, CARRIER={ x:0, z:0, deckY:0 }, _stage_eye={ distanceTo:()=>o.distance }, _carrier_at={ set(){ return this; } }, running=true;
        ${/\nconst SHIP_FAR=[^\n]*/.exec(source)![0]}
        const arrivals={ add(){} }; ${lift('ship_shown')}
        const DOT_LIMIT=2.5, screen_size=(length,d)=>length*2000/d, stage_for=(size,was,limits)=>size<limits[0]?1:0, stage_limits=()=>null;
        const ship_call=(b)=>{ asked.push("full"); }, init_carrier_far=(b)=>{ asked.push("far"); }, ship_own=()=>!!o.lands, pod_near=()=>o.podded??Infinity, loading=!!o.loading, performance={ now:()=>1000 };
        const carrier_model=o.loaded?full:null, carrier_far=o.far===false?null:{ far:!!o.shown, group:{ visible:!!o.shown }, near:[full] };
        const b={ SHIP, loading:!!o.loaded, again:o.again??0, far_lost:!!o.lost }, home=o.own?b:{ SHIP, loading:false }, sailing=[{ SHIP },b,{ SHIP:{} }];
        ${lift('ship_size')}${lift('ship_stage')}${lift('ship_load')}
        ship_stage(b); const near=asked.splice(0); ship_load(); return { near, asked, far:carrier_far&&carrier_far.group.visible, full:full.visible };`)(o) as {
        near: string[]; asked: string[]; far: boolean | null; full: boolean
      }
    // drawn far while the full one is not there, whatever her range, and it is asked for only as she nears
    expect(run({ distance: 200000 })).toMatchObject({ near: [], far: true })
    expect(run({ distance: 20000 })).toMatchObject({ near: ['full'], far: true })
    // both there: the full one near, the far one far off
    expect(run({ distance: 20000, loaded: true, shown: true })).toMatchObject({ near: [], far: false, full: true })
    expect(run({ distance: 200000, loaded: true })).toMatchObject({ near: [], far: true, full: false })
    // as near as his targeting pod brings her
    expect(run({ distance: 200000, podded: 20000 })).toMatchObject({ near: ['full'], far: true })
    expect(run({ distance: 200000, loaded: true, shown: true, podded: 20000 })).toMatchObject({ near: [], far: false, full: true })
    // a ship without a far model is loaded in full within reach of her
    expect(run({ distance: 40000, far: false }).near).toEqual([])
    expect(run({ distance: 25000, far: false }).near).toEqual(['full'])
    expect(run({ distance: 25000, lost: true }).near).toEqual(['full'])
    // his own at any range, where his aircraft can land on her; nothing behind the loading page, nor soon after one that failed
    expect(run({ distance: 200000, own: true, lands: true }).near).toEqual(['full'])
    expect(run({ distance: 200000, own: true }).near).toEqual([])
    expect(run({ distance: 200000, own: true, lands: true, loading: true }).near).toEqual([])
    expect(run({ distance: 200000, own: true, lands: true, again: 2000 }).near).toEqual([])
    expect(run({ distance: 200000, own: true, lands: true, again: 900 }).near).toEqual(['full'])
    // and behind the loading page every far model there is
    expect(run({ distance: 200000 }).asked).toEqual(['far', 'far'])
  })

  // What the loading page waits for of the ships: her he starts by in full, and of the rest their far models.
  it('opens a flight aboard a ship once she is in, and any other once every far model has come or been given up', () => {
    const run = (start: string, ships: { settled: boolean; model?: boolean }[]) =>
      new Function('start', 'ships', `const asked=[], sailing=ships.map((s,i)=>({ i, SHIP:{ far:"far.glb" }, far_settled:s.settled, carrier_model:s.model?{}:null, loading:false })), home=sailing[0], hand=null, carrier_model=null;
        const start_aboard=(s)=>s==="carrier", mission_start=()=>start, init_carrier_model=(b)=>{ asked.push(b.i); b.loading=true; return Promise.resolve(); }, load_failed=()=>{};
        ${lift('ships_ready')} return [ships_ready(), ships_ready(), asked];`)(start, ships)
    expect(run('air', [{ settled: true }, { settled: false }])).toEqual([false, false, []])
    expect(run('air', [{ settled: true }, { settled: true }])).toEqual([true, true, []])
    expect(run('carrier', [{ settled: true }, { settled: true }])).toEqual([false, false, [0]]) // asked for once
    expect(run('carrier', [{ settled: true, model: true }, { settled: false }])).toEqual([false, false, [0]])
    expect(run('carrier', [{ settled: true, model: true }, { settled: true }])).toEqual([true, true, [0]])
  })

  it("is the pilot's own where his aircraft can land on her", () => {
    const own = (airframe: object, ship: object) => new Function('airframe', 'own_aircraft', 'ship_takes', 'home', `${lift('ship_own')} return ship_own();`)(() => airframe, () => 'x', takes, { SHIP: ship })
    const wires = { landing: { wires: [1, 2, 3] } }, deck = { takeoff: {} }
    expect([own({ carrier: true, hook: true }, wires), own({ carrier: true, hook: true }, deck), own({ carrier: true, hook: false }, deck), own({ carrier: false, hook: true }, wires)]).toEqual([true, false, true, false])
  })

  // A ship who comes in flight: fetched, dressed a step at a time, and asked for again a while after a failure.
  it('brings a full ship in a step at a time, and asks again a while after one that did not come', async () => {
    let settle: { come: (v: unknown) => void; fail: (e: Error) => void } | null = null
    const warned = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const steps: string[] = []
    const arrive = new Function('ship_fetched', 'ship_dress', 'performance', `${/\nconst SHIP_AGAIN=[^\n]*/.exec(source)![0]}\n${lift('ship_arrive')} return ship_arrive;`)(
      () => new Promise((come, fail) => (settle = { come, fail })),
      function* (_: unknown, file: string, marks: string, flown: boolean) { steps.push(`${file} ${marks} ${flown}`); yield; steps.push('dressed') },
      { now: () => 5000 }
    ) as (b: object) => Generator<unknown>
    const ship = { loading: true, again: 0 }
    const work = arrive(ship)
    expect([work.next().value, work.next().value]).toEqual([true, true]) // waiting on her download
    settle!.come(['file', 'marks'])
    await Promise.resolve()
    expect(work.next()).toEqual({ value: undefined, done: false })
    expect(steps).toEqual(['file marks true'])
    expect(work.next().done).toBe(true)
    expect(steps).toEqual(['file marks true', 'dressed'])
    expect(ship).toEqual({ loading: true, again: 0 }) // never asked for again
    const lost = arrive(ship)
    lost.next()
    settle!.fail(new Error('HTTP 503'))
    await new Promise((r) => setTimeout(r, 0))
    expect(lost.next().done).toBe(true)
    expect(ship).toEqual({ loading: false, again: 35000 })
    expect(warned).toHaveBeenCalledTimes(1)
    warned.mockRestore()
  })

  it("has another jet's model ready to draw before it is worn, in its turn while a flight is on", async () => {
    const run = (loading: boolean) => {
      const log: string[] = [], queue: { begin: () => Generator<unknown>; away: () => number }[] = []
      const dress = new Function('log', 'queue', `const STANDARD='fa18c', loading=${loading}, running=true, fleet={}, fleet_lost=new Set(), fleet_exterior={}, camera={ position:{ distanceTo:(p)=>p } };
        const jet_kind=(k)=>k, arrivals={ add:(begin,away)=>queue.push({ begin, away }) }, apply_model_to=(g,k)=>{ g.userData.hasModel=true; log.push('worn '+k); };
        const init_external_model=async(k)=>{ log.push('fetched '+k); fleet[k]=true; fleet_exterior[k]={ proto:k }; };
        function* model_ready(o){ log.push('readying '+o); yield; log.push('ready '+o); }
        ${lift('jet_dress')}\n${lift('jet_arrive')} return jet_dress;`)(log, queue) as (g: object, kind: string, worn: () => void) => void
      dress({ userData: {}, position: 700 }, 'j20', () => log.push('hung'))
      return { log, queue }
    }
    const settled = () => new Promise((r) => setTimeout(r, 0))
    const { log, queue } = run(false)
    expect([log, queue.length, queue[0].away()]).toEqual([[], 1, 700])
    const work = queue[0].begin()
    expect(work.next().value).toBe(true) // waiting on its download
    await settled()
    work.next()
    expect(log).toEqual(['fetched j20', 'readying j20'])
    expect(work.next().done).toBe(true)
    expect(log).toEqual(['fetched j20', 'readying j20', 'ready j20', 'worn j20', 'hung'])
    const early = run(true) // the loading page readies everything itself
    await settled()
    expect([early.log, early.queue.length]).toEqual([['fetched j20', 'worn j20', 'hung'], 0])
  })

  it('dresses a lot of parked aircraft in its turn, once he is near enough to see it', () => {
    const queue: { begin: () => Generator<unknown>; away: () => number }[] = []
    const run = new Function('queue', `const running=true, playback=null, MULTIPLAYER=true, playback_clock=0, _lot_eye={}, shade={ parked(){} }; let lot_replayed=null, away=30000, dressing=0;
      const l={ lot:{ names:['fa18c'], stands:[], middle:0, look:()=>false } }, lots=[l], lot_lay=()=>{}, lot_moor=()=>true, lot_ship=()=>null, lot_eye=()=>({ distanceTo:()=>away }), screen_size=()=>1;
      const arrivals={ add:(begin,away)=>queue.push({ begin, away }) }; function* lot_dress(){ dressing++; yield; }
      ${/\nconst LOT_MAP=[^\n]*/.exec(source)![0]}\n${lift('lot_frame')}\n${lift('lot_arrive')} return { l, frame(at){ away=at; lot_frame(); }, dressing:()=>dressing };`)(queue) as { l: { ready?: boolean }; frame(at: number): void; dressing(): number }
    run.frame(30000)
    expect(queue).toHaveLength(0)
    run.frame(9000); run.frame(8000)
    expect([queue.length, queue[0].away(), run.dressing()]).toEqual([1, 8000, 0]) // asked for once, and nothing done until its turn
    const work = queue[0].begin()
    work.next()
    expect([run.dressing(), run.l.ready]).toEqual([1, undefined])
    expect(work.next().done).toBe(true)
    run.frame(7000)
    expect([run.l.ready, queue.length]).toEqual([true, 1])
  })

  it('ships the stages the engine names and a carrier far model without the deck parts or images', () => {
    const json = (path: string) => {
      const bytes = readFileSync(fileURLToPath(new URL(path, import.meta.url)))
      const length = bytes.readUInt32LE(12)
      return JSON.parse(bytes.subarray(20, 20 + length).toString('utf8'))
    }
    const jet = json('../assets/fa18c-far.glb')
    const stores = (points as { points: { stores: string[] } }).points.stores
    expect(
      jet.nodes
        .map((n: { name?: string }) => n.name)
        .filter(Boolean)
        .sort()
    ).toEqual(['airframe', 'burner', 'down', 'far', 'up', ...stores].sort()) // every store part the loadout can show
    for (const mesh of jet.meshes)
      expect(Object.keys(mesh.primitives[0].attributes)).toContain('COLOR_0')
    const rounds = json('../assets/rounds-far.glb')
    expect(
      rounds.nodes
        .map((n: { name?: string }) => n.name)
        .filter(Boolean)
        .sort()
    ).toEqual(['aim120c', 'aim9m', 'aim9x'])
    for (const mesh of rounds.meshes)
      expect(Object.keys(mesh.primitives[0].attributes)).toContain('COLOR_0')
    // the carrier's deck parts, which a far model would leave out, by the names the engine keeps
    const ship = json('../assets/ford.glb')
    const keep = new RegExp(/CARRIER_KEEP=\/(.*?)\/;/.exec(source)![1])
    const kept = ship.nodes.map((n: { name?: string }) => n.name).filter((n: string) => keep.test(n))
    expect(kept.sort()).toEqual(['deck', 'deck_skirt', 'deck_underside'])
  })
})

// A flying round (#49): its full model up close, its distant stage (rounds-far.glb) from its own far size down to
// DOT_LIMIT, and past that only its trail, on the jets' margin.
describe('a round in flight is drawn at its distance stage', () => {
  function harness(loaded = true) {
    return new Function(
      'THREE',
      'loaded',
      'rounds',
      `${line(/^const STAGES=[^\n]*/m)}
      ${LIMITS}
      const camera={ fov:45 }, D2R=Math.PI/180;
      const MISSILE_POINTS={ aim9m:{ points:{ length:2.8702 }, stages:rounds.aim9m }, aim120c:{ points:{ length:3.6576 }, stages:rounds.aim120c } };
      const cfg={ shadows:false }, rounds_far={};
      ${lift('round_far')}
      if(loaded) for(const name of ["aim9m","aim120c"]){ const file=new THREE.Group(), part=new THREE.Mesh(); part.name=name; file.add(part); round_far(name,file,null); }
      ${lift('screen_size')}
      ${lift('stage_for')}
      ${lift('round_stage')}
      return round_stage;`
    )(THREE, loaded, rounds) as (group: THREE.Group, range: number) => void
  }
  // a holder dressed as weapons.ts dress() leaves it
  function holder(round: string) {
    const group = new THREE.Group()
    const model = new THREE.Group()
    group.add(model)
    group.userData = { round, model }
    return group
  }
  const range = distance
  const nine = rounds.aim9m.far, amraam = rounds.aim120c.far
  const distant = (g: THREE.Group) => g.children.find((c) => c.userData.far)
  const shown = (g: THREE.Group) => [g.userData.model.visible, distant(g)?.visible ?? null]

  it("draws its full model down to its own file's far size, its distant stage to DOT_LIMIT, and nothing past that", () => {
    const stage = harness()
    const g = holder('aim9m')
    stage(g, range(2.8702, nine * 1.5))
    expect(shown(g)).toEqual([true, false])
    stage(g, range(2.8702, nine * 0.9))
    expect(shown(g)).toEqual([false, true])
    expect(distant(g)!.name).toBe('aim9m') // in the holder, so it flies in the round's own frame
    stage(g, range(2.8702, DOT * 1.1))
    expect(shown(g)).toEqual([false, true])
    stage(g, range(2.8702, DOT * 0.5))
    expect(shown(g)).toEqual([false, false])
  })

  it('keeps its full model as far as its distant stage goes, once the booster that stage has is gone', () => {
    const stage = harness()
    const g = holder('aim9m')
    g.userData.bare = { exit: [0, 0, 0] }
    const seen = [nine * 1.5, nine * 0.9, DOT * 1.1, DOT * 0.5].map((size) => (stage(g, range(2.8702, size)), shown(g)))
    expect(seen).toEqual([[true, false], [true, false], [true, false], [false, false]])
  })

  it('comes back to its full model only past the 15% margin', () => {
    const stage = harness()
    const g = holder('aim120c')
    stage(g, range(3.6576, amraam * 0.5))
    stage(g, range(3.6576, amraam * 1.1))
    expect(shown(g)).toEqual([false, true])
    stage(g, range(3.6576, amraam * 1.2))
    expect(shown(g)).toEqual([true, false])
  })

  it('swaps its distant stage when the pool slot is dressed as the other kind', () => {
    const stage = harness()
    const g = holder('aim9m')
    stage(g, range(2.8702, nine * 0.9))
    const held = distant(g)!
    g.userData.round = 'aim120c'
    stage(g, range(3.6576, amraam * 0.9))
    expect(held.parent).toBeNull()
    expect(distant(g)!.name).toBe('aim120c')
    expect(g.children.filter((c) => c.name === 'aim9m' || c.name === 'aim120c')).toHaveLength(1)
  })

  it('keeps its full model at every range until the distant stage has loaded', () => {
    const stage = harness(false)
    const g = holder('aim9m')
    stage(g, range(2.8702, 1))
    expect(shown(g)).toEqual([true, null])
  })

  it('stages every round the engine flies, at the range its flame is drawn at', () => {
    expect(lift('round_judge')).toContain('const range=camera.position.distanceTo(group.position); if(burning) round_flame(group,exit,motor_seen(range)); round_stage(group,range,open);')
    expect(source.match(/round_stage\(/g)).toHaveLength(4) // its own head, round_judge's, and those of a store carried and of one jettisoned: nothing judges a round as it steps (#314)
    expect(source.match(/round_flame\(/g)).toHaveLength(2)
  })

  // The weapon view (#315) rides 25 m behind a round, and a frame's steps carry an AIM-120 at 1,000 m/s a whole 50 ms
  // frame, 50 m, before the camera moves: judged from where the eye stood last frame it is 75 m off, its distant stage
  // (64 px), and back at its model once the eye catches up, every frame (#314). The frame's own lines from the steps to
  // the ocean's run here, the camera moved as update_camera moves it.
  it('judges a round by the camera as this frame draws it, after the camera has moved', () => {
    const start = source.indexOf('\t\tif(!game_paused) forecast_frame();'), end = source.indexOf('\tif(ocean){ ocean.position.x=camera.position.x;')
    expect(start).toBeGreaterThan(0)
    expect(end).toBeGreaterThan(start)
    const frame = source.slice(start, end)
    const run = new Function(
      'THREE',
      'round',
      'dart',
      'rounds',
      `${line(/^const STAGES=[^\n]*/m)}
      ${LIMITS}
      const camera={ fov:45, position:new THREE.Vector3(-25,3000,0), updateProjectionMatrix:()=>{} }, cockpit_cam={ fov:45, updateProjectionMatrix:()=>{} }, D2R=Math.PI/180;
      const MISSILE_POINTS={ aim9m:{ points:{ length:2.8702 }, stages:rounds.aim9m }, aim120c:{ points:{ length:3.6576 }, stages:rounds.aim120c } }, MOTOR_EXIT={ "9m":-1.4732, "120c":-1.63576 };
      const held=(name)=>{ const g=new THREE.Group(); g.name=name; g.userData.far=true; g.add(new THREE.Mesh()); return g; }, rounds_far={ aim9m:held("aim9m"), aim120c:held("aim120c") };
      const ranges=[], bombs=new Map(), falling=[], motor_seen=(range)=>range, round_flame=(group,exit,range)=>ranges.push([group.userData.round,exit,range]), billows_fill=()=>0, streaks_fill=n=>n, wreckage={ draw:()=>{} }, fires={ present:()=>ranges.push('present') }, blasts_shine=()=>ranges.push('shine'); let _live_particles=0;
      const audio_motor=()=>{}, _nose_heard=new THREE.Vector3(), playback=null, sim_time=0;
      const missiles=[round, { active:false, mesh:{ position:new THREE.Vector3() } }], darts_pool=[dart, { mesh:{ visible:false } }], fox3_pool=[];
      const arrivals={ step:()=>{} }, ARRIVING=4, loading=false, opening={ phase:"open" }, views_asked=true;
      let running=true, game_paused=false, zoom_wheel=0, view_zoom=1, zoom_target=1, dt=0.05;
      const cfg={ view:"weapon" }, forecast_frame=()=>{}, weapon_look=()=>{}, view_field=()=>45, sea_advance=()=>{}, menu_backdrop=()=>{}, tankers_frame=()=>{}, lot_frame=()=>{};
      const update_camera=()=>camera.position.set(round.mesh.position.x-25,3000,0);
      ${['screen_size', 'stage_for', 'round_stage', 'rounds_frame', 'round_judge'].map(lift).join('\n')}
      round_stage(round.mesh,25); round_stage(dart.mesh,25);   // last frame: drawn whole, 25 m behind
      round.mesh.position.x+=50;   // this frame's steps
      if(running){ ${frame}
      return ranges;`
    )
    const round = { active: true, kind: '120c', motor: true, mesh: holder('aim120c') },
      dart = { motor: false, mesh: holder('aim9m') }
    round.mesh.position.set(0, 3000, 0)
    dart.mesh.position.set(-5, 3000, 0)
    dart.mesh.visible = true
    const ranges = run(THREE, round, dart, rounds) as [string, number, number][]
    expect(shown(round.mesh)).toEqual([true, false])
    expect(ranges).toEqual([
      ['aim120c', -1.63576, 25], // the other's motor is out
      'present', 'shine', // and its light with its flame, for this picture
    ])
  })
})

// A store hung on another jet, let go or jettisoned is in a holder of its own (store_held), which draws its model or
// its distant stage by the size it shows, whatever the jet's own stage.
describe('a store is drawn at its own distance stage', () => {
  interface Stores {
    store_held(kind: string, proto: THREE.Object3D): THREE.Group
    round_stage(group: THREE.Object3D, range: number, open?: number): void
    stage_pass(list: object[], n: number, pos: null, col: null): number
    rounds_frame(): void
    bombs: Map<number, object>
    falling: { piece: THREE.Object3D }[]
    flames: string[]
  }
  const FAR = 4, OPEN = 7, RACK = 3, LENGTH = 2
  function engine(jet_stage = 0): Stores {
    return new Function(
      'THREE',
      'jet_stage',
      `${line(/^const STAGES=[^\n]*/m)}
      ${LIMITS}
      const pod_near=()=>Infinity, camera={ fov:45, position:new THREE.Vector3() }, D2R=Math.PI/180, cfg={ shadows:false }, _stage_eye=camera.position, DOT_RANGE=1e6, AIRCRAFT_MODELS={ fa18c:{ length:17.07, stages:{ medium:2, far:1 } } }, presenting=false;
      const MISSILE_POINTS={ bomb:{ points:{ length:${LENGTH} }, stages:{ far:${FAR}, open:${OPEN} } }, tail:{ points:{ length:${LENGTH} }, stages:{ far:${FAR} } }, rack:{ points:{ length:${LENGTH} }, stages:{ far:${RACK} } } }, MOTOR_EXIT={}, round_kinds={}, rounds_far={};
      const audio_motor=()=>{}, _nose_heard=new THREE.Vector3(), playback=null, sim_time=0, missiles=[], darts_pool=[], fox3_pool=[], bombs=new Map(), falling=[], flames=[], motor_seen=(range)=>range, round_flame=(group)=>flames.push(group.userData.round), stage_show=(g,i)=>{ g.userData.stage=i; };
      ${['round_far', 'store_held', 'screen_size', 'round_stage', 'stage_pass', 'rounds_frame', 'round_judge'].map(lift).join('\n')}
      ${lift('stage_for').replace('function stage_for(', 'function stage_judged(')}
      for(const name of ["bomb","bomb_open","tail","rack"]){ const file=new THREE.Group(), part=new THREE.Mesh(); part.name=name; file.add(part); round_far(name,file,null); }
      return { store_held, round_stage, stage_pass, rounds_frame, bombs, falling, flames };
      function stage_for(size,current,limits){ return limits.length===3?jet_stage:stage_judged(size,current,limits); }   // the jet's own stage is the test's to say`
    )(THREE, jet_stage) as Stores
  }
  const far = (size: number) => distance(LENGTH, size)
  const shown = (g: THREE.Object3D) => g.children.filter((c) => c.visible && !c.userData.round).map((c) => c.name)

  it('by its own size, and stays as its distant stage past the size a missile goes at, with no smoke to mark it', () => {
    const e = engine(), g = e.store_held('bomb', new THREE.Mesh())
    const seen = [FAR * 1.5, FAR * 0.9, FAR * 1.1, FAR * 1.2, DOT * 0.1].map((size) => (e.round_stage(g, far(size)), shown(g)[0]))
    expect(seen).toEqual(['full', 'bomb', 'bomb', 'full', 'bomb'])
  })
  it('as a copy leaving the jet does, by the stage it hung at', () => {
    const e = engine(), g = e.store_held('bomb', new THREE.Mesh())
    e.round_stage(g, far(FAR * 0.9))
    const copy = g.clone(true)
    e.round_stage(copy, far(FAR * 1.5))
    expect([shown(copy), shown(g), copy.children.length]).toEqual([['full'], ['bomb'], 2]) // its own, and the one hung still the jet's
  })
  it('in full as its tail or wings open, and then by the size of the stage that has them out', () => {
    const e = engine(), g = e.store_held('bomb', new THREE.Mesh())
    const seen = [[FAR * 0.9, 0], [FAR * 0.9, 0.5], [OPEN * 1.5, 1], [OPEN * 0.9, 1], [OPEN * 0.9, 0]].map(([size, open]) => (e.round_stage(g, far(size), open), shown(g)))
    expect(seen).toEqual([['bomb'], ['full'], ['full'], ['bomb_open'], ['full']])
    const without = e.store_held('tail', new THREE.Mesh())
    e.round_stage(without, far(FAR * 0.9))
    e.round_stage(without, far(FAR * 0.9), 1)
    expect(shown(without)).toEqual(['full']) // no stage of its own with them out: never the one with them shut
  })
  it('by how far it says itself that it is open, as a pod of rockets does, and its copy too', () => {
    const e = engine(), g = e.store_held('bomb', new THREE.Mesh())
    const seen = [0, 0.4, 1].map((open) => {
      g.userData.open = open
      const copy = g.clone(true)
      return [g, copy].map((one) => (e.round_stage(one, far(FAR * 0.9)), shown(one)[0]))
    })
    expect(seen).toEqual([['bomb', 'bomb'], ['full', 'full'], ['bomb_open', 'bomb_open']])
  })
  it('on another jet drawn in full, each store by itself and those on a rack whether or not the rack is', () => {
    const jet = (e: Stores) => {
      const rack = e.store_held('rack', new THREE.Mesh()), bomb = e.store_held('bomb', new THREE.Mesh()), folded = e.store_held('bomb', new THREE.Mesh()), spent = e.store_held('bomb', new THREE.Mesh())
      rack.add(bomb)
      spent.visible = false
      const group = new THREE.Group(), nodes = { rack, bomb, folded, spent }
      group.position.set(far((FAR + RACK) / 2), 0, 0)
      group.userData = { stage: 0, stages: { parts: [1] }, exterior: { rounds: [...Object.keys(nodes).map((name) => ({ name, folded: name === 'folded' })), { name: 'gone' }] } }
      e.stage_pass([{ group, racks: { nodes } }], 0, null, null)
      return Object.values(nodes).map((node) => shown(node)[0])
    }
    expect(jet(engine())).toEqual(['full', 'bomb', 'full', 'full'])
    expect(jet(engine(1))).toEqual(['full', 'full', 'full', 'full']) // its model is hidden, and what hangs on it
  })
  it('falling, with or without a motor, and jettisoned with what hangs on it', () => {
    const e = engine(), at = (size: number) => new THREE.Vector3(far(size), 0, 0)
    const dropped = e.store_held('bomb', new THREE.Mesh()), burning = e.store_held('bomb', new THREE.Mesh()), opened = e.store_held('bomb', new THREE.Mesh())
    for (const g of [dropped, burning, opened]) g.position.copy(at(FAR * 1.5))
    e.bombs.set(1, { piece: dropped }).set(2, { piece: burning, lit: true, burns: true }).set(3, { piece: opened, open: 1 }).set(4, { piece: null })
    const rack = e.store_held('rack', new THREE.Mesh()), bomb = e.store_held('bomb', new THREE.Mesh())
    rack.add(bomb)
    rack.position.copy(at((FAR + RACK) / 2))
    e.falling.push({ piece: rack }, { piece: new THREE.Mesh() }) // a tank falls too, with no stage
    e.rounds_frame()
    expect([dropped, burning, opened, rack, bomb].map((g) => shown(g)[0])).toEqual(['full', 'full', 'bomb_open', 'full', 'bomb'])
    dropped.position.copy(at(FAR * 0.9))
    e.rounds_frame()
    expect(shown(dropped)).toEqual(['bomb'])
    expect(e.flames).toEqual(['bomb', 'bomb'])
  })
})
