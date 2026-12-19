// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

// The cockpit's text when the view is zoomed in (#121). The faces the game draws over the model follow their size
// on screen, as the DDIs do. engine.ts cannot be imported (WebGL at module scope), so its functions are lifted as
// text and run against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
function line(name: string): string {
  const m = new RegExp(`\\n(?:const|let) ${name}=[^\\n]*\\n`).exec(source)
  if (!m) throw new Error(`${name} not found in engine.ts`)
  return m[0]
}

// A canvas stand-in whose context records what is drawn on it.
const canvases = `const document={ createElement:()=>{ const c={ width:0, height:0, calls:[] };
  c.getContext=()=>new Proxy({}, { get:(t,k)=>(...a)=>{ c.calls.push([k,...a]); }, set:()=>true }); return c; } };`

interface Face { canvas: { width: number; height: number; calls: unknown[][] }; tex: THREE.CanvasTexture; pixels: number[]; scale: number; mesh?: THREE.Mesh }
interface Kit {
  camera: THREE.PerspectiveCamera
  face_canvas: (w: number, h: number) => Face
  face_context: (f: Face) => unknown
  face_extent: (mesh: THREE.Mesh, dpr: number) => number[] | null
  face_step: (scale: number, need: number, most: number) => number
  face_sharpen: (f: Face, dpr: number) => boolean
}
// The pit's eye on a 1280 x 760 screen, looking down -z, with the helpers that size a face to it.
function kit(): Kit {
  return new Function('THREE', `const HW=1280, HH=760, cockpit_cam=new THREE.PerspectiveCamera(60,HW/HH,0.01,10); ${canvases}
    const renderer={ capabilities:{ getMaxAnisotropy:()=>16 } };
    ${line('FACE_STEPS')} ${line('_face_corners')} ${lift('face_canvas')} ${lift('face_texture')} ${lift('face_context')} ${lift('face_extent')} ${lift('face_step')} ${lift('face_sharpen')}
    return { camera:cockpit_cam, face_canvas, face_context, face_extent, face_step, face_sharpen };`)(THREE) as Kit
}
// the eye zoomed: the field narrowed as view_zoom narrows it, and the matrices brought up to date
function look(k: Kit, zoom: number, at = new THREE.Vector3(0, 0, -1)) {
  k.camera.fov = 2 * Math.atan(Math.tan(30 * Math.PI / 180) / zoom) * 180 / Math.PI
  k.camera.updateProjectionMatrix(); k.camera.lookAt(at); k.camera.updateMatrixWorld(true)
}
// the UFC's face: 536 x 356 of its own pixels over 0.191 x 0.127 m, 0.6 m in front of the eye
function ufc(k: Kit, x = 0): Face {
  const f = k.face_canvas(536, 356), mesh = new THREE.Mesh(new THREE.PlaneGeometry(0.191, 0.127))
  mesh.position.set(x, 0, -0.6); mesh.updateMatrixWorld(true); f.mesh = mesh; return f
}

