// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { BoxGeometry, Mesh, MeshStandardMaterial, Object3D, ShaderLib } from 'three'
import { describe, expect, it } from 'vitest'

import { cover, EXPOSURE, SHUTTER, turning } from './rotorcraft-disc'

const SPEED = 40.4, PERIOD = (2 * Math.PI) / 3 // the H125's main rotor's, rad/s
const mean = (f: (share: number) => number, n = 20000) => Array.from({ length: n }, (_, i) => f((i + 0.5) / n)).reduce((a, b) => a + b) / n

describe('a turning rotor', () => {
  it.each([[0.03, 0.05], [0.03, SPEED / 60], [0.03, SPEED / 30], [0.45, SPEED / 60], [0.45, 0.2], [0.1, 9]])('covers as much of its circle as its blades: %f, turning by %f', (whole, swept) =>
    expect(mean((x) => cover(whole, x * 2 * Math.PI, swept, 3))).toBeCloseTo(whole, 4))
  it('covers a point as long as the blades do, frame after frame', () => {
    const swept = SPEED / 60
    expect(mean((x) => cover(0.03, 1.3 + swept * Math.floor(x * 30000), swept, 3), 30000)).toBeCloseTo(0.03, 3)
  })
  it('shows each blade over the arc it turned through, and one it has passed no more', () => {
    const swept = SPEED / 60, seen = (behind: number) => cover(0.03, behind, swept, 3)
    expect(seen(swept / 2)).toBeCloseTo((0.03 * PERIOD) / swept) // 9% and not 3
    expect([seen(swept + 0.04), seen(-0.04), seen(swept + PERIOD / 2)]).toEqual([0, 0, 0])
    expect(seen(swept / 2 + PERIOD)).toBeCloseTo(seen(swept / 2))
  })
  it('is one even disc once each blade reaches the next in a frame', () => {
    for (const behind of [0, 0.7, 2, -1]) expect(cover(0.05, behind, PERIOD, 3)).toBeCloseTo(0.05)
  })

  const rotor = { blades: 3, axis: [0, -1, 0], first: [-1, 0, 0] }
  const made = () => {
    const aircraft = new Object3D(), shared = new MeshStandardMaterial({ name: 'rotor_disc', vertexColors: true, transparent: true })
    const mesh = new Mesh(new BoxGeometry(), shared)
    mesh.name = 'rotor_main_disc'
    aircraft.add(mesh)
    return { aircraft, mesh, shared }
  }
  it('gathers a sixtieth of a second to a film camera’s, and stands as it was while the game does', () => {
    const disc = turning(made().aircraft, 'rotor_main_disc', rotor)!
    disc.turn(1, SPEED, 0)
    expect(disc.swept()).toBeCloseTo(SPEED * EXPOSURE)
    disc.turn(1, SPEED, 1 / 55)
    expect(disc.swept()).toBeCloseTo(SPEED / 55)
    disc.turn(1, SPEED, 0)
    expect(disc.swept()).toBeCloseTo(SPEED / 55)
    disc.turn(1, SPEED, 1 / 10)
    expect(disc.swept()).toBeCloseTo(SPEED * SHUTTER)
    expect(cover(0.03, disc.swept() / 2, disc.swept(), 3), 'plain to see, however slow the game').toBeGreaterThan(2 * 0.03)
    disc.turn(2, SPEED, 1 / 144)
    expect(disc.swept()).toBeCloseTo(SPEED * EXPOSURE)
  })
  it('draws it through a material of its own', () => {
    const { aircraft, mesh, shared } = made()
    expect(turning(aircraft, 'rotor_tail_disc', rotor)).toBeNull()
    turning(aircraft, 'rotor_main_disc', rotor)
    const own = mesh.material
    expect([own === shared, own.name, own.vertexColors, own.transparent, mesh.userData.turning]).toEqual([false, 'rotor_disc', true, true, true])
    const shader = { uniforms: {} as Record<string, unknown>, vertexShader: ShaderLib.physical.vertexShader, fragmentShader: ShaderLib.physical.fragmentShader }
    own.onBeforeCompile(shader as never, null as never)
    expect(shader.vertexShader).toContain('rotor_place = position;')
    expect(shader.fragmentShader).toContain('diffuseColor.a *= rotor_cover( vColor.a );')
    expect(shader.fragmentShader).toContain('float rotor_cover(')
    expect(Object.keys(shader.uniforms)).toEqual(['rotor_turn', 'rotor_first', 'rotor_side'])
  })
})
