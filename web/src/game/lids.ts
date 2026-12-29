// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The lids over a ship's launch cells and the hatches her launchers' exhaust leaves
// by (claude/plans/air-defences.md, Points file). A ship has a hundred or so, so her
// model holds one of each pattern, its origin on its hinge and reaching aft of it,
// and her file says where each cell is; engine.ts copies the one to all its places.
// In her own frame: x to the bow, y up from the water at rest, z to starboard, metres.

type Point = [number, number, number]

// A Cell is a launch cell, or a hatch: position is the middle of its closed lid's
// top, direction the way it points where that is not straight up, hinge the bearing
// from there to the hinge, degrees from the bow and positive to port, and open how
// far the lid swings, degrees. One without a hinge is a cover, gone once it is fired
export interface Cell {
  group: string
  number: number
  pattern: string
  position: Point
  direction?: Point
  hinge: number | null
  open: number | null
}

// A Pattern is the node of the model that is copied, and where the middle of its top
// is in that node's own frame
export interface Pattern {
  node: string
  middle: Point
}

export interface Lidded {
  cells: Cell[]
  vents: Cell[]
  lids: Record<string, Pattern>
}

// Kind is which of her lists a lid is in: a cell and a hatch may share a number
export type Kind = 'cells' | 'vents'

export interface Copy {
  name: string
  cell: Cell
}

// named is a lid's own name on its ship
export function named(kind: Kind, group: string, number: number): string {
  return `${kind} ${group} ${number}`
}

// Covered is a launcher that trains and elevates. One whose tubes are closed until they are fired
// names the node of her model that holds all its covers, which go as their missiles leave and are
// on again once it is filled. Each lies over the muzzle nearest it, whose place in the list,
// counted from 1, is its number
export interface Covered {
  name: string
  covers?: string
  muzzles?: Point[]
}

// has tells whether a ship has such a lid: over a launch cell or a tube ("cells"), or a hatch
export function has(
  ship: Pick<Lidded, Kind> & { mounts?: Covered[] },
  kind: Kind,
  group: string,
  number: number
): boolean {
  return (
    ship[kind].some((v) => v.group === group && v.number === number) ||
    (kind === 'cells' &&
      !!ship.mounts?.some(
        (m) => m.covers && m.name === group && !!m.muzzles?.[number - 1]
      ))
  )
}

// parted sorts the triangles of a launcher's covers by the muzzle nearest each one's middle: for
// each muzzle, where in the index its corners stand. at is where a corner is, in the muzzles' frame
export function parted(
  index: ArrayLike<number>,
  at: (corner: number) => Point,
  muzzles: Point[]
): number[][] {
  const out: number[][] = muzzles.map(() => [])
  for (let i = 0; i + 2 < index.length; i += 3) {
    const [a, b, c] = [at(index[i]), at(index[i + 1]), at(index[i + 2])]
    let [least, nearest] = [Infinity, 0]
    muzzles.forEach((m, n) => {
      const off = Math.hypot(...m.map((v, k) => (a[k] + b[k] + c[k]) / 3 - v))
      if (off < least) [least, nearest] = [off, n]
    })
    out[nearest].push(i, i + 1, i + 2)
  }
  return out
}

// copies are the lids to draw, by the pattern they are copied from
export function copies(ship: Lidded): (Pattern & { list: Copy[] })[] {
  const all = (['cells', 'vents'] as const).flatMap((kind) =>
    ship[kind].map((cell) => ({
      name: named(kind, cell.group, cell.number),
      cell,
    }))
  )
  const absent = all.find((v) => !ship.lids[v.cell.pattern])
  if (absent)
    throw new Error(
      `the ship file has no lid of the pattern ${absent.cell.pattern}`
    )
  return Object.entries(ship.lids)
    .map(([pattern, lid]) => ({
      ...lid,
      list: all.filter((v) => v.cell.pattern === pattern),
    }))
    .filter((v) => v.list.length)
}

// laid is where a lid lies, its share of the way open from 0 to 1, as the sixteen
// numbers of the matrix that takes its pattern's node there, column by column; null
// for a cover that is gone
export function laid(cell: Cell, middle: Point, share = 0): number[] | null {
  const part = Math.min(1, Math.max(0, share))
  if (cell.hinge === null && part > 0) return null
  const bearing = ((cell.hinge ?? 0) * Math.PI) / 180
  const swing = (-(cell.open ?? 0) * part * Math.PI) / 180 // what reaches aft of the hinge goes up
  const [c, s] = [Math.cos(bearing), Math.sin(bearing)]
  const [e, f] = [Math.cos(swing), Math.sin(swing)]
  // turned to its bearing, then leant the shortest way from upright to the cell's direction
  const turned = (v: Point): Point =>
    tilted([c * v[0] + s * v[2], v[1], c * v[2] - s * v[0]], cell.direction)
  const [x, y, z] = [turned([e, f, 0]), turned([-f, e, 0]), turned([0, 0, 1])]
  const off = turned(middle)
  const at = cell.position.map((v, k) => v - off[k])
  return [...x, 0, ...y, 0, ...z, 0, ...at, 1]
}

function tilted(v: Point, direction?: Point): Point {
  if (!direction) return v
  const size = Math.hypot(...direction)
  const [a, b, d] = direction.map((k) => k / size)
  // about the level line square to the lean (d, 0, -a), by the angle whose cosine is b
  const along = (d * v[0] - a * v[2]) / (1 + b)
  return [
    b * v[0] + a * v[1] + d * along,
    b * v[1] - a * v[0] - d * v[2],
    b * v[2] + d * v[1] - a * along,
  ]
}
