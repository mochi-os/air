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

// The F/A-18C, light at minimum fuel and heavy at full internal fuel, both
// clean with AIM-9s
const fa18c: Table = {
  weights: [11200, 15600],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[186, 318], [270, 337], [284, 343]] },
    { id: 'vx-ab', cells: ['vertical', [229, 219], [192, 259]] },
    { id: 'vy-mil', cells: [[562, 576], [445, 387], [342, 348]] },
    { id: 'vy-ab', cells: [[600, 530], [463, 475], [354, 273]] },
    { id: 'vyse', cells: [[359, 433], [366, 232], [178, 199]] },
    { id: 'glide', cells: [[223, 263], [225, 266], [229, 274]] },
    { id: 'corner', cells: [[339, 386], [337, 392], [336, 340]] },
    { id: 'sustained', cells: [[373, 470], [408, 437], [326, 328]] },
    { id: 'tightest', cells: [[167, 196], [173, 197], [186, 201]] },
    { id: 'vs1', cells: [[159, 186], [159, 187], [161, 191]] },
    { id: 'vs0', cells: [[110, 126], [108, 126], null] },
    { id: 'vapp', cells: [[126, 148], [126, 147], null] },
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
