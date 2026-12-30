// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// What a flight's start works out that rests on nothing but what it is given,
// by name: what the worker can do ahead of it (preparer.ts). The engine and the
// sounds call the same functions themselves where the worker has not answered.
import { airstream_shape } from './airstream'
import { tables } from './atmosphere'
import { detail } from './detail'
import { brown_shape, LENGTH, white_shape } from './noise'
import { shot } from './shots'
import { rough, sea } from './spectrum'
import { crackle_shape, fan_shape, hiss_shape, roar_shape } from './turbofan'

// loop is one of the sounds that go round (noise.ts laid), by the name it is laid
// under; a fan's says how many blades it has.
export function loop(name: string): Float32Array {
  const samples = new Float32Array(LENGTH)
  const [kind, blades] = name.split(' ')
  if (kind === 'fan') fan_shape(samples, Number(blades))
  else LOOPS[kind](samples)
  return samples
}
const LOOPS: Record<string, (d: Float32Array) => void> = {
  white: white_shape,
  brown: brown_shape,
  airstream: airstream_shape,
  roar: roar_shape,
  crackle: crackle_shape,
  hiss: hiss_shape,
}

export const JOBS: Record<string, (...given: any[]) => unknown> = { air: tables, detail, loop, rough, shot, waves: sea }
