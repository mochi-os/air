// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The land: an island's ground as a grid of heights (world's flight/relief.go
// reads the same one, so a wheel meets the ground it is drawn on), its mesh,
// and its material - the satellite's colours from afar, and grain, grass and
// worn paving close to, by what covers each place.
import * as THREE from 'three'

export interface Field {
  name: string
  x: number // the first height's place in the chart, m
  z: number
  step: number
  heights: string // packed, as relief.go's Heights
  crowns?: string // its trees' tops, the same way: the flight core's alone
}

export interface Tile {
  ground: string // the ground's colours, over size metres from (x, z)
  cover: string // what covers it: red sand, green grass, blue paving
  x: number
  z: number
  size: number
}

export interface Land {
  fields: Field[]
  tiles: Tile[] // a field's own, in the fields' order
  scale: number // the reflectance a full channel of the ground's colours stands for
}

// unpack reads a field's heights, centimetres over the sea, from numbers in
// groups of seven bits: how many a row has, then each one's difference from the
// one before it in its row, zigzag, a nought followed by how many more follow it.
export function unpack(text: string): { columns: number; rows: number; heights: Int16Array } {
  const packed = Uint8Array.from(atob(text), (c) => c.charCodeAt(0))
  let at = 0
  const next = () => {
    let value = 0
    for (let shift = 0; at < packed.length; shift += 7) {
      const b = packed[at++]
      value |= (b & 127) << shift
      if (b < 128) return value
    }
    throw new Error('land: heights cut short')
  }
  const columns = next()
  const list: number[] = []
  let height = 0
  while (at < packed.length) {
    const value = next()
    for (let count = value === 0 ? 1 + next() : 1; count > 0; count--) {
      if (list.length % columns === 0) height = 0
      height += value & 1 ? -(value >> 1) - 1 : value >> 1
      list.push(height)
    }
  }
  const rows = list.length / columns
  if (columns < 2 || rows < 2 || rows % 1) throw new Error('land: heights do not fill their rows')
  return { columns, rows, heights: Int16Array.from(list) }
}

export class Relief {
  readonly heights: Int16Array
  readonly columns: number
  readonly rows: number
  constructor(readonly field: Field) {
    const { columns, rows, heights } = unpack(field.heights)
    this.columns = columns
    this.rows = rows
    this.heights = heights
  }

  // at is the ground's height at a chart point, null where there is none: the
  // sea, or off the grid. Relief.at of the flight core, figure for figure.
  at(px: number, pz: number): number | null {
    const { x, z, step } = this.field
    const { columns, rows } = this
    const u = (px - x) / step
    const v = (pz - z) / step
    if (!(u >= 0 && v >= 0 && u < columns - 1 && v < rows - 1)) return null
    const column = Math.floor(u)
    const row = Math.floor(v)
    const a = u - column
    const b = v - row
    const k = row * columns + column
    const h = this.heights
    const near = h[k]
    const far = h[k + columns + 1]
    const side = a >= b ? h[k + 1] : h[k + columns]
    const height = near + (side - near) * Math.max(a, b) + (far - side) * Math.min(a, b)
    return height > 0 ? height / 100 : null
  }
}

// DROWNED is the depth, cm, at which the ground is left off: under the waves'
// troughs in the lagoon, which hide what lies lower.
const DROWNED = -140