describe('the faces the game draws over the model', () => {
  it('step with the DDIs\' hysteresis: up past 1.15 times the scale, down below 0.45 of it, to the smallest step that holds', () => {
    const { face_step } = kit()
    expect(face_step(1, 1.1, 4)).toBe(1)
    expect(face_step(1, 1.2, 4)).toBe(2)
    expect(face_step(2, 2.2, 4)).toBe(2)
    expect(face_step(2, 2.4, 4)).toBe(4)
    expect(face_step(4, 1.9, 4)).toBe(4)
    expect(face_step(4, 1.7, 4)).toBe(2)
    expect(face_step(2, 0, 4)).toBe(1) // off screen: the face's own pixels
    expect(face_step(1, 9, 4)).toBe(4) // the largest step
  })

  it('draw at their own pixels from the default head, at the step zoom wants, and at their own again once off screen', () => {
    const k = kit(), f = ufc(k)
    look(k, 1)
    expect(k.face_sharpen(f, 1)).toBe(false)
    expect([f.scale, f.canvas.width, f.canvas.height]).toEqual([1, 536, 356])
    look(k, 4)
    const old = f.canvas; let disposed = 0; f.tex.addEventListener('dispose', () => { disposed++ })
    expect(k.face_sharpen(f, 1)).toBe(true)
    expect([f.scale, f.canvas.width, f.canvas.height]).toEqual([2, 1072, 712])
    expect(f.tex.image).toBe(f.canvas) // the texture shows the new canvas
    expect(disposed).toBe(1) // and is allocated afresh at its new size
    expect(f.canvas.calls.find((c) => c[0] === 'drawImage')?.slice(1)).toEqual([old, 0, 0, 1072, 712]) // the old picture until the owner redraws
    expect(k.face_sharpen(f, 1)).toBe(false) // held at the step
    look(k, 4, new THREE.Vector3(0, 0, 1)) // the head turned round
    expect(k.face_sharpen(f, 1)).toBe(true)
    expect([f.scale, f.canvas.width, f.canvas.height]).toEqual([1, 536, 356])
  })

  it('count device pixels, so a screen twice as dense steps twice as far', () => {
    const k = kit(), f = k.face_canvas(256, 256), mesh = new THREE.Mesh(new THREE.CircleGeometry(0.043, 48)) // the standby attitude indicator
    mesh.position.set(0, 0, -0.6); mesh.updateMatrixWorld(true); f.mesh = mesh
    look(k, 4)
    k.face_sharpen(f, 1)
    expect(f.scale).toBe(2)
    k.face_sharpen(f, 2)
    expect(f.scale).toBe(4)
  })

  it('keep a canvas to 2048 pixels a side', () => {
    const k = kit(), f = ufc(k)
    look(k, 16)
    k.face_sharpen(f, 2)
    expect(f.canvas.width).toBeLessThanOrEqual(2048)
    expect(f.canvas.width).toBeGreaterThan(2000)
  })

  it('are on screen when any of the quad is, and never behind the eye', () => {
    const k = kit()
    look(k, 4)
    expect(k.face_extent(ufc(k).mesh!, 1)).not.toBeNull()
    expect(k.face_extent(ufc(k, 0.12).mesh!, 1)).not.toBeNull() // the centre off the edge, a corner on
    expect(k.face_extent(ufc(k, 0.4).mesh!, 1)).toBeNull()
    look(k, 1, new THREE.Vector3(0, 0, 1))
    expect(k.face_extent(ufc(k).mesh!, 1)).toBeNull()
  })

  it("are measured at their own corners when laid where the points file puts them, as the cockpit's glass is", () => {
    // A DDI's glass (cockpit.ts glass): its corners in the cockpit's frame, not a plane turned into place. Laid 0.2 m
    // to the side, 0.6 m ahead, square across the view, it spans what the same plane turned into place spans.
    const k = kit()
    look(k, 1)
    const half = 0.065, x = 0.2, z = -0.6
    const glass = new THREE.BufferGeometry()
    glass.setAttribute('position', new THREE.Float32BufferAttribute([x - half, half, z, x + half, half, z, x + half, -half, z, x - half, -half, z], 3)) // tl, tr, br, bl, as glass lays them
    glass.setAttribute('uv', new THREE.Float32BufferAttribute([0, 1, 1, 1, 1, 0, 0, 0], 2))
    const laid = new THREE.Mesh(glass), plane = new THREE.Mesh(new THREE.PlaneGeometry(2 * half, 2 * half))
    plane.position.set(x, 0, z)
    for (const m of [laid, plane]) m.updateMatrixWorld(true)
    const a = k.face_extent(laid, 1)!, b = k.face_extent(plane, 1)!
    expect(a[0]).toBeCloseTo(b[0], 3)
    expect(a[1]).toBeCloseTo(b[1], 3)
    expect(a[0]).toBeGreaterThan(100) // 0.13 m at 0.6 m on a 760-pixel, 60-degree view: some 143 pixels
    // and edgeways: the glass turned 60 degrees about its upright spans half as far across, as far up
    const turned = new THREE.Mesh(glass.clone()), quaternion = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 3)
    turned.geometry.translate(-x, 0, -z); turned.geometry.applyQuaternion(quaternion); turned.geometry.translate(0, 0, z); turned.updateMatrixWorld(true)
    const c = k.face_extent(turned, 1)!
    expect(c[0] / c[1]).toBeGreaterThan(0.4)
    expect(c[0] / c[1]).toBeLessThan(0.6)
  })

  it('are mipmapped and filtered across their slope, so a minified stroke stays whole', () => {
    const f = kit().face_canvas(160, 160)
    expect(f.tex.generateMipmaps).toBe(true)
    expect(f.tex.minFilter).toBe(THREE.LinearMipmapLinearFilter)
    expect(f.tex.anisotropy).toBe(4)
  })

  it('draw in their own pixels whatever the canvas, the context scaled to it', () => {
    const k = kit(), f = k.face_canvas(160, 160)
    f.scale = 2; k.face_context(f)
    expect(f.canvas.calls[0]).toEqual(['setTransform', 2, 0, 0, 2, 0, 0])
  })

  // pit_faces lays them on the detailed cockpit (#308): each IFEI and UFC window and each dial on a canvas of its own;
  // the displays' pages keep theirs, sized with ddi_size (below).
  it('are every face laid on the cockpit: made by face_canvas, drawn through face_context, and listed to sharpen', () => {
    const laid = lift('pit_faces')
    expect(laid.match(/face_canvas\(/g)?.length).toBe(2)
    expect(laid).toMatch(/const p=pit_pane\(q\), f=face_canvas\(/) // the IFEI's and the UFC's windows
    expect(laid).toMatch(/const dial=\(name,size,material\)=>\{ const d=dials\[name\]; if\(!d\) return null; const f=face_canvas\(size,size\)/) // and every dial
    expect(laid.match(/createElement\("canvas"\)/g)?.length).toBe(1) // the displays' pages alone
    for (const name of ['face_start', 'rwr_draw', 'radalt_draw', 'brake_draw', 'cabin_draw', 'ifei_update', 'ufc_update']) {
      expect(lift(name), name).toMatch(/face_context\(/)
      expect(lift(name), name).not.toMatch(/getContext\(/)
    }
    for (const name of ['clock_draw', 'hyd_face', 'volt_face', 'asi_face', 'alt_face', 'vsi_face', 'adi_face']) { // through face_start
      expect(lift(name), name).toMatch(/face_start\(/)
      expect(lift(name), name).not.toMatch(/getContext\(/)
    }
    // every face pit_faces keeps for its owner is one sharp_faces steps, and the windows with them
    const kept = [...laid.matchAll(/\bu\.(\w+)=/g)].map((m) => m[1]).filter((k) => k !== 'screens' && k !== 'emergency')
    expect(kept.sort()).toEqual(['battery', 'brake', 'cabin', 'clock', 'hydraulic', 'radalt', 'rwr', 'standby'])
    for (const k of kept) expect(lift('sharp_faces'), k).toMatch(new RegExp(`u\\.${k}\\b`))
    expect(lift('sharp_faces')).toMatch(/\.\.\.pit_new\.windows\.map\(w=>\["window\."\+w\.name,w,/)
  })

  it('are redrawn by their owners once they step', () => {
    const run = (windows: { name: string; kind: string }[], given = true) => new Function('windows', 'given', `let ufc_dirty=false, ifei_dirty=false, clocked=0; const clock_draw=()=>{ clocked++; }, face_sharpen=()=>true;
      const u=given?{ radalt:{ last:9 }, rwr:{ last:9 }, brake:{ psi:3000 }, cabin:{ feet:8000 }, clock:{ shown:"1|2|3" }, hydraulic:{ one:2.83, two:2.83 }, battery:{ e:28, u:28 },
        standby:{ asi:{}, alt:{}, vsi:{}, adi:{}, last:9 } }:{}, ownship={ group:{ userData:u } }, pit_new={ windows };
      ${lift('sharp_faces')} ${lift('faces_sharpen')}
      const names=sharp_faces(u).map(([name])=>name); faces_sharpen(1);
      return { names, ufc_dirty, ifei_dirty, clocked, shown:u.clock?.shown, radalt:u.radalt?.last, rwr:u.rwr?.last, psi:u.brake?.psi, feet:u.cabin?.feet, one:u.hydraulic?.one, volts:u.battery?.e, standby:u.standby?.last };`)(windows, given)
    expect(run([{ name: 'indicator_fuel', kind: 'ifei' }, { name: 'upfront_scratchpad', kind: 'ufc' }])).toEqual({
      names: ['radalt', 'rwr', 'brake', 'cabin', 'clock', 'hydraulic', 'battery', 'asi', 'alt', 'vsi', 'adi', 'window.indicator_fuel', 'window.upfront_scratchpad'],
      ufc_dirty: true, ifei_dirty: true, clocked: 1, shown: '', radalt: 0, rwr: 0, psi: null, feet: null, one: null, volts: null, standby: 0,
    })
    expect(run([{ name: 'indicator_time', kind: 'ifei' }])).toMatchObject({ ifei_dirty: true, ufc_dirty: false }) // a window's own unit
    expect(run([], false).names).toEqual([]) // nothing laid, nothing to step
  })
})

describe('the DDIs', () => {
  const size = new Function(`${line('DDI_GRAIN')} ${lift('ddi_size')} return ddi_size;`)() as (px: number, current: number) => number
  it('draw at the frame\'s pixels, in steps of 64, held against flutter, to 2048 on a large screen and the smallest off screen', () => {
    expect(size(350, 512)).toBe(384) // the user's DDI at 350 pixels: never 512 squeezed into it
    expect(size(180, 512)).toBe(192) // under a halved render scale
    expect(size(500, 512)).toBe(512) // held within 0.8 to 1.1 of its size
    expect(size(420, 512)).toBe(512)
    expect(size(560, 512)).toBe(512)
    expect(size(570, 512)).toBe(576) // grown past it
    expect(size(9000, 1024)).toBe(2048) // the largest
    expect(size(0, 512)).toBe(128) // off screen: the smallest
    for (let px = 1; px < 2048; px += 7) {
      const s = size(px, 2048 * 4)
      expect(s % 64).toBe(0)
      expect(s).toBeGreaterThanOrEqual(Math.min(px, 2048)) // never coarser than the frame shows it
      expect(s).toBeLessThan(Math.max(px * 1.6, 129)) // nor much finer
    }
  })
  it('measure the frame\'s own pixels, under the render scale, and resize to the step', () => {
    const update = lift('screens_update')
    expect(update).toMatch(/const dpr=renderer\.domElement\.width\/Math\.max\(1,innerWidth\);/)
    expect(update).toMatch(/const e=face_extent\(sc\.mesh,dpr\), px=e\?Math\.max\(e\[0\],e\[1\]\):0;/)
    expect(update).toMatch(/const cur=sc\.canvas\.width, want=ddi_size\(px,cur\);/)
    expect(source).toMatch(/const tex=face_texture\(canvas\);\n\t\tconst mesh=lay\(new THREE\.Mesh\(pit_glass\(q\)/) // the displays' canvases mipmapped as the faces'
  })
})

// The faces at the screen's pixels (#18, sharp_pass): the frame rendered at the governor's scale into frame_target and
// drawn up onto a canvas kept at the screen's pixels, the cockpit then drawn again at those pixels inside the faces.
function between(from: string, to: string): string {
  const start = source.indexOf(from), end = source.indexOf(to, start)
  if (start < 0 || end < 0) throw new Error(`${from} not found in engine.ts`)
  return source.slice(start, end)
}
interface Call { scene: THREE.Object3D; camera: THREE.Camera; target: unknown; clear: boolean; exterior: boolean; stencil: [boolean, number, number][] }
interface Sharp {
  sharp: { wanted: boolean; copy: THREE.Scene; mask: THREE.Scene; proxies: Map<THREE.Object3D, THREE.Mesh>; info: { calls: number; ms: number } | null }
  sharp_copy: THREE.ShaderMaterial
  sharp_marker: THREE.MeshBasicMaterial
  apply_size: () => void
  sharp_stand: () => number
  sharp_pass: () => void
  state: { frame_target: THREE.WebGLRenderTarget | null; canvas: number[]; scale: number; antialias: boolean; off: boolean; calls: Call[]; autoClear: () => boolean }
  pit_new: { root: THREE.Object3D | null }
  ownship: { group: THREE.Group }
  renderer: { setRenderTarget: (t: unknown) => void }
  scene: THREE.Scene
  cockpit_cam: THREE.PerspectiveCamera
}
function sharp_kit(): Sharp {
  return new Function('THREE', `const LAYER_OWN=1, innerWidth=1600, innerHeight=900, devicePixelRatio=1, rt=null;
    const cfg={ render_scale:0.5 }, pit_new={ root:null }, ownship={ group:new THREE.Group() }, scene=new THREE.Scene();
    const camera=new THREE.PerspectiveCamera(60,1,0.1,10), cockpit_cam=new THREE.PerspectiveCamera(60,1,0.01,10), glare_view=new THREE.Camera(), canvas={ style:{} }, pacing={ reset(){} };
    const state={ frame_target:null, canvas:[0,0], antialias:true, off:false, calls:[] };
    let frame_target=null, target=null;
    const materials=()=>{ const out=[]; for(const c of ownship.group.children) c.traverse(o=>{ if(o.material) out.push(o.material); }); return out; };
    const renderer={ autoClear:true, info:{ render:{ calls:0 } }, setSize(w,h){ state.canvas=[w,h]; }, getContext:()=>({ getContextAttributes:()=>({ antialias:state.antialias }) }),
      setRenderTarget(t){ target=t; },
      render(s,c){ renderer.info.render.calls=7; const x=ownship.group.userData.exterior?.object; state.calls.push({ scene:s, camera:c, target, clear:renderer.autoClear, exterior:x?x.visible:false, stencil:materials().map(m=>[m.stencilWrite,m.stencilFunc,m.stencilRef]) }); } };
    const supersample=()=>1.5, screen_points_resize=()=>{}, hud_resize=()=>{}, cloud_active=()=>false, size_rt=()=>{};
    Object.defineProperty(state,'scale',{ set(v){ cfg.render_scale=v; } });
    Object.defineProperty(state,'frame_target',{ get(){ return frame_target; } });
    state.autoClear=()=>renderer.autoClear;
    ${between('const sharp={', 'function sharp_frame(')}
    ${lift('sharp_frame')} ${lift('sharp_stand')} ${lift('sharp_pass')}
    let SHARP_OFF=false; Object.defineProperty(state,'off',{ set(v){ SHARP_OFF=v; } });
    ${lift('apply_size')}
    return { sharp, sharp_copy, sharp_marker, apply_size, sharp_stand, sharp_pass, state, pit_new, ownship, scene, cockpit_cam, renderer };`)(THREE) as Sharp
}
// the detailed cockpit: two displays' faces, a window, a dial, the panels' mesh and a lamp, on a root in the jet beside its airframe
function cockpit(k: Sharp) {
  const root = new THREE.Group(), faces = ['screen_left', 'screen_right', 'window_ifei_left', 'dial_clock'].map((name, i) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(0.1, 0.1), new THREE.MeshBasicMaterial()); m.name = name; m.position.set(i * 0.2, 0, -0.6); root.add(m); return m
  })
  const panels = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial()); panels.name = 'panels'; root.add(panels)
  const lamp = new THREE.Mesh(new THREE.PlaneGeometry(0.01, 0.01), new THREE.MeshBasicMaterial()); lamp.name = 'lamp_master'; root.add(lamp)
  const airframe = new THREE.Mesh(new THREE.BoxGeometry(10, 1, 1), new THREE.MeshStandardMaterial()); airframe.name = 'airframe'
  k.ownship.group.add(airframe, root); k.ownship.group.userData.exterior = { object: airframe }; k.ownship.group.updateMatrixWorld(true)
  k.pit_new.root = root
  return { root, faces, panels, airframe }
}

describe("the faces at the screen's pixels", () => {
  it('keep the canvas at the screen\'s pixels and render the frame at the scale only in the detailed cockpit, the frame coarser than the screen', () => {
    const k = sharp_kit(), s = k.state
    k.apply_size() // not in the detailed cockpit: the canvas at the frame's scale (0.5 x 1.5 supersampled)
    expect(s.canvas).toEqual([1200, 675]); expect(s.frame_target).toBeNull()
    k.sharp.wanted = true; k.apply_size()
    expect(s.canvas).toEqual([1600, 900]) // the screen's
    expect([s.frame_target!.width, s.frame_target!.height]).toEqual([1200, 675]) // the frame's
    expect((s.frame_target as unknown as { isXRRenderTarget: boolean }).isXRRenderTarget).toBe(true) // three tone maps and encodes into it as into the canvas
    expect(s.frame_target!.texture.colorSpace).toBe(THREE.SRGBColorSpace)
    expect(s.frame_target!.texture.internalFormat).toBe('RGBA8') // the encoded bytes kept as they are
    expect(s.frame_target!.samples).toBe(4) // multisampled as the canvas is
    const kept = s.frame_target
    s.scale = 0.6; k.apply_size()
    expect(s.frame_target).toBe(kept); expect([kept!.width, kept!.height]).toEqual([1440, 810]) // resized in place
    s.scale = 1; k.apply_size() // 1.5 supersampled: finer than the screen
    expect(s.canvas).toEqual([2400, 1350]); expect(s.frame_target).toBeNull()
    s.scale = 0.5; s.off = true; k.apply_size() // &sharp=0
    expect(s.canvas).toEqual([1200, 675]); expect(s.frame_target).toBeNull()
    s.off = false; s.antialias = false; k.apply_size() // a canvas without multisampling: nor the frame
    expect(s.frame_target!.samples).toBe(0)
  })

  // frame_target holds the frame's pixels, multisampled; the head-down view draws no world, so it lets it go as every
  // view but the detailed cockpit does.
  it('want the frame apart from the canvas in the detailed cockpit alone, the head-down view letting it go', () => {
    const head = /\nfunction render_frame\(\)\{\n[^\n]*\n\teye_step\([^\n]*\);\n\tif\(cfg\.view==="ddi"\) return;/.exec(source)?.[0]
    expect(head, 'render_frame\'s head').toBeTruthy()
    const frame = (view: string, wanted: boolean, map = false) => new Function('cfg', 'map_on', 'pit_new', 'ownship', 'sharp', `let sized=0, seen; const apply_size=()=>{ sized++; }, eye_step=(s)=>{ seen=s; };${head} return 'world'; }\nconst drawn=render_frame(); return { wanted:sharp.wanted, sized, drawn, seen };`)(
      { view }, map, { fitted: {} }, { group: { userData: { pitnew: [{}] } } }, { wanted })
    // seen: what the eye's adaptation (adaptation.ts, eye_step) is told every frame, the head-down one's too: whether the detailed cockpit is drawn
    expect(frame('cockpit', false)).toEqual({ wanted: true, sized: 1, drawn: 'world', seen: true })
    expect(frame('cockpit', true)).toEqual({ wanted: true, sized: 0, drawn: 'world', seen: true }) // held: no resize each frame
    expect(frame('ddi', true)).toEqual({ wanted: false, sized: 1, drawn: undefined, seen: false }) // head-down: let go, no world drawn
    expect(frame('hud', true)).toEqual({ wanted: false, sized: 1, drawn: 'world', seen: false })
    expect(frame('cockpit', true, true)).toEqual({ wanted: false, sized: 1, drawn: 'world', seen: false }) // the map over it
  })

  // frame_target stands only while the frame is coarser than the screen; the eye's meter (adaptation.ts) reads the
  // cockpit whenever it is in view, at every render scale, or at full scale the cockpit keeps the adaptation it last had.
  it('meter the cockpit for the eye whenever it is in view, with or without a frame of its own', () => {
    const close = /\n\t\tif\(pit_new\.fitted\)\{ const ms=[^\n]*\n([\s\S]*?)\n\t\tpit_glazing_frame\(\);/.exec(source)?.[1]
    expect(close, "the cockpit pass's close").toBeTruthy()
    const run = (wanted: boolean, target: boolean) => new Function('sharp', 'frame_target', `const calls=[], eye_meter=()=>calls.push('meter'), sharp_pass=()=>calls.push('sharp');${close}\nreturn calls;`)({ wanted }, target ? {} : null)
    expect(run(true, false)).toEqual(['meter']) // full scale: no frame of its own, metered all the same
    expect(run(true, true)).toEqual(['meter', 'sharp'])
    expect(run(false, true)).toEqual(['sharp'])
    expect(run(false, false)).toEqual([])
  })

  it('mark every face of the detailed cockpit and nothing else, where each is, afresh when the cockpit is fitted again', () => {
    const k = sharp_kit(), { faces } = cockpit(k)
    expect(k.sharp_stand()).toBe(4)
    const proxies = [...k.sharp.proxies.entries()]
    expect(proxies.map(([face]) => face)).toEqual(faces)
    for (const [face, proxy] of proxies) {
      expect(proxy.geometry).toBe((face as THREE.Mesh).geometry)
      expect(proxy.material).toBe(k.sharp_marker)
      expect(proxy.matrixWorld.equals(face.matrixWorld)).toBe(true)
      expect(proxy.layers.mask).toBe(2) // on the jet's own layer, which the cockpit pass's camera draws
    }
    expect(k.sharp.mask.children.length).toBe(4)
    expect([k.sharp_marker.colorWrite, k.sharp_marker.depthTest, k.sharp_marker.depthWrite, k.sharp_marker.stencilWrite, k.sharp_marker.stencilRef, k.sharp_marker.stencilFunc, k.sharp_marker.stencilZPass])
      .toEqual([false, false, false, true, 1, THREE.AlwaysStencilFunc, THREE.ReplaceStencilOp]) // marks a face's pixels whatever covers them
    faces[0].position.x = 5; faces[0].updateMatrixWorld(true); k.sharp_stand()
    expect(k.sharp.proxies.get(faces[0])!.matrixWorld.elements[12]).toBeCloseTo(5) // followed
    cockpit(k) // fitted again: new faces
    expect(k.sharp_stand()).toBe(4)
    expect(k.sharp.mask.children.length).toBe(4) // the old stand-ins gone
    expect(k.sharp.proxies.has(faces[0])).toBe(false)
  })

  it('draw the frame up, then the cockpit again inside the faces alone, the airframe left out, each material testing the mark for the pass alone', () => {
    const k = sharp_kit(), s = k.state, { panels, airframe } = cockpit(k)
    k.sharp.wanted = true; k.apply_size(); k.cockpit_cam.layers.set(1)
    k.renderer.setRenderTarget(s.frame_target) // the cockpit pass's target
    k.sharp_pass()
    const [copy, mask, again] = s.calls
    expect(s.calls.length).toBe(3)
    expect([copy.scene, copy.target, copy.clear]).toEqual([k.sharp.copy, null, true]) // onto the canvas, its colour, depth and stencil cleared first
    expect(k.sharp_copy.uniforms.u_frame.value).toBe(s.frame_target!.texture)
    expect(k.sharp_copy.fragmentShader).not.toMatch(/colorspace_fragment|tonemapping_fragment/) // the frame's bytes passed through as they are
    expect([mask.scene, mask.camera, mask.target, mask.clear]).toEqual([k.sharp.mask, k.cockpit_cam, null, false])
    expect([again.scene, again.camera, again.target, again.clear, again.exterior]).toEqual([k.scene, k.cockpit_cam, null, false, false])
    const cockpit_only = again.stencil.slice(1) // the airframe's material first (ownship.group's children in order), then the cockpit's
    expect(again.stencil[0]).toEqual([false, THREE.AlwaysStencilFunc, 0]) // the airframe's untouched
    for (const st of cockpit_only) expect(st).toEqual([true, THREE.EqualStencilFunc, 1])
    expect([airframe.visible, s.autoClear()]).toEqual([true, true]) // all put back
    expect([(panels.material as THREE.Material).stencilWrite, (panels.material as THREE.Material).stencilFunc, (panels.material as THREE.Material).stencilRef]).toEqual([false, THREE.AlwaysStencilFunc, 0])
    expect(k.sharp.info!.calls).toBe(21) // its cost: every render call's draws
    // no faces laid yet: the copy alone
    const bare = sharp_kit(); bare.sharp.wanted = true; bare.apply_size(); bare.pit_new.root = new THREE.Group()
    bare.sharp_pass()
    expect(bare.state.calls.map((c) => c.scene)).toEqual([bare.sharp.copy])
    expect(bare.sharp.info!.calls).toBe(7)
    expect(bare.state.autoClear()).toBe(true)
  })
})
