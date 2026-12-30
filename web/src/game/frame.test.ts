// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'

// What a frame leaves out: work whose result nobody sees, or that it has done
// already. engine.ts cannot be imported (WebGL at module scope): what is tested
// is lifted out.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.search(new RegExp(`(?<=\\n)(?:function\\*? ${name}\\(|const ${name}=)`))
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start), end = /\n(?=[^\s}])/.exec(rest.slice(1))
  return ts.transpileModule(end ? rest.slice(0, end.index + 1) : rest, { compilerOptions: { target: ts.ScriptTarget.ES2022 } }).outputText
}
// the frame's steps, each of which must be found after the one before
function order(...steps: string[]): void {
  const frame = lift('render_frame')
  let at = -1
  for (const step of steps) {
    const next = frame.indexOf(step, at + 1)
    expect(next, step).toBeGreaterThan(at)
    at = next
  }
}

describe('the world behind the cockpit', () => {
  const ready = (o: { seated?: boolean; off?: boolean; shown?: boolean; parts?: number }) => {
    const camera = new THREE.PerspectiveCamera(), cockpit_cam = new THREE.PerspectiveCamera(), group = { visible: o.shown ?? true }
    camera.position.set(1, 2, 3); camera.quaternion.set(0, 1, 0, 0)
    const stood: unknown[] = []
    const covered = new Function('COVER_OFF', 'ownship', 'camera', 'cockpit_cam', 'cover', `${lift('cover_ready')} return cover_ready(${o.seated ?? true});`)(
      !!o.off, { group }, camera, cockpit_cam, { stand: (root: unknown, view: THREE.Camera) => { stood.push(root, new THREE.Vector3().setFromMatrixPosition(view.matrixWorld).toArray(), view.quaternion.toArray()); return o.parts ?? 3 } }) as boolean
    return { covered, stood, group }
  }

  it('is left out where the jet\'s solid parts stand, seen from where the cockpit pass will be', () => {
    const { covered, stood, group } = ready({})
    expect(covered).toBe(true)
    expect(stood).toEqual([group, [1, 2, 3], [0, 1, 0, 0]])
    expect(ready({ parts: 0 }).covered).toBe(false)
    for (const o of [{ seated: false }, { off: true }, { shown: false }]) expect(ready(o), JSON.stringify(o)).toMatchObject({ covered: false, stood: [] })
  })

  it('has them laid in the target the world is drawn into, cleared for them and not again', () => {
    const calls: unknown[] = [], renderer = { autoClear: true }
    new Function('renderer', 'cover', 'cockpit_cam', `${lift('cover_lay')} cover_lay();`)(renderer, { lay: (r: typeof renderer, view: string) => calls.push(view, r.autoClear) }, 'seat')
    expect(calls).toEqual(['seat', true])
    expect(renderer.autoClear).toBe(false)
    const world = 'renderer.setRenderTarget(frame_target); if (covered) cover_lay(); renderer.render(scene, camera);'
    const frame = lift('render_frame').replace(/\s+/g, ' ')
    expect(frame.split(world)).toHaveLength(3) // under clouds and clear
    // and the next passes clear what they are drawn into
    expect(frame).toMatch(/renderer\.render\(comp_scene, fs_cam\); renderer\.autoClear = true;/)
    expect(frame).toMatch(/flames: true \}, vapour_seen\); renderer\.autoClear = true;/)
  })

  it('is judged by the cockpit as it stands this frame: its controls moved first, and nothing of it by the light', () => {
    order('pit_new_pose();', 'place(scene);', 'cover_ready(pit && !through)', 'renderer.render(scene, camera)', 'pit_new_light()')
    expect(lift('pit_new_pose')).toContain('pit_fly(pit_new.fitted, pit_new_wire(pit_new.fitted, v))')
    expect(lift('pit_new_light')).not.toMatch(/pit_fly\(|seat_move\(/)
    expect(lift('eye_ahead')).toMatch(/pit_new_pose\(\);\s*if \(pit_new_light\(\)\)/) // and where it is metered ahead of its view
  })

  // the clouds' march passes by what lies well inside the outline, from the eye alone
  it('is marched for no cloud but in the margin, and by the mirrors in full', () => {
    const march = { tCover: { value: null as unknown }, uCover: { value: 0 } }, history = { tCover: { value: null as unknown }, uCover: { value: 0 } }
    const shroud = new Function('cover_margin', 'cover_stir', 'cover_cells', 'shroud', 'cloud_mat', 'acc_mat', `let hist_valid=true, cover_share=0.2; const renderer='gl', cover='parts', cockpit_cam='seat', prevVP=1, invVP=2, camera={ position:3, aspect:4 }, rt={ width:640, height:320 };
      ${lift('cover_shroud')} return (covered,valid)=>{ hist_valid=valid; cover_shroud(covered); return cover_share; };`)(
      (last: number, moved: number) => last + moved, (...a: number[]) => { expect(a).toEqual([1, 2, 3, 4]); return 0.1 }, (share: number, height: number) => share * height,
      { find: (...a: unknown[]) => a }, { uniforms: march }, { uniforms: history }) as (covered: boolean, valid: boolean) => number
    expect(shroud(true, true)).toBeCloseTo(0.3, 9)
    for (const u of [march, history]) expect([u.tCover.value, u.uCover.value]).toEqual([['gl', 'parts', 'seat', 640, 320, expect.closeTo(96, 6)], 1])
    expect(shroud(true, false)).toBeCloseTo(0.3, 9) // a view just cut to: nothing has moved
    shroud(false, true)
    for (const u of [march, history]) expect([u.tCover.value, u.uCover.value]).toEqual([null, 0])
    order('cloud_mat.uniforms.uInvVP.value.copy(invVP)', 'cover_shroud(covered);', 'renderer.setRenderTarget(rt_march)')
    expect(lift('mirror_clouds').replace(/\s/g, '')).toContain('u.uCover.value=a.uCover.value=0;')
    // the march stops a square further in than the history does, which asks the marches about each pixel; and what the history
    // holds there says so, by a transmittance no cloud has, to a later frame that looks for its own there
    expect(source).toContain('if(hidden(ivec2(at*vec2(textureSize(tDepth,0))),true)){ oColor=vec4(0.0,0.0,0.0,1.0); oDepth=vec4(0.0); return; }')
    expect(source).toContain('if(hidden(ivec2(pixel),false)){ gl_FragColor=vec4(0.0,0.0,0.0,2.0); return; }')
    expect(source).toContain('vec4 hist=texture2D(tHist,puv); if(hist.a>1.001) w=0.0;')
  })
})

