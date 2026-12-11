// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

// The displays' screens (#132): each DDI's and the AMPCD's picture on the glass the cockpit's points file lays
// (pit_faces), veiled toward its own colour by its contrast control. engine.ts cannot be imported (WebGL at module
// scope), so what draws them is lifted as text and run against stand-ins.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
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

describe('the screens\' contrast (#132)', () => {
  const contrast = new Function('THREE', `${line('SCREEN_VEIL')} ${lift('screen_contrast')} return screen_contrast;`)(THREE) as (m: THREE.MeshBasicMaterial, d: string) => THREE.MeshBasicMaterial
  // the shader as three builds a basic material's, through the material's own hook
  const compiled = (m: THREE.Material) => { const sh = { fragmentShader: THREE.ShaderLib.basic.fragmentShader, vertexShader: THREE.ShaderLib.basic.vertexShader, uniforms: {} as Record<string, { value: unknown }> }; (m.onBeforeCompile as (s: typeof sh) => void)(sh); return sh }

  it('mixes each screen\'s face toward its veil after the face is sampled, by the uniform the displays\' lighting sets', () => {
    const m = contrast(new THREE.MeshBasicMaterial(), 'left'), sh = compiled(m)
    expect(sh.fragmentShader).toContain('#include <map_fragment>\n\tdiffuseColor.rgb=mix(diffuse*u_veil,diffuseColor.rgb,u_contrast);')
    expect(sh.fragmentShader.indexOf('uniform float u_contrast;')).toBe(0)
    expect(sh.uniforms.u_contrast).toBe(m.userData.contrast) // the one displays_light writes
    expect(THREE.ShaderLib.basic.fragmentShader.match(/#include <map_fragment>/g)).toHaveLength(1) // the token the patch lands on, once
  })

  it('veils a DDI in its own green and the colour AMPCD in grey', () => {
    const veil = (d: string) => (compiled(contrast(new THREE.MeshBasicMaterial(), d)).uniforms.u_veil.value as THREE.Color).getHex()
    const green = new THREE.Color(0x39e07a).multiplyScalar(0.35).getHex(), grey = new THREE.Color(0x9a9a9a).multiplyScalar(0.35).getHex()
    expect([veil('left'), veil('right'), veil('center')]).toEqual([green, green, grey])
  })

  it('leaves the symbology about twice its background at the bottom stop, and the face untouched at the top', () => {
    const floor = Number(/\nconst CONTRAST_FLOOR=([\d.]+);/.exec(source)?.[1])
    const veil = new THREE.Color(0x39e07a).multiplyScalar(0.35), ink = new THREE.Color(0x39e07a), dark = new THREE.Color(0x050b06) // the pages' green and background, as the shader reads them
    const shown = (texel: THREE.Color, k: number) => veil.g * (1 - k) + texel.g * k
    expect(shown(ink, floor) / shown(dark, floor)).toBeCloseTo(2, 0)
    expect([shown(ink, 1), shown(dark, 1)]).toEqual([ink.g, dark.g])
  })

  it('is on every screen, and set each frame from the display\'s contrast', () => {
    expect(lift('pit_faces')).toMatch(/screen_contrast\(new THREE\.MeshBasicMaterial\(\{ map:tex, toneMapped:false \}\),display\)\),"screen_"\+display\);/)
    expect(lift('displays_light')).toMatch(/sc\.mesh\.material\.userData\.contrast\.value=display_contrast\(sc\.display\);/)
  })
})
