// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The coasts round a jet for a cockpit's map, found from the ground's heights (station.ts
// Game.ground) at a grid of places: where one stands above the sea and the next does
// not, a coast runs between them. A few places are asked of each frame, so that the
// whole map takes a second or two, and the last one shows until the next is ready.

const MILE = 1852, MINUTE = Math.PI / 180

export interface Place { latitude: number; longitude: number } // degrees
export interface Shores {
  step: (at: Place, asks: number) => void // once a frame; asks is how many places it may ask for
  lines: (at: Place) => { north: number; east: number }[][] // m from a place
}

const north_of = (a: Place, b: Place) => (a.latitude - b.latitude) * 60 * MILE
const east_of = (a: Place, b: Place) => (a.longitude - b.longitude) * 60 * MILE * Math.cos(b.latitude * MINUTE)

// shores is a map of cells by cells, each spacing m across, made again round the jet
// once it has gone a quarter of the map's width from the middle.
export function shores(ground: (latitude: number, longitude: number) => number | null, spacing = 3 * MILE, cells = 80): Shores {
  const side = cells + 1, half = (cells * spacing) / 2
  let ready: { middle: Place; lines: [number, number][][] } | null = null // m north and east of its middle
  let work: { middle: Place; land: (boolean | null)[]; next: number } | null = null

  const place = (middle: Place, north: number, east: number): Place => ({
    latitude: middle.latitude + north / (60 * MILE),
    longitude: middle.longitude + east / (60 * MILE * Math.cos(middle.latitude * MINUTE)),
  })
  const dry = (middle: Place, north: number, east: number): boolean | null => {
    const at = place(middle, north, east), high = ground(at.latitude, at.longitude)
    return high === null ? null : high > 0.5
  }

  // crossing is where between two places, one dry and one wet, the coast runs.
  function crossing(middle: Place, a: [number, number], b: [number, number], first: boolean): [number, number] {
    let near = a, far = b
    for (let k = 0; k < 5; k++) {
      const between: [number, number] = [(near[0] + far[0]) / 2, (near[1] + far[1]) / 2]
      if (dry(middle, ...between) === first) near = between
      else far = between
    }
    return [(near[0] + far[0]) / 2, (near[1] + far[1]) / 2]
  }

  // drawn is a finished grid's coasts, each cell's piece joined to its neighbours'.
  function drawn(middle: Place, land: readonly (boolean | null)[]): [number, number][][] {
    const at = (row: number, column: number): [number, number] => [row * spacing - half, column * spacing - half]
    const points = new Map<string, [number, number]>(), joined = new Map<string, string[]>()
    // an edge is named by the place it starts at and whether it runs north or east
    const edge = (row: number, column: number, way: 'n' | 'e'): string | null => {
      const a = land[row * side + column], b = way === 'n' ? land[(row + 1) * side + column] : land[row * side + column + 1]
      if (a === null || b === null || a === undefined || b === undefined || a === b) return null
      const key = `${row},${column},${way}`
      if (!points.has(key)) points.set(key, crossing(middle, at(row, column), way === 'n' ? at(row + 1, column) : at(row, column + 1), a))
      return key
    }
    const join = (a: string, b: string) => {
      for (const [one, other] of [[a, b], [b, a]]) joined.set(one, [...(joined.get(one) ?? []), other])
    }
    for (let row = 0; row < cells; row++)
      for (let column = 0; column < cells; column++) {
        const met = [edge(row, column, 'e'), edge(row, column + 1, 'n'), edge(row + 1, column, 'e'), edge(row, column, 'n')].filter((one) => one !== null)
        for (let k = 0; k + 1 < met.length; k += 2) join(met[k], met[k + 1])
      }
    const lines: [number, number][][] = [], used = new Set<string>()
    // the coasts that run off the map first, from their ends, then the islands
    const starts = [...joined.keys()].sort((a, b) => joined.get(a)!.length - joined.get(b)!.length)
    for (const start of starts) {
      if (used.has(start)) continue
      const line = [points.get(start)!]
      used.add(start)
      let here: string | undefined = start
      for (;;) {
        const next: string | undefined = joined.get(here)!.find((one) => !used.has(one))
        if (!next) break
        used.add(next)
        line.push(points.get(next)!)
        here = next
      }
      if (here !== start && line.length > 2 && joined.get(here)!.includes(start)) line.push(line[0])
      if (line.length > 1) lines.push(line)
    }
    return lines
  }

  return {
    step(at, asks) {
      const far = (middle: Place) => Math.max(Math.abs(north_of(at, middle)), Math.abs(east_of(at, middle)))
      if (work && far(work.middle) > half / 2) work = null
      if (!work) {
        if (ready && far(ready.middle) <= half / 2) return
        work = { middle: { latitude: at.latitude, longitude: at.longitude }, land: [], next: 0 }
      }
      for (let k = 0; k < asks && work.next < side * side; k++, work.next++) {
        const row = Math.floor(work.next / side), column = work.next % side
        work.land.push(dry(work.middle, row * spacing - half, column * spacing - half))
      }
      if (work.next < side * side) return
      ready = { middle: work.middle, lines: drawn(work.middle, work.land) }
      work = null
    },
    lines(at) {
      if (!ready) return []
      const north = north_of(ready.middle, at), east = east_of(ready.middle, at)
      return ready.lines.map((line) => line.map(([n, e]) => ({ north: n + north, east: e + east })))
    },
  }
}
