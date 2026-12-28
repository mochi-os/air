// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Letters an aircraft with its player's registration (registration.ts), on the
// faces a model carries for it: the material named registration. The faces'
// texture coordinates are in capitals' heights from the lettering's middle,
// along the line as it is read and up (tools/sr22/exterior.py lettering), so a
// registration of any length lies at one size until it runs out of room, and
// then smaller. The letters are block capitals in the proportions registration
// marks are held to (ICAO Annex 7, 14 CFR 45.29): strokes a sixth of the height,
// letters and hyphens two thirds as wide as high, the I a stroke and the M and W
// wider, and a quarter of a letter's width between them.
import * as THREE from 'three'

export const HIGH = 12 // a letter's height, in the units its lines are drawn in
const THICK = 2 // a stroke's width
const GAP = 2 // between letters

// Glyph is a letter: its width, and the middles of its strokes from its bottom
// left corner, [across, up, the radius its corner there is rounded to]. What a
// stroke reaches past the letter's own box is cut off, so a slanted one ends
// level.
type Glyph = [wide: number, ...lines: number[][][]]

export const GLYPHS: Record<string, Glyph> = {
  '-': [8, [[0, 6], [8, 6]]],
  '0': [8, [[4, 11], [7, 11, 3], [7, 1, 3], [1, 1, 3], [1, 11, 3], [4, 11]]],
  '1': [4.4, [[3.4, 0], [3.4, 12]], [[3.4, 11.4], [-0.6, 8.2]]],
  '2': [8, [[1, 8], [1, 11, 2.9], [7, 11, 2.9], [7, 6.9, 2.8], [0.6, 0.5]], [[0, 1], [8, 1]]],
  '3': [8, [[1, 8.5], [1, 11, 2.45], [7, 11, 2.45], [7, 6.1, 2.45], [3.2, 6.1]], [[3.2, 6.1], [7, 6.1, 2.55], [7, 1, 2.55], [1, 1, 2.55], [1, 3.6]]],
  '4': [8, [[5.8, 0], [5.8, 12]], [[5.72, 12.6], [1.2, 3.6], [8, 3.6]]],
  '5': [8, [[7.5, 11], [1.2, 11], [1.2, 6.9], [7, 6.9, 2.95], [7, 1, 2.95], [1, 1, 2.95], [1, 4]]],
  '6': [8, [[7, 8.8], [7, 11, 2.2], [1, 11, 3], [1, 1, 2.8], [7, 1, 2.8], [7, 6.6, 2.8], [1, 6.6, 2.8], [1, 3.8]]],
  '7': [8, [[0, 11], [6.9, 11], [2.6, -1]]],
  '8': [8, [[4, 11], [6.7, 11, 2.4], [6.7, 6.2, 2.4], [1.3, 6.2, 2.4], [1.3, 11, 2.4], [4, 11]], [[4, 6.2], [7, 6.2, 2.6], [7, 1, 2.6], [1, 1, 2.6], [1, 6.2, 2.6], [4, 6.2]]],
  '9': [8, [[1, 3.2], [1, 1, 2.2], [7, 1, 3], [7, 11, 2.8], [1, 11, 2.8], [1, 5.4, 2.8], [7, 5.4, 2.8], [7, 8.2]]],
  A: [8, [[0.75, -1], [4.25, 13]], [[7.25, -1], [3.75, 13]], [[2, 3.8], [6, 3.8]]],
  B: [8, [[1, 0], [1, 12]], [[1, 11], [6.7, 11, 2.4], [6.7, 6.2, 2.4], [1, 6.2]], [[1, 6.2], [7, 6.2, 2.6], [7, 1, 2.6], [1, 1]]],
  C: [8, [[7, 8], [7, 11, 3], [1, 11, 3], [1, 1, 3], [7, 1, 3], [7, 4]]],
  D: [8, [[1, 0], [1, 12]], [[1, 11], [7, 11, 4], [7, 1, 4], [1, 1]]],
  E: [8, [[1, 0], [1, 12]], [[1, 11], [8, 11]], [[1, 6.1], [7, 6.1]], [[1, 1], [8, 1]]],
  F: [8, [[1, 0], [1, 12]], [[1, 11], [8, 11]], [[1, 5.9], [7, 5.9]]],
  G: [8, [[7, 8.3], [7, 11, 2.7], [1, 11, 3], [1, 1, 3], [7, 1, 3], [7, 5.4], [4.2, 5.4]]],
  H: [8, [[1, 0], [1, 12]], [[7, 0], [7, 12]], [[1, 6], [7, 6]]],
  I: [2, [[1, 0], [1, 12]]],
  J: [8, [[7, 12], [7, 1, 3], [1, 1, 3], [1, 4.2]]],
  K: [8, [[1, 0], [1, 12]], [[0.9, 3.9], [7.6, 13]], [[3, 6.8], [7.4, -1]]],
  L: [8, [[1, 0], [1, 12]], [[1, 1], [8, 1]]],
  M: [10, [[1, 0], [1, 12]], [[9, 0], [9, 12]], [[0.6, 12.95], [5, 2.5], [9.4, 12.95]]],
  N: [8, [[1, 0], [1, 12]], [[7, 0], [7, 12]], [[0.6, 13], [7.4, -1]]],
  O: [8, [[4, 11], [7, 11, 3], [7, 1, 3], [1, 1, 3], [1, 11, 3], [4, 11]]],
  P: [8, [[1, 0], [1, 12]], [[1, 11], [7, 11, 2.8], [7, 5.4, 2.8], [1, 5.4]]],
  Q: [8, [[4, 11], [7, 11, 3], [7, 1, 3], [1, 1, 3], [1, 11, 3], [4, 11]], [[4.2, 4], [7.9, -0.4]]],
  R: [8, [[1, 0], [1, 12]], [[1, 11], [7, 11, 2.8], [7, 5.4, 2.8], [1, 5.4]], [[4.1, 5.5], [7.35, -1]]],
  S: [8, [[7, 8.5], [7, 11, 2.45], [1, 11, 2.45], [1, 6.1, 2.45], [7, 6.1, 2.55], [7, 1, 2.55], [1, 1, 2.55], [1, 3.6]]],
  T: [8, [[0, 11], [8, 11]], [[4, 0], [4, 12]]],
  U: [8, [[1, 12], [1, 1, 3], [7, 1, 3], [7, 12]]],
  V: [8, [[0.75, 13], [4.25, -1]], [[7.25, 13], [3.75, -1]]],
  W: [12, [[0.8, 13], [3.7, -1]], [[3.3, -1], [6.2, 13]], [[5.8, 13], [8.7, -1]], [[8.3, -1], [11.2, 13]]],
  X: [8, [[0.68, -1], [7.32, 13]], [[7.32, -1], [0.68, 13]]],
  Y: [8, [[0.73, 13], [4, 5.2], [7.27, 13]], [[4, 0], [4, 5.6]]],
  Z: [8, [[0, 11], [8, 11]], [[0, 1], [8, 1]], [[1.2, 1], [6.8, 11]]],
}

