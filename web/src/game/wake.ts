// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Each ship's bow wave and wake, which the sea's shader draws from where the
// ship is and where she has been. Nothing here is a setting or a guess per
// ship: the shapes come from her waterline (the ship file's, so a new hull
// brings its own) and her speed through the water, and the sea's own state
// decides how long the wake lasts.
//
// - The bow wave: a wave, one smooth surface, not shapes painted on the sea.
//   Her stem heaps up a ridge of water that runs off either side along the
//   edge of the Kelvin wedge, its height the measured one for a fine bow
//   (growing as the square of her speed at low speed, nearer the speed at
//   high) and its length her bow's own and its wavelength's. Its slope shades
//   the sea, and it breaks white as it stands, in patches laid in the water.
//   At steerage way it is a ripple; at 10 kt a little white at the stem; at
//   full speed it breaks for a third of her length, mostly under the deck
//   overhanging her bow until it runs out past.
// - The sea against her: in a working sea its waves break white where they
//   meet the hull, at any speed, most where the hull faces into them (the bow,
//   when she heads into the wind). The white is thrown out off her and left
//   behind in the water as she steams on.
// - The wake: the screws' wash, about the hull's breadth and spreading slowly,
//   white at the stern, then pale green where the churned water rises, then a
//   long smooth band where it has flattened the ripples. It follows the path
//   the stern swept, so it bends through her turns. The screws churn the water
//   for some distance astern at any speed, so a slow ship's wash is fainter but
//   no shorter. At speed they churn it far harder: it is half as broad again,
//   its white lasting most of a kilometre and its smooth band kilometres, as
//   long as the sea lets them. Its pattern is laid in the water, which she
//   leaves behind.
// - The Kelvin waves: the V of ridges either side of the track, 19.47 degrees
//   off it, their wavelength 2 pi v^2 / g (150 m at 30 kt, 4 m at 5 kt, where
//   the chop hides them). They come from the hull's wave-making, which is
//   nothing at steerage way and grows with the Froude number.
//
// Every host flies the same track (the core's, or the recording's), so every
// player sees the same wake behind the same ship.

export const AGE = 1800 // s: how far back the wake is drawn: a real carrier's stays in sight for tens of kilometres
export const STEP = 2 // s: how often where the ship has been is sampled
export const POINTS = 73 // points of the path the stern swept that the shader reads
const CLOSE = 720 // s: as far back as its first 40 points close up toward the ship (see ago)
export const GROUP = 8 // stretches of the path to a group: the shader skips a group whose reach a point lies past
export const GROUPS = (POINTS - 1) / GROUP
export const HULL = 21 // the shader's waterline: up to 42 stations, two to a vec4
export const REACH = 10 // hull lengths astern of the stem the Kelvin waves are drawn to
export const BAND = 1.3 // the wash's greatest half-width, in hull breadths at its age (see WAKE)
export const LANE = 1200 // m: the length the long lanes the wash lies in repeat over along the track
export const LANE_OVER = 1875 // m: and for those laid over them, which meet them again only after 30 km
export const WANDER = 3000 // m: the same for the wandering of its edges
export const TRAIL = 2048 // texels of her trail: the water's age and her speed when her stern churned it, by distance astern
export const LAID = 240000 // m: how far the stern's travel is counted before it starts again, whole repeats of all three; the foam's threads alone are laid anew then, after four hours at 30 kt

// Pose is the ship at a moment: her reference point, heading (radians, as the
// flight core counts them: forward is (cos, -sin)) and speed through the water.
// A speed that is not finite is read off where she went.
export interface Pose {
  x: number
  z: number
  heading: number
  speed: number
}

// reading is the ship as the flight core's carrier export answers for a time,
// [x, z, heading, closed, way, known]: her reference point and heading, the
// deck closed (turning, or steaming away from the wind), her speed through the
// water and the earliest time her track covers. A core that predates the
// speed reports none (NaN) and its track as covering every time. Null for
// anything else: no core yet, or one without a ship.
export function reading(
  pose: unknown
): (Pose & { closed: boolean; known: number }) | null {
  if (
    !Array.isArray(pose) ||
    pose.length < 4 ||
    !pose.slice(0, 4).every(Number.isFinite)
  )
    return null
  const speed = pose.length > 4 && Number.isFinite(pose[4]) ? pose[4] : NaN
  const known = pose.length > 5 && !Number.isNaN(pose[5]) ? pose[5] : -Infinity
  return {
    x: pose[0],
    z: pose[1],
    heading: pose[2],
    closed: pose[3] > 0,
    speed,
    known,
  }
}

// Waterline is the ship file's: the waterline's ends in x and its port and
// starboard z at stations evenly spaced from the stern to the stem, in the
// deck frame (x forward, z to starboard).
export interface Waterline {
  stern: number
  stem: number
  sides: number[][]
}

// Screws is the ship file's: how far each pair of screws stands either side
// of her centre line (a single screw on it at 0), and their diameter, metres.
export interface Screws {
  lateral: number[]
  diameter: number
}

// ago is how long ago point i of the path the stern swept is: its first 40
// points close together near the ship, where the wake is busiest, apart as the
// square of their number out to CLOSE, and the rest evenly apart, as far apart
// as those, back to AGE.
function ago(i: number) {
  const bend = 40
  return i <= bend
    ? CLOSE * (i / bend) ** 2
    : CLOSE + ((AGE - CLOSE) * (i - bend)) / (POINTS - 1 - bend)
}

// needed is the points of a path [x, z, run, ...] her way cannot do without: its
// ends, and those it bends at. Every one left out lies within a hand's breadth of
// the line between those kept near her stern, and half a metre far astern. From
// each point kept, the next is the furthest whose line passes within reach of all
// between: the directions that do narrow with each point passed.
function needed(swept: number[][]) {
  const kept = swept.slice(0, 1)
  for (let from = 0; from + 1 < swept.length; ) {
    const [x, z] = swept[from]
    let way: number[] | null = null
    let least = -Infinity
    let most = Infinity
    let to = from + 1
    for (let i = from + 1; i < swept.length; i++) {
      const [dx, dz] = [swept[i][0] - x, swept[i][1] - z]
      if (!way && Math.hypot(dx, dz) > 0.01) way = [dx, dz]
      if (way) {
        const size = Math.hypot(way[0], way[1])
        const ahead = (dx * way[0] + dz * way[1]) / size
        if (ahead <= 0) break
        const lean = (dz * way[0] - dx * way[1]) / size / ahead
        if (lean < least || lean > most) break
        const off = Math.min(0.02 + 0.0005 * swept[i][2], 0.5) / ahead
        least = Math.max(least, lean - off)
        most = Math.min(most, lean + off)
      }
      to = i
    }
    kept.push(swept[to])
    from = to
  }
  return kept
}