describe('where everything stands', () => {
  it('is worked out once a frame, before its first pass, and no pass does it again', () => {
    order('place(scene);', 'scene.matrixWorldAutoUpdate = false;', 'renderer.setRenderTarget(rt)', 'vapour_surfaces();', 'pit_new_light()', 'place(pit_sun);', 'place(pit_sun.target);', 'renderer.render(scene, cockpit_cam)', 'scene.matrixWorldAutoUpdate = true;', 'glare_render()')
    expect(source).toMatch(/vapour_jets\.matrixWorldAutoUpdate=false;/)
  })
})

describe('the glare', () => {
  const passes = (degrees: number, frame: object | null = null) => {
    const camera = new THREE.PerspectiveCamera(), drawn: string[] = [], held = () => ({ value: new THREE.Vector3() })
    camera.updateMatrixWorld() // looking along -z
    const sun = new THREE.Vector3(Math.sin((degrees * Math.PI) / 180), 0, -Math.cos((degrees * Math.PI) / 180))
    const u = { u_forward: held(), u_eye: held(), u_at: { value: new THREE.Vector2() }, u_size: { value: new THREE.Vector2() }, u_inverse: { value: new THREE.Matrix4() }, u_radius: { value: 0 }, u_inside: { value: 0 }, u_frame: { value: null } }
    const renderer = { autoClear: true, domElement: { width: 640, height: 360 }, copyFramebufferToTexture: () => drawn.push('copy'), render: () => drawn.push(u.u_frame.value === frame ? 'glare over the frame' : 'glare') }
    const did = new Function('THREE', 'camera', 'sun_dir', 'renderer', 'glare_mat', 'frame', `const _corner=new THREE.Vector2(), glare_at=new THREE.Vector3(), _glare_ahead=new THREE.Vector3(), glare_scene=null, glare_view=null; let glare_frame=null; ${lift('glare_render')} return glare_render(frame);`)(
      THREE, camera, sun, renderer, { uniforms: u }, frame)
    expect([did, renderer.autoClear], `${degrees}`).toEqual([drawn.length > 0, true])
    return drawn
  }
  it('is left out where the sun is well behind the eye, where its shader adds nothing', () => {
    for (const angle of [0, 60, 95, 99]) expect(passes(angle), `${angle}`).toEqual(['copy', 'glare'])
    for (const angle of [101, 180]) expect(passes(angle), `${angle}`).toEqual([])
    // a frame is drawn up onto the canvas by it, where there is any: nothing copied back
    expect([passes(0, { texture: 1 }), passes(180, { texture: 1 })]).toEqual([['glare over the frame'], []])
    // the angle is the shader's own
    expect(source).toContain('*smoothstep(-0.174,0.174,dot(u_forward,u_sun));')
    expect(Math.acos(-0.174) * (180 / Math.PI)).toBeCloseTo(100, 0)
  })
})

describe('where a ship was', () => {
  it('is asked of her track once a second for each call, however many times the spray and smoke ask', () => {
    const asked: number[] = [], track = (t: number) => { asked.push(t); return { x: 9 * t, z: 0, heading: 0 } }
    const b = { harm: { path: new Map() }, state: { condition: { lie: [] } } }
    const path = new Function('ship_known', 'b', `const playback=null, ship_origin=()=>({ x:0, z:0 }), earth_vector=(chart,v)=>v, theatre={ charted:null, frame:{ sea:()=>({ point:{ y:0 } }) } };
      const condition_lean=()=>null, condition_lies=()=>null, ship_lies=()=>null, condition_turned=(lean,place)=>place;
      ${lift('ship_path')} return (time)=>ship_path(b,time);`)(track, b) as (time: number) => (t: number, place: number[]) => number[]
    const from = path(100)
    asked.length = 0
    const places = Array.from({ length: 200 }, (_, i) => from(95 + i / 40, [10, 5, 0]))
    expect([...asked].sort((x, y) => x - y)).toEqual([95, 96, 97, 98, 99, 100]) // each once, the last seconds' too
    expect(places[100][0]).toBeCloseTo(10 - 9 * 2.5, 6)
    // the last seconds may still change: asked again by the next call, where the settled ones are not
    asked.length = 0
    const next = path(100.1)
    for (const t of [95.5, 96.5, 98.5, 99.5]) next(t, [10, 5, 0])
    expect(asked.filter((t) => t !== 100.1).sort((x, y) => x - y)).toEqual([98, 99, 100])
  })
})