// relief_geometry is a field's ground, each square split as Relief.at splits
// it, with the place on its tile as its texture's.
export function relief_geometry(relief: Relief, tile: Tile): THREE.BufferGeometry {
  const { x, z, step } = relief.field
  const { columns, rows, heights: h } = relief
  const index: number[] = []
  const number = new Int32Array(columns * rows).fill(-1)
  const kept: number[] = []
  const use = (k: number) => {
    if (number[k] < 0) {
      number[k] = kept.length
      kept.push(k)
    }
    return number[k]
  }
  for (let row = 0; row < rows - 1; row++)
    for (let column = 0; column < columns - 1; column++) {
      const a = row * columns + column
      const b = a + 1
      const c = a + columns
      const d = c + 1
      if (Math.max(h[a], h[b], h[d]) > DROWNED) index.push(use(a), use(d), use(b))
      if (Math.max(h[a], h[c], h[d]) > DROWNED) index.push(use(a), use(c), use(d))
    }
  const position = new Float32Array(kept.length * 3)
  const normal = new Float32Array(kept.length * 3)
  const uv = new Float32Array(kept.length * 2)
  kept.forEach((k, n) => {
    const column = k % columns
    const row = Math.floor(k / columns)
    position[n * 3] = x + column * step
    position[n * 3 + 1] = h[k] / 100
    position[n * 3 + 2] = z + row * step
    const west = h[column > 0 ? k - 1 : k]
    const east = h[column < columns - 1 ? k + 1 : k]
    const north = h[row > 0 ? k - columns : k]
    const south = h[row < rows - 1 ? k + columns : k]
    const nx = (west - east) / 100 / (2 * step)
    const nz = (north - south) / 100 / (2 * step)
    const l = Math.hypot(nx, 1, nz)
    normal[n * 3] = nx / l
    normal[n * 3 + 1] = 1 / l
    normal[n * 3 + 2] = nz / l
    uv[n * 2] = (position[n * 3] - tile.x) / tile.size
    uv[n * 2 + 1] = (position[n * 3 + 2] - tile.z) / tile.size
  })
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(position, 3))
  geometry.setAttribute('normal', new THREE.BufferAttribute(normal, 3))
  geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2))
  geometry.setIndex(index)
  geometry.computeBoundingSphere()
  return geometry
}