// point is a place in the ship's own frame (fore-aft, to starboard) in the world.
export function point(pose: Pose, fore: number, lateral: number) {
  const c = Math.cos(pose.heading)
  const s = Math.sin(pose.heading)
  return {
    x: pose.x + fore * c + lateral * s,
    z: pose.z - fore * s + lateral * c,
  }
}

// before is where a ship steaming steadily on was seconds earlier: the pose a
// host takes for her before the earliest time her track covers.
export function before(pose: Pose, seconds: number): Pose {
  const back = pose.speed * seconds
  return {
    x: pose.x - Math.cos(pose.heading) * back,
    z: pose.z + Math.sin(pose.heading) * back,
    heading: pose.heading,
    speed: pose.speed,
  }
}

function angle(value: number) {
  return value - 2 * Math.PI * Math.round(value / (2 * Math.PI))
}

// blend is the pose the fraction f of the way from a to b.
function blend(a: Pose, b: Pose, f: number): Pose {
  return {
    x: a.x + (b.x - a.x) * f,
    z: a.z + (b.z - a.z) * f,
    heading: a.heading + angle(b.heading - a.heading) * f,
    speed: a.speed + (b.speed - a.speed) * f,
  }
}

// hull is the waterline as the shader reads it: [stern, stem, station
// spacing, stations], the stations two to a vec4, and the greatest breadth;
// and her screws, up to four pairs' offsets from her centre line (-1 for
// none) and their diameter (0 for a ship without them, which draws no races).
// BOW is the bow wave's height coefficient and Froude speed for a ship that
// gives neither entrance nor draught: the Nimitz model's waterline, tan a 0.11
// and 11.3 m, which the Ford shares (the same hull form, dote2019) until her
// own bow's waterline is measured
export const BOW = [0.2435, 10.53]

// bow is the bow wave's height coefficient, 2.2 tan a / cos a for her
// waterline's half entrance angle a (degrees), and the speed her draught
// (metres) makes a Froude number of one, sqrt(g d), for the shader's wake_bow
function bow(entrance: number, draught: number): number[] {
  const a = (entrance * Math.PI) / 180
  return [(2.2 * Math.tan(a)) / Math.cos(a), Math.sqrt(9.81 * draught)]
}

export function hull(waterline: Waterline, screws?: Screws, shape?: { entrance: number; draught: number }) {
  const sides = waterline.sides.slice(0, HULL * 2)
  const count = sides.length
  const stations = new Float32Array(HULL * 4)
  sides.forEach((side, i) => {
    stations[i * 2] = side[0]
    stations[i * 2 + 1] = side[1]
  })
  return {
    span: [
      waterline.stern,
      waterline.stem,
      (waterline.stem - waterline.stern) / Math.max(count - 1, 1),
      count,
    ],
    stations,
    beam: Math.max(...sides.map((side) => side[1] - side[0])),
    screws: [0, 1, 2, 3].map((i) => screws?.lateral[i] ?? -1),
    screw: screws?.diameter ?? 0,
    bow: shape ? bow(shape.entrance, shape.draught) : BOW,
  }
}

// Wake keeps where the ship has been, sampled every STEP seconds of the clock
// that poses her, and hands the shader the path her stern swept.
export class Wake {
  times: number[] = []
  poses: Pose[] = []
  // How far her stern has gone, counted from where the wake began (wrapped at
  // LAID), and where it was when last counted. A point of the wake the run
  // back from the stern reaches lies this less the run along her stern's way:
  // a place in the water, which the wash's pattern is laid by.
  travelled = 0
  mark: { x: number; z: number; time: number } | null = null

  // follow brings the history up to time from pose_at, the ship at any time
  // (null where there is none). A clock that went back - a new flight, a
  // replay sought back - or leapt past the whole wake starts it over, filled
  // from pose_at as far back as it is drawn.
  follow(time: number, pose_at: (time: number) => Pose | null) {
    const last = this.times.length ? this.times[this.times.length - 1] : NaN
    if (!(time >= last) || time - last > AGE) {
      this.times = []
      this.poses = []
    }
    const from = this.times.length
      ? this.times[this.times.length - 1] + STEP
      : Math.ceil((time - AGE - STEP) / STEP) * STEP
    for (let t = from; t <= time + 1e-9; t += STEP) {
      const pose = pose_at(t)
      if (!pose || ![pose.x, pose.z, pose.heading].every(Number.isFinite))
        continue
      this.times.push(t)
      this.poses.push({ ...pose })
    }
    // Speeds a source does not give are read off the step to the next sample.
    for (let i = 0; i < this.poses.length; i++) {
      if (Number.isFinite(this.poses[i].speed)) continue
      const j = i + 1 < this.poses.length ? i + 1 : i - 1
      if (j < 0) {
        this.poses[i].speed = 0
        continue
      }
      const a = this.poses[Math.min(i, j)]
      const b = this.poses[Math.max(i, j)]
      this.poses[i].speed =
        Math.hypot(b.x - a.x, b.z - a.z) /
        Math.max(this.times[Math.max(i, j)] - this.times[Math.min(i, j)], 1e-6)
    }
    let drop = 0
    while (drop + 1 < this.times.length && this.times[drop + 1] < time - AGE)
      drop++
    if (drop) {
      this.times.splice(0, drop)
      this.poses.splice(0, drop)
    }
  }

