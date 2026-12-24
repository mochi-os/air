// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Letters an aircraft with its player's registration (registration.ts), on the
// faces a model carries for it: the material named registration. The faces'
// texture coordinates are in capitals' heights from the lettering's middle,
// along the line as it is read and up (tools/sr22/exterior.py lettering), so a
// registration of any length lies at one size until it runs out of room, and
// then smaller.
import * as THREE from 'three'
import { STROKE, span, strokes } from './legends'

const SHARP = 192 // the picture's pixels to a capital's height
const MARGIN = 0.1 // clear picture round the lettering, capitals' heights, so its edge texels are blank

// fitted is how a registration lies on a face `room` capitals' heights long:
// its picture's width and height in capitals' heights, and how much smaller
// than full size it is drawn to fit.
export function fitted(text: string, room: number): { width: number; height: number; size: number } {
  const long = span(text)
  return { width: long + 2 * MARGIN, height: 1 + 2 * MARGIN, size: Math.min(1, room / (long + 2 * MARGIN)) }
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
  pen.scale(canvas.width / width, -canvas.height / height)
  pen.strokeStyle = '#fff'
  pen.lineWidth = STROKE
  pen.lineCap = 'round'
  pen.beginPath()
  for (const [x0, y0, x1, y1] of strokes(text)) {
    pen.moveTo(x0, y0)
    pen.lineTo(x1, y1)
  }
  pen.stroke()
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
    any = true
  })
  return any
}