// The ground close to: its own grain twice over, at sizes that share no
// multiple, so that no tile is seen to repeat; dry and green grass in patches;
// and the grain's relief in the light. All of it is about a half on average,
// so from afar, where the texture's filter evens it out, only the satellite's
// colour is left.
//
// The airfield is drawn in the ground itself, so nothing lies over it to
// flicker: its pavement by how far each place is inside its edge, and the
// runway by its own plan, every mark the area it takes of the pixel.
const GROUND_COMMON = `
uniform sampler2D u_cover, u_detail, u_pavement, u_numbers; uniform vec4 u_tile, u_pavement_at, u_runway, u_runway_size;   // u_tile: where the tile lies, m, and its size; u_runway: its middle and the way its first end is flown; its half length and width, and its half paved length each way
float ground_grain(vec3 share, vec2 at){ return dot(share, texture2D(u_detail, at / 5.3).rgb) * 0.62 + dot(share, texture2D(u_detail, vec2(at.y - at.x * 0.31, at.x + at.y * 0.31) / 23.0).rgb) * 0.38; }
vec3 ground_share(vec2 uv){ vec3 c = texture2D(u_cover, uv).rgb; float rest = max(1.0 - c.r - c.g - c.b, 0.0); c.g += rest * 0.65; c.r += rest * 0.35; return c / max(c.r + c.g + c.b, 0.01); }
float within(float low, float high, float at, float wide){ return clamp(min(high, at + wide * 0.5) - max(low, at - wide * 0.5), 0.0, wide) / wide; }   // the share of a pixel this wide that lies between two lines
float repeated(float on, float period, float at, float wide){ float a = at - wide * 0.5, b = at + wide * 0.5; return ((floor(b / period) - floor(a / period)) * on + min(mod(b, period), on) - min(mod(a, period), on)) / wide; }
// The runway's paint at a place: along it from its middle, across it to the right of the way its first end is flown.
// The marks are the FAA's for its width (AC 150/5340-1M): bars, numbers, the line, the aiming points and the sides.
float runway_paint(vec2 at, vec2 wide, float end, float along){
	float side = abs(at.y), bars = 0.0, half_wide = u_runway_size.y;
	if (along < 0.0) return 0.0;
	if (along < 60.0 && side < half_wide) bars = within(6.1, 51.8, along, wide.x) * repeated(1.75, 3.5, side + 1.75, wide.y) * within(1.75, 1.75 + 3.5 * floor((half_wide - 2.0) / 3.5), side, wide.y);
	vec2 number = vec2(at.y * end / 18.3 + 0.5, (along - 64.0) / 18.3);
	if (number.x > 0.0 && number.x < 1.0 && number.y > 0.0 && number.y < 1.0) bars = max(bars, textureGrad(u_numbers, vec2(number.x * 0.5 + (end > 0.0 ? 0.0 : 0.5), number.y), vec2(wide.y / 36.6, 0.0), vec2(0.0, wide.x / 18.3)).r);
	float line = within(-0.46, 0.46, at.y, wide.y) * (along > 94.5 ? repeated(36.6, 61.0, along - 94.5, wide.x) : 0.0);
	float aim = within(305.0, 350.7, along, wide.x) * within(11.0, 20.1, side, wide.y), sides = within(half_wide - 0.92, half_wide, side, wide.y);
	return max(max(bars, line), max(aim, sides)); }
`
const GROUND_COLOUR = `
vec2 ground_at = vMapUv * u_tile.z, ground_plan = ground_at + u_tile.xy, ground_wide = max(fwidth(ground_plan), 1.0e-3); float ground_far = length(vViewPosition);
vec3 ground_covers = ground_share(vMapUv); float ground_paint = 0.0;
{ float weeds = texture2D(u_detail, ground_at / 11.0).g - 0.5, slant = max(ground_wide.x, ground_wide.y);
	vec2 field = (ground_plan - u_pavement_at.xy) / u_pavement_at.z; float edge = -10.0;
	if (field.x > 0.0 && field.x < 1.0 && field.y > 0.0 && field.y < 1.0) edge = (texture2D(u_pavement, field).r - 0.5) * 20.0 + weeds * 1.6;
	vec2 from = ground_plan - u_runway.xy, run = vec2(dot(from, u_runway.zw), dot(from, vec2(-u_runway.w, u_runway.z)));
	float paved = clamp(edge / slant + 0.5, 0.0, 1.0), asphalt = 0.0;
	diffuseColor.rgb = mix(diffuseColor.rgb, dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722)) * vec3(1.03, 1.0, 0.95), paved * 0.8);   // paving is grey, whatever tint the satellite's bands left at its edges
	if (u_runway_size.x > 0.0 && abs(run.y) < u_runway_size.y * 1.6 && run.x > -u_runway_size.z - 4.0 && run.x < u_runway_size.w + 4.0){
		vec2 run_wide = max(fwidth(run), 1.0e-3); float end = run.x < 0.0 ? 1.0 : -1.0, along = u_runway_size.x - abs(run.x), side = abs(run.y);
		asphalt = within(-u_runway_size.y * 1.3 - weeds, u_runway_size.y * 1.3 + weeds, run.y, run_wide.y) * within(-u_runway_size.z, u_runway_size.w, run.x, run_wide.x);
		// Its asphalt, laid in lanes whose joints are sealed; the rubber left where each end's jets touch down
		float lanes = repeated(0.12, 7.62, side + 0.06, run_wide.y), streak = texture2D(u_detail, vec2(run.x / 260.0, run.y / 5.1)).b * 0.6 + texture2D(u_detail, vec2(run.x / 61.0, run.y / 2.3) + 0.4).b * 0.4;
		float rubber = smoothstep(120.0, 330.0, along) * smoothstep(1000.0, 420.0, along) * (exp(-pow((side - 3.6) / 2.6, 2.0)) + 0.35 * exp(-side * side / 90.0)) * clamp(0.4 + (streak - 0.5) * 3.2, 0.0, 1.0);
		vec3 worn = mix(diffuseColor.rgb, vec3(0.128, 0.126, 0.122), 0.55) * (1.0 + (streak - 0.5) * 0.5) * (1.0 - 0.35 * lanes) * (1.0 - 0.62 * rubber);
		diffuseColor.rgb = mix(diffuseColor.rgb, worn, asphalt);
		ground_paint = runway_paint(run, run_wide, end, along) * asphalt * (1.0 - 0.75 * rubber);
		// Past each end the pavement is not for landing on: yellow chevrons
		if (along < 0.0){ float chevron = repeated(0.92, 30.5, -along + side, run_wide.x + run_wide.y) * step(side, u_runway_size.y); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.42, 0.29, 0.05), chevron * asphalt * 0.75); } }
	paved = max(paved, asphalt); ground_covers = mix(ground_covers, vec3(0.0, 0.0, 1.0), paved);
	if (paved > asphalt){ vec2 slab = vec2(dot(ground_plan, vec2(0.912, 0.410)), dot(ground_plan, vec2(-0.410, 0.912))); vec2 slab_wide = max(fwidth(slab), 1.0e-3);   // the aprons' slabs, and the dirt in their joints
		float joints = max(repeated(0.09, 6.1, slab.x, slab_wide.x), repeated(0.09, 6.1, slab.y, slab_wide.y));
		vec2 cell = floor(slab / 6.1); float shade = fract(sin(dot(cell, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
		diffuseColor.rgb *= 1.0 + (paved - asphalt) * (shade * 0.16 * smoothstep(12.0, 3.0, max(slab_wide.x, slab_wide.y)) - 0.55 * joints); } }
{ float grain = ground_grain(ground_covers, ground_at), patchy = texture2D(u_detail, ground_at / 71.0).g - 0.5, broad = texture2D(u_detail, ground_at.yx / 330.0).g - 0.5;
	diffuseColor.rgb *= 1.0 + (grain - 0.5) * (ground_covers.r * 1.5 + ground_covers.g * 3.4 + ground_covers.b * 1.7);
	diffuseColor.rgb *= mix(vec3(1.0), vec3(1.0) + vec3(1.0, 0.78, 0.92) * clamp((patchy + broad) * 1.1, -0.45, 0.45), ground_covers.g);
	float tuft = smoothstep(0.38, 0.62, ground_covers.g + (texture2D(u_detail, ground_at / 17.0).g - 0.5) * 1.3 + (grain - 0.5) * 0.9);   // where sand and grass meet, the grass stands in tufts
	diffuseColor.rgb *= mix(vec3(1.0), mix(vec3(1.2, 1.17, 1.1), vec3(0.72, 0.79, 0.62), tuft), clamp(4.0 * ground_covers.g * ground_covers.r, 0.0, 1.0));
	diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.60, 0.60, 0.57), ground_paint * clamp(0.72 + (grain - 0.5) * 2.6, 0.0, 0.94)); }
`
const GROUND_NORMAL = `
{ float close = 1.0 - smoothstep(40.0, 220.0, ground_far); if (close > 0.0) { float here = ground_grain(ground_covers, ground_at); vec2 lean = vec2(ground_grain(ground_covers, ground_at + vec2(0.03, 0.0)), ground_grain(ground_covers, ground_at + vec2(0.0, 0.03))) - here;
	normal = normalize(normal - (viewMatrix * vec4(lean.x, 0.0, lean.y, 0.0)).xyz * close * mix(2.6, 0.9, ground_covers.b)); } }
`