  // at is the ship at a time inside the history, between its samples; null
  // before its first.
  at(time: number): Pose | null {
    const n = this.times.length
    if (!n || time < this.times[0] - 1e-9) return null
    let i = n - 1
    while (i > 0 && this.times[i] > time) i--
    const a = this.poses[i]
    if (i === n - 1 || time <= this.times[i]) return { ...a }
    return blend(
      a,
      this.poses[i + 1],
      (time - this.times[i]) / (this.times[i + 1] - this.times[i])
    )
  }

  // path writes the shader's uniforms: points (up to POINTS of [x, z, run,
  // age]: where her stern was, relative to her reference point now, the
  // distance along the path to it, and how long ago, from now back AGE, closer
  // together near the ship where the wake is busiest, and only those her way
  // bends at (needed), since every pixel in reach searches them), trail (TRAIL of [age, speed]: how long ago her stern
  // passed, and how fast she went, every step metres astern along the way it
  // went, read from her whole history, so that what she did at a moment lies
  // in the water where she did it, not wherever the points fall) and groups
  // (GROUPS of [x, z, radius, reach]: a circle about each run of GROUP
  // stretches, and how far off it anything they draw reaches - the wash, and
  // the Kelvin waves out to REACH hull lengths; a negative radius is a group
  // past the path's end). Returns how many points it wrote, a box along her way
  // holding everything drawn, the bow wave included (the way it lies, and its
  // middle and half its size along and across that), the Kelvin waves' reach, her
  // speed now, how far her stern has travelled and the trail's step.
  path(
    time: number,
    now: Pose,
    waterline: Waterline,
    points: Float32Array,
    trail: Float32Array,
    groups: Float32Array
  ) {
    const length = waterline.stem - waterline.stern
    const first = waterline.sides[0]
    const lateral = first ? (first[0] + first[1]) / 2 : 0
    const beam = Math.max(...waterline.sides.map((side) => side[1] - side[0]))
    let speed = now.speed
    if (!Number.isFinite(speed))
      speed = this.poses.length ? this.poses[this.poses.length - 1].speed : 0
    const current = { ...now, speed }
    // Her stern's travel since last counted; counting starts over with the wake.
    const stern = point(current, waterline.stern, lateral)
    const mark = this.mark
    if (mark && time >= mark.time && time - mark.time <= AGE)
      this.travelled =
        (this.travelled + Math.hypot(stern.x - mark.x, stern.z - mark.z)) % LAID
    else this.travelled = 0
    this.mark = { x: stern.x, z: stern.z, time }
    // Since the newest sample she has moved on to now: a time between them lies between the two.
    const newest = this.times.length
      ? this.times[this.times.length - 1]
      : -Infinity
    const when = (t: number) => {
      if (t < newest) return this.at(t)
      const sample = this.poses[this.poses.length - 1]
      return sample && time > newest
        ? blend(sample, current, (t - newest) / (time - newest))
        : current
    }
    let run = 0
    const swept: number[][] = []
    for (let i = 0; i < POINTS; i++) {
      const age = ago(i)
      const pose = i === 0 ? current : when(time - age)
      if (!pose) break
      const stern = point(pose, waterline.stern, lateral)
      const x = stern.x - now.x
      const z = stern.z - now.z
      const before = swept[swept.length - 1]
      if (before) run += Math.hypot(x - before[0], z - before[1])
      swept.push([x, z, run, age])
    }
    const kept = needed(swept)
    const count = kept.length
    kept.forEach((p, i) => points.set(p, i * 4))
    points.fill(0, count * 4)
    // The trail, back from her stern now through every sample of her history.
    const way = [{ run: 0, age: 0, speed: Math.max(speed, 0) }]
    let last = stern
    for (let i = this.times.length - 1; i >= 0; i--) {
      const age = time - this.times[i]
      if (age <= 0) continue
      const at = point(this.poses[i], waterline.stern, lateral)
      const run =
        way[way.length - 1].run + Math.hypot(at.x - last.x, at.z - last.z)
      last = at
      way.push({ run, age, speed: Math.max(this.poses[i].speed, 0) })
    }
    const step = Math.max(way[way.length - 1].run / (TRAIL - 1), 0.05)
    for (let j = 0, k = 0; j < TRAIL; j++) {
      const d = j * step
      while (k + 2 < way.length && way[k + 1].run < d) k++
      const a = way[k]
      const b = way[Math.min(k + 1, way.length - 1)]
      const f =
        b.run > a.run
          ? Math.min(Math.max((d - a.run) / (b.run - a.run), 0), 1)
          : 0
      trail[j * 2] = a.age + (b.age - a.age) * f
      trail[j * 2 + 1] = a.speed + (b.speed - a.speed) * f
    }
    const reach = REACH * length
    const kelvin = (along: number) => 0.3536 * Math.min(along + length, reach)
    const band = BAND * beam * (2.0 + 0.5 * Math.sqrt(AGE / 60)) * 1.05
    // The box lies along the line from her stern now to where the path ends, about the hull and the sea against it at least
    const end = kept[count - 1] ?? [0, 0]
    const begun = kept[0] ?? [0, 0]
    const gone = Math.hypot(end[0] - begun[0], end[1] - begun[1])
    const axis =
      gone > 1
        ? [(end[0] - begun[0]) / gone, (end[1] - begun[1]) / gone]
        : [Math.cos(now.heading), -Math.sin(now.heading)]
    const low = [-length - 60, -length - 60]
    const high = [length + 60, length + 60]
    const straight = count <= 2 // nothing is drawn past the ends of a straight path but about the hull
    for (let k = 0; k < GROUPS; k++) {
      const from = k * GROUP
      const to = Math.min(from + GROUP, count - 1)
      if (to <= from) {
        groups.set([0, 0, -1, 0], k * 4)
        continue
      }
      let gl = [Infinity, Infinity]
      let gh = [-Infinity, -Infinity]
      for (let i = from; i <= to; i++) {
        gl = [Math.min(gl[0], kept[i][0]), Math.min(gl[1], kept[i][1])]
        gh = [Math.max(gh[0], kept[i][0]), Math.max(gh[1], kept[i][1])]
      }
      const centre = [(gl[0] + gh[0]) / 2, (gl[1] + gh[1]) / 2]
      const radius = Math.hypot(gh[0] - gl[0], gh[1] - gl[1]) / 2
      const far = Math.max(kelvin(points[to * 4 + 2]), band)
      groups.set([centre[0], centre[1], radius, far], k * 4)
      for (let i = from; i <= to; i++) {
        const [x, z] = kept[i]
        const along = x * axis[0] + z * axis[1]
        const across = z * axis[0] - x * axis[1]
        const past = straight ? 0 : far
        low[0] = Math.min(low[0], along - past)
        high[0] = Math.max(high[0], along + past)
        low[1] = Math.min(low[1], across - far)
        high[1] = Math.max(high[1], across + far)
      }
    }
    return {
      count,
      axis,
      middle: [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2],
      half: [(high[0] - low[0]) / 2, (high[1] - low[1]) / 2],
      reach,
      speed,
      travelled: this.travelled,
      step,
    }
  }
}

