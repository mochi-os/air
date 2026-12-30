// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { ShaderLib } from 'three'
import { describe, expect, it } from 'vitest'

// Screen-space lights (#12): the meatball, its datum, cut and wave-off
// lights, the PAPI and the flood glare are drawn at a constant size on
// screen, which the GPU takes in drawing-buffer pixels. A fixed size was half
// as big on a 4K monitor as on 1080p and changed as dynamic resolution moved
// the render scale, so each keeps its share of the view instead.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)

interface Material {
  size: number
}
function points() {
  const block =
    /const POINT_HEIGHT=[^\n]*\n(?:\/\/[^\n]*\n)*let frame_target=null;\nlet lifted=false;[^\n]*\nfunction frame_size\([^\n]*\nfunction frame_height\([^\n]*\nfunction screen_point\([^\n]*\nfunction screen_points_resize\([^\n]*\n[^\n]*\nfunction attenuate\([^\n]*\n/.exec(
      source
    )?.[0]
  if (!block) throw new Error('the screen point helpers not found in engine.ts')
  return new Function(
    'renderer',
    `${block} return { screen_point, screen_points_resize, attenuate, frame:(rt,up=false)=>{ frame_target=rt; lifted=up; } };`
  ) as (renderer: { domElement: { height: number } }) => {
    screen_point(material: Material, size: number): Material
    screen_points_resize(): void
    attenuate(material: Material): Material
    frame(target: { height: number } | null, up?: boolean): void
  }
}

describe("a ship's floodlights", () => {
  it('stand a little proud of their fittings, and are hidden by what stands before them', () => {
    const line = /\nfunction proud\([^\n]*/.exec(source)?.[0]
    expect(line).toBeDefined()
    const { proud } = new Function(`${line} return { proud };`)() as {
      proud(material: object): { onBeforeCompile(shader: { vertexShader: string }): void }
    }
    const shader = { vertexShader: ShaderLib.points.vertexShader }
    proud({}).onBeforeCompile(shader)
    expect(shader.vertexShader).toMatch(
      /#include <project_vertex>\n\tvec4 nearer=projectionMatrix\*[^\n]*gl_Position\.z=/
    )
    expect(source).toMatch(/proud\(screen_point\(new THREE\.PointsMaterial\(/)
    for (const site of source.match(/new THREE\.PointsMaterial\(\{[^}]*\}\)/g) ?? [])
      expect(site, site).not.toMatch(/depthTest:false/)
  })
})

describe("a ship's lamps", () => {
  it('are fitted dark, every colour of every group, until a frame the world runs in lights them for the deck', () => {
    // fitted while the game was paused they stayed as three made them, all lit: floodlights by day
    const line = /\nfunction lamps_hang\([^\n]*/.exec(source)?.[0]
    expect(line).toBeDefined()
    const lamp = () => ({ visible: true })
    const h = new Function(`const ship_lights=[]; ${line} return { lamps_hang, ship_lights };`)() as {
      lamps_hang(group: object, sets: Record<string, { visible: boolean }[]>): void
      ship_lights: { group: object; sets: Record<string, { visible: boolean }[]> }[]
    }
    const group = { kind: 'status' }
    h.lamps_hang(group, { red: [lamp(), lamp()], green: [lamp()] })
    expect(h.ship_lights).toEqual([{ group, sets: { red: [{ visible: false }, { visible: false }], green: [{ visible: false }] } }])
    expect(source.match(/ship_lights\.push\(/g)).toHaveLength(1) // no lamp hung another way
    for (const points of ['datumPts', 'wavePts', 'ballPts']) expect(source, points).toContain(`${points}.visible=false;`)
    expect(source).toMatch(/const datumPts=ols_points\([^\n]*; datumPts\.visible=false;/)
  })
})

describe('screen-space lights', () => {
  it('take the size they were tuned at on a 1080p screen, scaled with the drawing buffer', () => {
    const canvas = { height: 1620 } // 1080p, supersampled 1.5x
    const { screen_point, screen_points_resize } = points()({ domElement: canvas })
    const ball = screen_point({ size: 1 }, 11)
    const datum = screen_point({ size: 1 }, 7)
    expect([ball.size, datum.size]).toEqual([11, 7]) // the look it was tuned at
    canvas.height = 3240 // a 4K monitor at 100% scaling, supersampled
    screen_points_resize()
    expect([ball.size, datum.size]).toEqual([22, 14]) // the same share of the view
    canvas.height = 1620 * 0.45 // dynamic resolution at its floor
    screen_points_resize()
    expect(ball.size).toBeCloseTo(11 * 0.45, 9)
  })

  it('take the frame\'s pixels, not the canvas\'s, while the faces are drawn at the screen\'s', () => {
    const renderer = { domElement: { height: 1620 } } // the canvas at the screen's pixels
    const { screen_point, screen_points_resize, frame } = points()(renderer)
    frame({ height: 810 }) // the world drawn at half of them into frame_target
    const ball = screen_point({ size: 1 }, 11)
    expect(ball.size).toBeCloseTo(5.5, 9)
    frame({ height: 810 }, true) // the world up on the canvas, and the cockpit drawn there (sharp_lift)
    screen_points_resize()
    expect(ball.size).toBe(11)
    frame(null)
    screen_points_resize()
    expect(ball.size).toBe(11)
  })

  // three scales a world-sized point (sizeAttenuation on) by the canvas's
  // height whatever target is bound, so in frame_target, at half the canvas's
  // rows, a tracer or a runway light drew twice its size.
  it('size the world-sized points by the frame\'s share of the canvas', () => {
    const { screen_points_resize, attenuate, frame } = points()({ domElement: { height: 1620 } })
    const tracer = attenuate({ size: 4 })
    expect(tracer.size).toBe(4) // no frame_target: the canvas is the frame
    frame({ height: 810 }) // the frame at half the canvas's rows
    screen_points_resize()
    expect(tracer.size).toBeCloseTo(2, 9)
    const light = attenuate({ size: 8 }) // made while frame_target is live
    expect(light.size).toBeCloseTo(4, 9)
    frame(null)
    screen_points_resize()
    expect([tracer.size, light.size]).toEqual([4, 8])
  })

  it('registers every world-sized point', () => {
    // every PointsMaterial: one that does not say sizeAttenuation:false is world-sized, three's default
    const made = source.match(/[^\n]{0,40}new THREE\.PointsMaterial\(\{[^}]*\}\)/g) ?? []
    expect(made.length).toBeGreaterThanOrEqual(9)
    for (const site of made)
      expect(site, site).toMatch(
        /sizeAttenuation:false/.test(site)
          ? /screen_point\(new THREE\.PointsMaterial\(/
          : /attenuate\(new THREE\.PointsMaterial\(/
      )
  })

  it('registers every constant-size point, and rescales them whenever the buffer is resized', () => {
    const constant =
      source.match(
        /new THREE\.PointsMaterial\(\{[^}]*sizeAttenuation:false[^}]*\}\)[^;]*/g
      ) ?? []
    expect(constant.length).toBeGreaterThanOrEqual(6)
    for (const site of constant)
      expect(site, site).toMatch(
        /^new THREE\.PointsMaterial\(\{[^}]*\}\),[\w*/ ]+\)/
      )
    for (const site of source.match(/[^\n]*sizeAttenuation:false[^\n]*/g) ?? [])
      expect(site, site).toMatch(/screen_point\(new THREE\.PointsMaterial\(/)
    expect(source).not.toMatch(/const pscale=/)
    expect(source).toMatch(
      /renderer\.setSize\(across,down,false\);[^\n]*\n[^\n]* sharp_frame\([^;]*\); screen_points_resize\(\);/
    )
  })
})