export interface Ground {
  cover: THREE.Texture
  detail: THREE.Texture
  tile: Tile
  airfield: Record<string, THREE.IUniform> // its uniforms, set as the airfield is laid
}

// airfield_uniforms: the ground's airfield, none until one is laid.
export function airfield_uniforms(): Record<string, THREE.IUniform> {
  return {
    u_pavement: { value: null },
    u_pavement_at: { value: new THREE.Vector4(1e6, 1e6, 1, 0) },
    u_numbers: { value: null },
    u_runway: { value: new THREE.Vector4(0, 0, 1, 0) },
    u_runway_size: { value: new THREE.Vector4() },
  }
}

// ground_compile lays the ground's own shading over a lit material's.
export function ground_compile(shader: { uniforms: Record<string, THREE.IUniform>; vertexShader: string; fragmentShader: string }, own: Ground) {
  Object.assign(shader.uniforms, own.airfield, {
    u_cover: { value: own.cover },
    u_detail: { value: own.detail },
    u_tile: { value: new THREE.Vector4(own.tile.x, own.tile.z, own.tile.size, 0) },
  })
  // from miles off the depth's steps let ground a little under the waves show through them: it ends at the sea
  shader.vertexShader = 'varying float v_height;\n' + shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nv_height = position.y;')
  shader.fragmentShader =
    'varying float v_height;\n' +
    GROUND_COMMON +
    shader.fragmentShader
      .replace('#include <map_fragment>', 'if (v_height < -0.05) discard;\n#include <map_fragment>\n' + GROUND_COLOUR)
      .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n' + GROUND_NORMAL)
}

// runway_numbers draws a runway's two numbers, white on black, side by side:
// each upright to the jet landing over it, every figure 20 feet by 60 on the
// ground, 15 feet apart.
export function runway_numbers(first: string, second: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 1024
  canvas.height = 512
  const x = canvas.getContext('2d')!
  x.fillStyle = '#000'
  x.fillRect(0, 0, 1024, 512)
  x.fillStyle = '#fff'
  x.font = 'bold 200px Arial, Helvetica, sans-serif'
  x.textBaseline = 'alphabetic'
  ;[first, second].forEach((text, n) => {
    const figures = [...text.replace(/^0(?=\d)/, '')] // a single figure stands alone, as the FAA paints it
    const wide = (512 * 20) / 60
    const step = (512 * 35) / 60
    figures.forEach((figure, k) => {
      const m = x.measureText(figure)
      const left = m.actualBoundingBoxLeft
      const across = left + m.actualBoundingBoxRight
      const tall = m.actualBoundingBoxAscent + m.actualBoundingBoxDescent
      x.save()
      x.translate(n * 512 + 256 + (k - (figures.length - 1) / 2) * step - wide / 2, 0)
      x.scale(wide / across, 512 / tall)
      x.fillText(figure, left, m.actualBoundingBoxAscent)
      x.restore()
    })
  })
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.NoColorSpace
  texture.anisotropy = 16
  return texture
}