// The ships' wakes reach the shader as two pictures with a row for each ship:
// her numbers (ROW of four a row: the path's points, their groups, her
// waterline's stations and what row lays after them) and her trail. A uniform
// array for each ship would pass what a graphics card must take (224) at two.
export const SHIPS = 10
export const ROW = POINTS + GROUPS + HULL + 7
const STATIONS = POINTS + GROUPS
export const NUMBERS = STATIONS + HULL

// Drawn is what the shader draws one ship's wake from beside the path and the
// trail: what path returned, where her reference point lies in the engine's
// frame and how far its axes turn from the chart's there (radians), and her
// heading.
export interface Drawn extends ReturnType<Wake['path']> {
  origin: [number, number]
  turn: number
  heading: number
}

// row lays a ship's numbers in her row, after the path's points and groups,
// which path writes in place at its start.
export function row(out: Float32Array, shape: ReturnType<typeof hull>, drawn: Drawn) {
  const boxed = drawn.turn - Math.atan2(drawn.axis[1], drawn.axis[0]) // from the engine's axes to the box's
  out.set(shape.stations, STATIONS * 4)
  out.set(
    [
      ...[drawn.origin[0], drawn.origin[1], drawn.middle[0], drawn.middle[1]],
      ...[Math.cos(boxed), Math.sin(boxed), drawn.half[0], drawn.half[1]],
      ...[Math.cos(drawn.turn), Math.sin(drawn.turn), drawn.heading, drawn.speed],
      ...shape.span,
      ...shape.screws,
      ...[shape.beam, shape.screw, drawn.travelled, drawn.step],
      ...[drawn.count, shape.bow[0], shape.bow[1], drawn.reach],
    ],
    NUMBERS * 4
  )
}