// long is how long a registration is, in capitals' heights.
export function long(text: string): number {
  return ([...text].reduce((sum, ch) => sum + GLYPHS[ch][0] + GAP, 0) - GAP) / HIGH
}

const SHARP = 384 // the picture's pixels to a capital's height: 32 an inch, for a look from a few feet
const MARGIN = 0.1 // clear picture round the lettering, capitals' heights, so its edge texels are blank

// fitted is how a registration lies on a face `room` capitals' heights long:
// its picture's width and height in capitals' heights, and how much smaller
// than full size it is drawn to fit.
export function fitted(text: string, room: number): { width: number; height: number; size: number } {
  const width = long(text) + 2 * MARGIN
  return { width, height: 1 + 2 * MARGIN, size: Math.min(1, room / width) }
}

// picture draws a registration white on black, how much of each point it covers.
function picture(text: string, width: number, height: number): HTMLCanvasElement {
  const canvas = document.createElement('canvas')
  canvas.width = Math.ceil(width * SHARP)
  canvas.height = Math.ceil(height * SHARP)
  const pen = canvas.getContext('2d')
  if (!pen) return canvas
  pen.fillStyle = '#000'
  pen.fillRect(0, 0, canvas.width, canvas.height)
  pen.translate(canvas.width / 2, canvas.height / 2)
  pen.scale(canvas.width / width / HIGH, -canvas.height / height / HIGH)
  pen.translate((-long(text) * HIGH) / 2, -HIGH / 2)
  pen.strokeStyle = '#fff'
  pen.lineWidth = THICK
  for (const ch of text) {
    const [wide, ...lines] = GLYPHS[ch]
    pen.save()
    pen.beginPath()
    pen.rect(0, 0, wide, HIGH)
    pen.clip()
    pen.beginPath()
    for (const line of lines) {
      pen.moveTo(line[0][0], line[0][1])
      for (let i = 1; i < line.length; i++) {
        const [x, y, round = 0] = line[i]
        if (round) pen.arcTo(x, y, line[i + 1][0], line[i + 1][1], round)
        else pen.lineTo(x, y)
      }
    }
    pen.stroke()
    pen.restore()
    pen.translate(wide + GAP, 0)
  }
  return canvas
}

const lettered = new WeakMap<THREE.Mesh, THREE.MeshStandardMaterial>() // the finish each face was given here: its own, where a clone's others are shared

// letter puts a registration on every face of a model that takes one, in place
// of the one it had, and answers whether there was any.
export function letter(root: THREE.Object3D, text: string): boolean {
  let any = false
  root.traverse((object) => {
    const face = object as THREE.Mesh
    const finish = face.material as THREE.MeshStandardMaterial
    if (!face.isMesh || Array.isArray(finish) || finish.name !== 'registration') return
    const place = face.geometry.getAttribute('uv')
    let room = 0
    for (let i = 0; i < place.count; i++) room = Math.max(room, 2 * Math.abs(place.getX(i)))
    const { width, height, size } = fitted(text, room)
    const map = new THREE.CanvasTexture(picture(text, width, height))
    map.generateMipmaps = true
    map.minFilter = THREE.LinearMipmapLinearFilter
    map.anisotropy = 8 // seen along the tail as often as square on
    map.repeat.set(1 / (width * size), 1 / (height * size))
    map.offset.set(0.5, 0.5)
    const paint = finish.clone()
    paint.alphaMap = map
    paint.opacity = 1
    paint.transparent = true
    paint.depthWrite = false
    paint.polygonOffset = true // the face stands 1 mm off the skin, less than the depth buffer tells apart far off
    paint.polygonOffsetFactor = paint.polygonOffsetUnits = -2
    const before = lettered.get(face)
    before?.alphaMap?.dispose()
    before?.dispose()
    lettered.set(face, paint)
    face.material = paint
    face.userData.lettered = true // the jet's own to dispose (engine.ts jet_owned)
    any = true
  })
  return any
}