// Paint on the ground that is not the runway's: lines of a colour, laid a
// little nearer the eye than the ground they lie on.
export interface Line {
  points: number[][]
  width: number
  colour: [number, number, number]
}

// eased rounds a line's corners: each cut twice, a quarter of the way along
// the lengths that meet there.
export function eased(points: number[][]): number[][] {
  let line = points
  for (let pass = 0; pass < 2; pass++) {
    if (line.length < 3) return line
    const next = [line[0]]
    for (let k = 0; k < line.length - 1; k++) {
      const [ax, az] = line[k]
      const [bx, bz] = line[k + 1]
      if (k > 0) next.push([ax * 0.75 + bx * 0.25, az * 0.75 + bz * 0.25])
      if (k < line.length - 2) next.push([ax * 0.25 + bx * 0.75, az * 0.25 + bz * 0.75])
    }
    next.push(line[line.length - 1])
    line = next
  }
  return line
}

// paint_compile keeps a line at least a pixel wide on the screen, and as much
// fainter as it is widened, so that from afar it fades and never breaks into
// dashes that crawl. view is the size of what is drawn, in pixels.
export function paint_compile(shader: { uniforms: Record<string, THREE.IUniform>; vertexShader: string; fragmentShader: string }, view: { value: THREE.Vector2 }) {
  shader.uniforms.u_view = view
  shader.vertexShader =
    'attribute vec2 side; uniform vec2 u_view; varying float v_share;\n' +
    shader.vertexShader.replace(
      '#include <begin_vertex>',
      `#include <begin_vertex>
	v_share = 1.0;
	{ mat4 whole = projectionMatrix * modelViewMatrix; vec3 middle = vec3(position.x - side.x, position.y, position.z - side.y);
		vec4 a = whole * vec4(middle, 1.0), b = whole * vec4(position, 1.0), c = whole * vec4(middle + vec3(-side.y, 0.0, side.x), 1.0);
		if (min(a.w, min(b.w, c.w)) > 1.0) { vec2 over = (b.xy / b.w - a.xy / a.w) * u_view, on = (c.xy / c.w - a.xy / a.w) * u_view;
			float half_wide = 0.5 * abs(over.x * on.y - over.y * on.x) / max(length(on), 1.0e-5), wider = clamp(0.6 / max(half_wide, 1.0e-4), 1.0, 60.0);
			transformed.xz += side * (wider - 1.0); v_share = 1.0 / wider; } }`
    )
  shader.fragmentShader = 'varying float v_share;\n' + shader.fragmentShader.replace('#include <color_fragment>', '#include <color_fragment>\n\tdiffuseColor.a *= v_share;')
}

export function paint_geometry(lines: Line[], height: number): THREE.BufferGeometry {
  const position: number[] = []
  const colour: number[] = []
  const side: number[] = []
  const index: number[] = []
  for (const { points, width, colour: c } of lines) {
    const base = position.length / 3
    points.forEach(([px, pz], k) => {
      const [ax, az] = points[Math.max(0, k - 1)]
      const [bx, bz] = points[Math.min(points.length - 1, k + 1)]
      const l = Math.hypot(bx - ax, bz - az) || 1
      const ox = ((-(bz - az) / l) * width) / 2
      const oz = (((bx - ax) / l) * width) / 2
      position.push(px + ox, height, pz + oz, px - ox, height, pz - oz)
      colour.push(...c, ...c)
      side.push(ox, oz, -ox, -oz)
      if (k > 0) {
        const n = base + 2 * k
        index.push(n - 2, n, n - 1, n, n + 1, n - 1)
      }
    })
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(position), 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(new Float32Array(colour), 3))
  geometry.setAttribute('side', new THREE.BufferAttribute(new Float32Array(side), 2))
  const normal = new Float32Array(position.length)
  for (let k = 1; k < normal.length; k += 3) normal[k] = 1
  geometry.setAttribute('normal', new THREE.BufferAttribute(normal, 3))
  geometry.setIndex(index)
  return geometry
}