// WAKE_SHAPE is what both of the sea's shaders read of the ships: their numbers, the way
// each went, and the waves she raises.
export const WAKE_SHAPE = `uniform highp sampler2D u_wakes,u_trail; uniform int u_wake_ships;
	int wake_row=0; vec2 wake_origin; vec4 wake_ship,hull_span,wake_screws; float wake_step,wake_count,wake_travelled,hull_beam,wake_screw,wake_reach; vec2 wake_bow;   // the ship being drawn
	vec4 wake_number(int i){ return texelFetch(u_wakes,ivec2(i,wake_row),0); }
	vec2 trail_at(float along){   // how long ago her stern passed a place along metres astern on its way, and how fast she went
		float k=clamp(along/max(wake_step,1.0e-4),0.0,${TRAIL - 1}.0), i=min(floor(k),${TRAIL - 2}.0);
		return mix(texelFetch(u_trail,ivec2(int(i),wake_row),0).rg,texelFetch(u_trail,ivec2(int(i)+1,wake_row),0).rg,k-i); }
	vec2 hull_station(int j){ vec4 h=wake_number(${STATIONS}+j/2); return j-(j/2)*2==0?h.xy:h.zw; }
	bool wake_of(int k, vec2 at, out vec2 p){   // takes a ship's numbers up for a point, which it carries into the axes her track is laid in, about her reference point; false where nothing of hers reaches
		wake_row=k; vec4 place=wake_number(${NUMBERS}), box=wake_number(${NUMBERS + 1}); p=at-place.xy;
		vec2 within=abs(vec2(box.x*p.x-box.y*p.y,box.y*p.x+box.x*p.y)-place.zw); if(within.x>box.z||within.y>box.w) return false;
		vec4 numbers=wake_number(${NUMBERS + 5}), last=wake_number(${NUMBERS + 6}); wake_origin=place.xy; wake_ship=wake_number(${NUMBERS + 2}); p=vec2(wake_ship.x*p.x-wake_ship.y*p.y,wake_ship.y*p.x+wake_ship.x*p.y); hull_span=wake_number(${NUMBERS + 3}); wake_screws=wake_number(${NUMBERS + 4});
		hull_beam=numbers.x; wake_screw=numbers.y; wake_travelled=numbers.z; wake_step=numbers.w; wake_count=last.x; wake_bow=last.yz; wake_reach=last.w;
		return wake_count>=1.0; }
	// The stretch of the path the stern swept nearest a point, skipping each group of stretches whose reach the point lies
	// past, and those that begin further back than most. Ahead of the stern the first stretch runs on unclamped, so the
	// hull's own length is measured along it. A point nearer a skipped group than to anything found lies past everything's reach.
	bool wake_way(vec2 p, float most, out float along, out float side, out vec2 dir){   // how far astern along the path, how far to one side, and the way astern there
		float best=1.0e20, skipped=1.0e20, f=0.0; int nearest=-1; along=side=0.0; dir=vec2(0.0); if(wake_count<2.0) return false;
		for(int k=0;k<${GROUPS};k++){
			vec4 group=wake_number(${POINTS}+k); if(group.z<0.0||wake_number(k*${GROUP}).z>most) break;
			float gap=length(p-group.xy)-group.z;
			if(gap>group.w){ skipped=min(skipped,gap); continue; }
			for(int j=0;j<${GROUP};j++){
				int i=k*${GROUP}+j; if(float(i)+1.0>=wake_count) break;
				vec2 a=wake_number(i).xy, e=wake_number(i+1).xy-a; float l2=dot(e,e); if(l2<1.0e-4) continue;   // a ship standing still sweeps no path
				float g=dot(p-a,e)/l2; g=i==0?min(g,1.0):clamp(g,0.0,1.0);
				vec2 d=p-a-e*g; float d2=dot(d,d);
				if(d2<best){ best=d2; nearest=i; f=g; } } }
		if(nearest<0||skipped*skipped<best) return false;
		vec4 a=wake_number(nearest), b=wake_number(nearest+1); vec2 e=b.xy-a.xy; float l=length(e); dir=e/l; vec2 d=p-a.xy-e*f;
		along=a.z+f*l; side=dir.x*d.y-dir.y*d.x; return true; }
	// The waves she raises, as high as they stand over the sea, metres. Each is left out as it grows too fine for what
	// reads it, fine metres apart: a pixel, or the sea's own mesh.
	float bow_height(float back, float lateral, float v, float fine){   // the bow wave's surface at a point of her frame (see wake_at)
		float aft=max(back,0.0), ahead=min(back,0.0), wide=1.0+0.15*aft, seen=sqrt(wide*wide+fine*fine), d=(lateral-0.3536*aft)/seen;
		float peak=wake_bow.x*v*v/(9.81*(1.0+v/wake_bow.y));   // 2.2 tan a / cos a for her entrance a, and F over her draught (bow())
		return peak*wide/seen*exp(-0.25*ahead*ahead-aft/(12.0+0.107*v*v)-d*d); }
	vec2 bow_lean(float back, float lateral, float v, float fine){   // and how steeply it rises there, per metre aft and out to her side, as a share of its height
		float aft=max(back,0.0), wide=1.0+0.15*aft, seen=sqrt(wide*wide+fine*fine), d=(lateral-0.3536*aft)/seen;
		return vec2(-0.5*min(back,0.0)+smoothstep(-0.5,0.5,back)*(0.15*fine*fine/(wide*seen*seen)-1.0/(12.0+0.107*v*v)+2.0*d*(0.3536+0.15*d*wide/seen)/seen),-2.0*d/seen); }
	float stern_height(float along, float y, float v){   // the water closes in behind her transom: a hollow, and a hump past it, which her transverse waves run on from
		float tall=0.05*v*v/9.81, s=along/max(0.9*v*v/9.81,1.0), broad=y/(0.45*hull_beam);
		return tall*(exp(-3.0*(s-1.0)*(s-1.0))-0.7*exp(-8.0*s*s))*exp(-broad*broad)*smoothstep(-2.0,0.0,along); }
	// The Kelvin waves, x astern of the stem and y off the track: two systems meet each point inside the 19.47 degree
	// wedge, the transverse and the divergent, each the wave whose phase is stationary there. A wave running at theta to
	// the track keeps pace with the ship at k = k0 / cos^2(theta); for a point off to one side the stationary one leans
	// the other way, tan(theta) = -t, so its phase is k0 (x - y t) q and it slopes along (1, -t) / q. The transverse ones
	// begin at the stem on a crest, and so dip along her side half a wavelength aft of it.
	float ship_waves(float x, float y, float speed, float fine, out vec2 slope, out vec2 crest){   // their height; their lean astern and away from the track; and the divergent ones' phase, as its cosine, and how much of them is seen
		float waterline=hull_span.y-hull_span.x, froude=speed/sqrt(9.81*waterline), steep=0.2*smoothstep(0.06,0.30,froude); slope=crest=vec2(0.0);
		if(steep<=0.0||x<=0.0||x>=wake_reach||y>=0.3536*x) return 0.0;
		float k0=9.81/max(speed*speed,0.25); if(k0*fine>=1.5) return 0.0;   // every one of them too fine
		float r=y/x, disc=sqrt(max(1.0-8.0*r*r,0.0));
		float decay=sqrt(waterline/max(x,0.5*waterline))*(1.0-smoothstep(0.6*wake_reach,wake_reach,x))*(1.0-smoothstep(0.3536*x-max(0.044*x,6.0),0.3536*x,y))*smoothstep(0.0,0.5*waterline,x);   // dying away into the wedge's edge rather than stopping at it, where the sea's shading and the crests' white ended on a straight line, and growing over her first half length, where the bow wave itself is the wave
		float t=2.0*r/(1.0+disc), q=sqrt(1.0+t*t), phase=k0*(x-y*t)*q, a=0.35*steep*decay*(1.0-smoothstep(0.5,1.5,k0*q*q*fine));
		slope+=a*sin(phase)*vec2(1.0,-t)/q; float height=a*cos(phase)/(k0*q*q);
		t=(1.0+disc)/(4.0*max(r,1.0e-4)); q=sqrt(1.0+t*t); phase=k0*(x-y*t)*q; float resolved=1.0-smoothstep(0.5,1.5,k0*q*q*fine); a=steep*decay*resolved;
		slope+=a*sin(phase)*vec2(1.0,-t)/q; crest=vec2(cos(phase),decay*resolved);
		return 0.45*(height+a*cos(phase)/(k0*q*q)); }   // their slopes are drawn steeper than they stand, as the sea's are from the air`

// WAKE_RISE is the sea's vertex shader's share: how high every ship's waves raise the sea at a point of the engine's
// frame, for a mesh whose points there stand gap metres apart
export const WAKE_RISE = `${WAKE_SHAPE}
	float wakes_rise(vec2 at, float gap){ float rise=0.0; if(gap>60.0) return 0.0;   // so far off that her longest waves are finer than the mesh
		for(int k=0;k<${SHIPS};k++){ if(k>=u_wake_ships) break; vec2 p; if(!wake_of(k,at,p)) continue;
			if(length(p)>wake_reach+hull_span.y) continue;
			float c=cos(wake_ship.z), s=sin(wake_ship.z), v=wake_ship.w, fore=p.x*c-p.y*s, across=p.x*s+p.y*c, along, side; vec2 dir, slope, crest;
			if(v>0.5&&fore<hull_span.y+50.0&&abs(across)<140.0){ vec2 stem=hull_station(int(hull_span.w)-1); rise+=bow_height(hull_span.y-fore,abs(across-0.5*(stem.x+stem.y)),v,gap); }
			if(wake_way(p,wake_reach,along,side,dir)){ float speed=trail_at(along).y; rise+=ship_waves(along+hull_span.y-hull_span.x,abs(side),speed,gap,slope,crest)+stern_height(along,abs(side),speed); } }
		return rise; }`

