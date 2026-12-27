// The speeds reference: each aircraft's measured speeds, and their reading for
// the jet as it flies. The figures come from flying the flight model (the world
// repository's games/air/flight/vspeeds_test.go, run with tools/vspeeds.sh) at
// two weights and three altitudes, as KCAS, what the HUD reads. A refresh
// replaces an aircraft's table here, its weights with its cells. The one
// exception is the never-exceed speed, which is not flown: it is the flight
// model's own limit, the same at either weight.

// A cell: the speed at the light and the heavy weight, KCAS; a climb that goes
// vertical at any speed above the stall; or nothing, where the survey could not
// fly it (the landing configuration high up)
export type Cell = readonly [number, number] | 'vertical' | null

export type Table = {
  weights: readonly [number, number] // kg: the light jet and the heavy one the survey flew
  altitudes: readonly [number, number, number] // m above the sea: sea level, 15,000 ft and 30,000 ft
  rows: readonly { id: string; cells: readonly [Cell, Cell, Cell] }[]
}

// The F/A-18C, light at minimum fuel and heavy at the most it may be launched
// at, 48,000 lb, both clean with AIM-9s
const fa18c: Table = {
  weights: [11372, 21770],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[190, 303], [218, 344], [252, 315]] },
    { id: 'vx-ab', cells: [[414, 408], [457, 462], [344, 350]] },
    { id: 'vy-mil', cells: [[415, 414], [439, 444], [330, 333]] },
    { id: 'vy-ab', cells: [[549, 550], [485, 486], [363, 365]] },
    { id: 'vyse', cells: [[417, 433], [446, 448], [333, 338]] },
    { id: 'glide', cells: [[197, 272], [199, 277], [202, 280]] },
    { id: 'corner', cells: [[320, 383], [334, 391], [332, 359]] },
    { id: 'sustained', cells: [[403, 417], [429, 435], [356, 359]] },
    { id: 'tightest', cells: [[173, 157], [115, 187], [190, 238]] },
    { id: 'vs1', cells: [[94, 133], [96, 156], [109, 180]] },
    { id: 'vs0', cells: [[98, 136], [101, 160], null] },
    { id: 'vapp', cells: [[121, 167], [122, 167], null] },
    // past 380 m/s equivalent airspeed the airframe accrues overstress
    // (world games/air/flight/fcs.go), read here as the HUD's KCAS in ISA
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

export const SPEEDS: Readonly<Record<string, Table>> = { fa18c }

// A row's reading: the speed at the jet's weight, and the light and heavy
// speeds around it, all at its altitude; or the cell as it stands
export type Reading = { figure: number; light: number; heavy: number } | 'vertical' | null

const between = (a: number, b: number, t: number) => a + (b - a) * t

// reading answers a row for a jet of mass kg at altitude m. Between two of the
// survey's altitudes both of its speeds are interpolated, and between its
// weights the jet's own; a jet past either end reads that end, as one above
// 30,000 ft reads 30,000 ft. A cell the next altitude cannot be interpolated
// with (a vertical climb, or none) gives way to the nearer of the two.
export function reading(
  table: Table,
  cells: readonly [Cell, Cell, Cell],
  mass: number,
  altitude: number
): Reading {
  const [sea, middle, top] = table.altitudes
  const height = Math.min(Math.max(altitude, sea), top)
  const low = height <= middle ? 0 : 1
  const along =
    (height - table.altitudes[low]) /
    (table.altitudes[low + 1] - table.altitudes[low])
  const below = cells[low]
  const above = cells[low + 1]
  const pair =
    Array.isArray(below) && Array.isArray(above)
      ? ([between(below[0], above[0], along), between(below[1], above[1], along)] as const)
      : along < 0.5
        ? below
        : above
  if (!Array.isArray(pair)) return pair as 'vertical' | null
  const [light, heavy] = pair as readonly [number, number]
  const share = Math.min(
    Math.max((mass - table.weights[0]) / (table.weights[1] - table.weights[0]), 0),
    1
  )
  return {
    figure: Math.round(between(light, heavy, share)),
    light: Math.round(light),
    heavy: Math.round(heavy),
  }
}