// WAKE is the sea's fragment shader's share: its uniforms, and wakes_at, which
// reads what the ships do to the sea at a point of the engine's frame for a
// pixel whose sides on the sea are dx and dy - the foam, the churned water's pale green, how far the
// ripples are smoothed (slick), and the slope of the waves she raises, as the sea's
// lean (the minus gradient of height): the most of any ship's, the slopes together.
// Only a ship whose wake's circle holds the point has her numbers read (wake_of),
// and wake_at draws hers, at a point relative to her reference point.
// It reads the sea's own clock, chart and wind (u_time, u_chart and SEA_CLOCK's
// u_downwind and sea_drift), so it follows SEA_CLOCK in the sea's shader.
export const WAKE = `${WAKE_SHAPE}
	uniform float u_wake_sea; vec2 wake_dx,wake_dy; float wake_px;   // the pixel's sides on the sea, and its greater one
	bool hull_at(float fore, out vec2 sides){   // the hull's port and starboard z at a fore-aft station, false off its ends
		float f=(fore-hull_span.x)/hull_span.z; if(f<0.0||f>hull_span.w-1.0) return false;
		float i=min(floor(f),hull_span.w-2.0); sides=mix(hull_station(int(i)),hull_station(int(i)+1),f-i); return true; }
	float hull_off(float fore, float across, float middle, out vec2 facing){   // how far a point of her frame lies off her waterline, and which way the hull faces there: ahead of the stem, from the stem, facing forward; astern of the transom, nowhere
		vec2 sides, aft; float back=hull_span.y-fore; facing=vec2(1.0,0.0);
		if(!hull_at(fore,sides)) return back>0.0?1.0e3:length(vec2(back,across-middle));
		float board=across>0.5*(sides.x+sides.y)?1.0:-1.0; facing=vec2(0.0,board);   // the side, by the transom
		if(hull_at(fore-4.0,aft)) facing=normalize(board>0.0?vec2(aft.y-sides.y,4.0):vec2(sides.x-aft.x,-4.0));   // the side's outward normal
		return board>0.0?across-sides.y:sides.x-across; }
	float eddy(vec2 at, float size){ return textureGrad(u_detail,at/size,wake_dx/size,wake_dy/size).b-0.5; }   // eddies a sixth to a twentieth of size across, about nothing
	// Foam on moving water is drawn out into threads along the edges of its eddies, and the water welling up inside them
	// is clear. froth is the cover the foam gives water so white, 1 a sheet of it, in eddies so many metres across laid
	// in the water, which turn where they lie while it is still stirred: it opens from the threads' gaps as it goes, and
	// its last threads fade rather than stand out. As the eddies grow too fine for the pixel it becomes the even cover
	// that whitens the sea as much.
	float froth(float white, vec2 at, float size, float stirred){
		if(white<=0.02) return 0.0; white=(0.15+0.85*white)*smoothstep(0.02,0.12,white); float fine=smoothstep(0.03,0.13,wake_px/size), even=clamp(1.25*(white-0.18),0.0,0.93); if(fine>=1.0) return even;
		vec2 bent=vec2(eddy(at,2.7*size),eddy(at.yx+71.0,2.3*size))*0.27*size; float turn=6.2831853*(fract(u_time/8.0)+4.0*eddy(at,1.9*size));
		at+=bent+stirred*0.014*size*vec2(cos(turn),sin(turn));
		float m=0.62*abs(eddy(at,size))+0.38*mix(abs(eddy(mat2(0.80,0.60,-0.60,0.80)*at+0.4*bent,0.37*size)),0.085,smoothstep(0.03,0.13,wake_px/(0.37*size)));
		float close=1.0-smoothstep(0.03,0.13,wake_px/(0.13*size)); if(close>0.0) m=mix(m,0.72*m+0.28*abs(eddy(mat2(0.45,-0.89,0.89,0.45)*at+17.0,0.13*size)),close);   // and finer threads yet, near the eye
		float bare=0.95-1.2*white; return mix(smoothstep(bare,bare+0.75,1.0-m/0.25)*smoothstep(0.02,0.45,white),even,fine); }
	void wake_at(vec2 p, float px, out float foam, out float air, out float slick, out vec2 lean){
		foam=0.0; air=0.0; slick=0.0; lean=vec2(0.0);
		float waterline=hull_span.y-hull_span.x, sea=u_wake_sea; vec2 world=p+wake_origin+u_chart;   // the foam's pattern is read where it lies on the sea's chart, which she moves through
		// The bow wave and the sea against her, in the ship's own frame.
		float c=cos(wake_ship.z), s=sin(wake_ship.z), v=wake_ship.w;
		float fore=p.x*c-p.y*s, across=p.x*s+p.y*c, breaking=smoothstep(5.0,15.0,sea);
		if((v>0.5||breaking>0.0)&&fore>hull_span.x-4.0&&fore<hull_span.y+50.0&&abs(across)<140.0){
			vec2 stem=hull_station(int(hull_span.w)-1); float middle=0.5*(stem.x+stem.y), back=hull_span.y-fore;
			vec2 facing; float outside=hull_off(fore,across,middle,facing);
			// The bow wave is a wave: a ridge of water her stem heaps up and sends off either side along the edge of the
			// Kelvin wedge, 19.47 degrees off her track (arcsin 1/3) whatever her speed, the edge every wave she makes lies
			// within. Its height is Noblesse et al.'s for a fine bow (J. Fluid Mech. 600, 2008): 2.2 tan a / ((1 + F) cos a)
			// of v^2/g, a her waterline's half entrance angle and F her speed's Froude number over her draft, so it grows
			// as v^2 at low speed and nearer v at high. It broadens as it runs aft and dies away over her bow's own 12 m
			// and a sixth of its wavelength, 2 pi v^2/g; ahead of the stem and at it, only a point. A bow as fine as hers
			// (an entrance under 25 degrees) makes a bow wave that overturns at any speed, so it breaks as soon as it
			// stands at all, its white growing with its height to all white at 1.3 m. It is one smooth surface, with no
			// parts and no cut: it raises the sea, its slope shades it, and wherever it ends it frays out into the sea.
			float lateral=abs(across-middle), height=bow_height(back,lateral,v,px);
			if(height>0.002){ vec2 rise=height*bow_lean(back,lateral,v,px), gradient=-rise.x*vec2(c,-s)+(across>middle?1.0:-1.0)*rise.y*vec2(s,c);   // aft is against her heading
				lean-=gradient*min(1.0,0.35/max(length(gradient),1.0e-4)); }
			// What broke stays in the water as she goes on: water inside the ridge met it where the ridge stands as far out,
			// and has the white it was given there, less what has gone since.
			float met=lateral/0.3536, broken=smoothstep(0.2,1.3,height);
			if(met<back) broken=max(broken,0.7*smoothstep(0.2,1.3,bow_height(met,lateral,v,0.0))*exp(-(back-met)/(3.0*max(v,0.5))));
			float thrown=0.0;
			if(breaking>0.0&&outside<45.0){   // what is thrown off her never reaches further
				// The sea's crests run downwind at about 0.8 of the wind's speed, a wavelength of 2 pi c^2 / g apart, their
				// lines wandering. Each breaks white against the hull as it meets her, more where the hull faces into it,
				// some crests and stretches of them harder than others, the white thrown out off her as it falls back and
				// gone before the next crest strikes. It is laid in the water where she was when the crest met it, and left
				// behind as she steams on.
				float pace=0.8*sea, wavelength=6.2831853*pace*pace/9.81, period=wavelength/pace;
				vec2 up=-vec2(u_downwind.x*c-u_downwind.y*s,u_downwind.x*s+u_downwind.y*c);   // whence the sea comes, in her frame
				float phase=-dot(world,u_downwind)/wavelength+u_time*sea_drift(vec2(pace/wavelength,0.0)).x+texture2D(u_detail,world/170.0).b-0.5;
				float since=fract(phase)*period;   // how long ago a crest passed this water
				float then=fore+v*since; vec2 faced; float off=hull_off(then,across,middle,faced);   // where it lay off her then
				float forward=exp(-max(hull_span.y-then,0.0)/(0.1*waterline));   // the bow, whose flare meets a sea from ahead however fine her waterline is there
				float exposed=max(sqrt(max(dot(faced,up),0.0)),forward*max(up.x,0.0)), spread=1.5+4.0*breaking*exposed*since;
				float hard=smoothstep(0.35,0.65,texture2D(u_detail,vec2(floor(phase)*0.137,dot(world,vec2(-u_downwind.y,u_downwind.x))/120.0)).b);
				float burst=min(2.0*breaking*(0.3+0.7*exposed)*(0.6+0.4*hard)*exp(-since/(1.0+exposed))*smoothstep(0.0,1.5,since),1.0);
				// Its white is the water the crest broke, thinning out at a ragged edge as it falls back and spreads, never a sheet.
				thrown=burst*(1.0-smoothstep(0.5*spread,spread,off+0.8*spread*eddy(world,29.0)))*step(-0.5,off); }
			float white=max(broken,min(1.25*thrown,0.85)); if(white>0.0) foam=froth(white*(0.9+0.5*eddy(world,71.0)),world,34.0,1.0); }
		float along, side; vec2 dir; if(!wake_way(p,1.0e9,along,side,dir)) return;
		// How old the water there is and how fast the ship was going when she churned it.
		float y=abs(side); vec2 trail=trail_at(along); float age=trail.x, speed=trail.y;
		float oldest=wake_number(int(wake_count)-1).w, fade=1.0-smoothstep(0.7*oldest,oldest,age);
		// The screws' wash: at full power twice her breadth, as broad as the flight deck above it, within her own
		// breadth astern of the transom it leaves at half that, and spreading slowly on, about two and a half times
		// her breadth a kilometre astern; at steerage way it is less than half as broad. Its foam
		// and its pale green going with the power the screws turn and lasting the longer the harder they churn it. The
		// sea undoes it: its white goes over minutes, its middle first, and its smooth band over many in a calm, far
		// sooner in a working sea. The screws go on churning the water for some way astern, so at steerage way,
		// where that takes minutes, the wash lasts as far as that and no further. It lies in streaks along the track
		// with edges that wander along it, so it is read in the path's own frame, at the place in the water the run
		// back from the stern reaches: the pattern stays where it was laid. Its greatest half-width is ${BAND}
		// times its breadth; past that nothing is read.
		float power=smoothstep(3.0,14.0,speed), spread=hull_beam*(2.0+0.5*sqrt(age/60.0))*(0.6+0.4*power)*(0.55+0.45*smoothstep(0.0,80.0,along)), behind=smoothstep(-6.0,6.0,along), core=0.0;
		if(y<${BAND}*spread&&behind>0.0){
			float water=wake_travelled-along, churn=clamp(0.35*smoothstep(0.3,2.5,speed)+speed*speed/150.0,0.0,1.0), slow=max(speed,0.3);
			float white=max((35.0+3.5*speed)/(1.0+sea/20.0),100.0/slow), green=max((70.0+5.0*speed)/(1.0+sea/20.0),300.0/slow), calm=max(1200.0*(1.0+0.07*speed)/(1.0+sea*sea/25.0),600.0/slow);
			// Lanes along the track, two sets of them laid over each other so that neither is seen to come round again
			float lanes=0.5*(textureGrad(u_detail,vec2(water/${LANE}.0,side/90.0),vec2(px/${LANE}.0,0.0),vec2(0.0,px/90.0)).b+textureGrad(u_detail,vec2(water/${LANE_OVER}.0+0.37,side/140.0+0.21),vec2(px/${LANE_OVER}.0,0.0),vec2(0.0,px/140.0)).b);
			float wander=textureGrad(u_detail,vec2(water/${WANDER}.0,0.31),vec2(px/${WANDER}.0,0.0),vec2(0.0,px/${WANDER}.0)).b;   // the texture's ripples run 6-24 to its tile: a 3 km tile wanders the edges every few hundred metres
			float uneven=eddy(world,1300.0), width=spread*(0.7+0.6*wander)*(1.0+0.12*eddy(world,170.0)+0.45*eddy(world,310.0));   // its edges lumpy with eddies up to a breadth across
			core=(1.0-smoothstep(0.25*width,0.55*width,y))*behind; float wide=(1.0-smoothstep(0.40*width,0.75*width,y))*behind;
			// The white is the screws' and the hull's work, and it does not go all at once. Behind her stern the wash is
			// white across its breadth, thinning to boils at steerage way. At speed its middle clears first. The races, the
			// stream behind each screw, about its breadth at first and spreading as it ages into its neighbours, stay
			// white longer, lines along it; and longest of all the white lies in a band along each of its edges, where
			// the water churned against her sides meets the sea, which at speed runs on for kilometres. How long it
			// lasts differs from stretch to stretch of the water, so wherever it ends it frays out raggedly.
			// The foam lies on the water in threads (froth), which its eddies turn while it is still stirred and which part
			// as it goes; too far off to be told apart, it is the share of the water they would cover.
			// Its pale green wells up in boils.
			float races=0.0;
			if(wake_screw>0.0){
				float r=0.35*wake_screw+0.6*sqrt(age), seen=sqrt(r*r+0.25*px*px);   // a race's half-breadth, and as the pixel sees it
				for(int i=0;i<4;i++){ float o=wake_screws[i]; if(o<0.0) continue; o*=mix(1.0,0.5+wander,min(age/50.0,1.0));   // the old ones wander as the edges do
					float d=(y-o)/seen; races=1.0-(1.0-races)*(1.0-r/seen*exp(-d*d)); } }
			float last=white*(0.8+0.4*smoothstep(0.3,0.7,lanes))*(1.0+1.2*uneven), edge=y*(0.9+0.2*lanes)/max((0.45+0.15*power)*width,1.0);   // how long its white lasts here; 0 on her track, 1 at the white's edge
			float worn=age/(3.3*last), spent=age/(2.5*last);   // the edges' white and the races' hold for a while, then go
			float rim=(edge-0.64)/0.2, within=(1.0-smoothstep(0.45,1.15,edge))*behind;   // thinning out through its threads to nothing, with no edge of its own
			float fresh=min(1.6*sqrt(churn),1.0)*within*max(max(0.95*exp(-age/((1.0-0.4*power)*last)),(0.28+0.6*power)*exp(-rim*rim-worn*sqrt(worn))),0.85*power*races*exp(-spent*sqrt(spent)))*(0.88+0.75*eddy(vec2(water/1.6,side),97.0));   // and mottled as its boils well up
			float stirred=exp(-age/20.0);
			// The eddies of old water are drawn out along the track: a second pattern takes over from the first as it ages, each
			// laid where it is in the water, since one stretched as it aged would stream through the water instead.
			float drawn=smoothstep(8.0,45.0,age), lace=0.0; fresh*=0.9+0.6*(lanes-0.5);
			if(drawn<1.0) lace=froth(fresh,vec2(water,side),46.0,stirred);
			if(drawn>0.0) lace=mix(lace,froth(fresh,vec2(0.4*water+23.0,side),46.0,stirred),drawn);
			foam=max(foam,lace*min(1.0,2.0*churn)*fade);
			float boils=clamp(0.5+2.2*eddy(world,150.0),0.0,1.0);
			air=sqrt(churn)*max(exp(-age/green)*core*(0.45+0.8*boils),power*races*behind*exp(-age/(1.5*green)))*(1.0+1.6*uneven)*fade;
			slick=clamp(0.35*smoothstep(0.3,2.5,speed)+speed/12.0,0.0,1.0)*exp(-age/calm)*wide*(0.85+0.9*uneven)*fade;
			lean+=0.5*churn*stirred*core*(textureGrad(u_detail,world/37.0+0.02*vec2(cos(6.2831853*fract(u_time/4.0)),sin(6.2831853*fract(u_time/4.0))),wake_dx/37.0,wake_dy/37.0).rg-0.5); }   // the water boiling up behind her
		vec2 slope, crest; ship_waves(along+waterline,y,speed,px,slope,crest); float kept=(1.0-0.85*core)*fade;
		lean+=kept*(slope.x*dir+slope.y*vec2(-dir.y,dir.x)*(side<0.0?-1.0:1.0));
		if(along>-3.0&&along<max(2.5*speed*speed/9.81,2.8)&&y<1.2*hull_beam){   // past these the hollow and the hump are gone (stern_height)
			float hump=stern_height(along+0.5,y,speed)-stern_height(along-0.5,y,speed), hump_across=stern_height(along,y+0.5,speed)-stern_height(along,abs(y-0.5),speed);
			lean-=hump*dir+hump_across*vec2(-dir.y,dir.x)*(side<0.0?-1.0:1.0); }
		// At speed the divergent waves stand up steepest out toward the wedge's edges, where they meet the transverse ones,
		// and along the tops of the highest a thin white line comes and goes: long, faint and broken.
		float x=along+waterline, cusp=smoothstep(0.15,0.30,speed/sqrt(9.81*waterline))*smoothstep(0.10,0.30,y/max(x,1.0))*(1.0-smoothstep(1.5*waterline,5.0*waterline,x));
		if(cusp*crest.y>0.0) foam=max(foam,0.4*cusp*min(crest.y,1.0)*kept*smoothstep(0.78,1.0,crest.x+0.3*eddy(world,83.0))*smoothstep(-0.05,0.35,eddy(world,2300.0)+0.35*eddy(world,610.0))); }
	void wakes_at(vec2 at, vec2 dx, vec2 dy, out float foam, out float air, out float slick, out vec2 lean){
		foam=0.0; air=0.0; slick=0.0; lean=vec2(0.0); wake_dx=dx; wake_dy=dy; wake_px=max(length(dx),length(dy));
		for(int k=0;k<${SHIPS};k++){ if(k>=u_wake_ships) break; vec2 p; if(!wake_of(k,at,p)) continue;
			float own_foam,own_air,own_slick; vec2 own_lean; wake_at(p,wake_px,own_foam,own_air,own_slick,own_lean);
			foam=max(foam,own_foam); air=max(air,own_air); slick=max(slick,own_slick); lean+=own_lean; } }`
