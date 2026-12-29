// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { credit, opponent, recent, report, told } from './fate'
import { FRAME } from './radar'

// A single-player joust the pilot has lost is decided only once nothing he
// left flying can still down the bandit, as the server's reckon decides a
// match: his missiles and gun rounds in the air, a fire burning in it. Until
// then the bandit stays his target, the fight's clock runs on without him,
// and the menu waits. engine.ts cannot be imported (WebGL at module scope), so
// the functions are lifted from its source and run against stand-ins.
const source = readFileSync(
  fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

interface World {
  has_enemy: boolean
  own_aloft: number
  own_kills: number
  crash_t: number
  mission_done: boolean
  bandit: {
    group: { visible: boolean }
    harm: { burning: boolean; fire: number[] }
    struck?: number
  }
  missiles: { active: boolean; enemy: boolean; life?: number }[]
  stores: string[]
  over: unknown[]
  after: number
  destroyed: string[]
  flown?: object
  progress?: number[]
  credit?: typeof credit
  recent?: typeof recent
  strike?: boolean
  harmed?: object | null
}

// world runs body against a fresh stand-in world with the named functions
// lifted into it, and hands back the world as the body left it.
function world(
  names: string[],
  body: string,
  set: Partial<World> = {},
  extra = ''
): World {
  const w: World = {
    has_enemy: true,
    own_aloft: 0,
    own_kills: 0,
    crash_t: 3,
    mission_done: false,
    bandit: {
      group: { visible: true },
      harm: { burning: false, fire: [0, 0] },
    },
    missiles: [],
    stores: [],
    over: [],
    after: 0,
    destroyed: [],
    ...set,
  }
  return new Function(
    'w',
    `let { has_enemy, own_aloft, own_kills, crash_t, mission_done } = w;
     const { bandit, missiles, over } = w;
     const burning_stores = () => w.stores;
     const presenting = true, beat = 0.5, sim_time = 20, mission_zero = 5, STRIKE = !!w.strike;
     const ownship = { fate: 'missile', struck: 2, throttle: 0.4 };
     const on_over = (r) => over.push(r);
     const audio_remote_drop = () => {};
     ${extra}
     ${lift('lost')}
     ${lift('lethal')}
     ${names.map(lift).join('\n')}
     ${body}
     return { ...w, has_enemy, own_aloft, own_kills, crash_t, mission_done };`
  )(w) as World
}

describe('a joust the pilot has lost', () => {
  const pending = (set: Partial<World>) =>
    world(['joust_pending'], 'w.pending = joust_pending();', set) as World & {
      pending: boolean
    }

  it('waits on each thing he left that can still down the bandit', () => {
    expect(pending({}).pending).toBe(false)
    expect(
      pending({ missiles: [{ active: true, enemy: false }] }).pending,
      'his missile in the air'
    ).toBe(true)
    expect(pending({ own_aloft: 3 }).pending, 'his gun rounds in the air').toBe(
      true
    )
    expect(
      pending({
        bandit: {
          group: { visible: true },
          harm: { burning: true, fire: [0, 0] },
        },
      }).pending,
      'a fuel fire in the bandit'
    ).toBe(true)
    expect(
      pending({
        bandit: {
          group: { visible: true },
          harm: { burning: false, fire: [0, 0.2] },
        },
      }).pending,
      'an engine fire in the bandit'
    ).toBe(true)
    expect(
      pending({ stores: ['9m'] }).pending,
      'a round cooking on its rail'
    ).toBe(true)
  })

  // A round whose time has run out coasts on with its fuse safe (#302): the
  // verdict waits on none, a 9M's life or an AIM-120's battery read back from
  // its core alike.
  it('waits on no round that is spent', () => {
    for (const life of [0, -2]) {
      expect(
        pending({ missiles: [{ active: true, enemy: false, life }] }).pending,
        `life ${life}`
      ).toBe(false)
    }
    expect(
      pending({ missiles: [{ active: true, enemy: false, life: 0.1 }] }).pending,
      'one with time left'
    ).toBe(true)
  })

  it('waits on nothing that cannot', () => {
    expect(
      pending({ missiles: [{ active: true, enemy: true }] }).pending,
      "the bandit's own round"
    ).toBe(false)
    expect(
      pending({ missiles: [{ active: false, enemy: false }] }).pending,
      'a round already spent'
    ).toBe(false)
    expect(
      pending({ own_aloft: 3, has_enemy: false }).pending,
      'the bandit already down'
    ).toBe(false)
  })

  const fireball = (set: Partial<World>, steps: number, between = '') =>
    world(
      ['joust_pending', 'stand_down', 'FIREBALL', 'fireball'],
      `for (let n = 0; n < ${steps}; n++) { if (!mission_done) fireball(1 / 60); ${between} }`, // as fly_player calls it
      set,
      'const battle_after = () => { w.after++; };'
    )

  it('holds the menu, and the bandit as his target, while his round is in the air', () => {
    const w = fireball({ missiles: [{ active: true, enemy: false }] }, 20) // ten seconds of wall time at half a second a step
    expect(w.mission_done).toBe(false)
    expect(w.crash_t).toBeGreaterThan(0)
    expect(w.has_enemy && w.bandit.group.visible).toBe(true)
    expect(w.after, 'the fight goes on without him').toBe(20)
    expect(w.over).toEqual([])
  })

  it('stands the bandit down and ends the mission once nothing he left can reach it', () => {
    const w = fireball(
      { missiles: [{ active: true, enemy: false }] },
      20,
      'if (n === 9) missiles[0].active = false;'
    )
    expect(w.mission_done).toBe(true)
    expect(w.has_enemy || w.bandit.group.visible).toBe(false)
    expect(w.over).toEqual([{ fate: 'missile', struck: 2, seconds: 15 }])
    expect(w.after).toBe(10)
  })

  // Decided at last, the joust plays a fireball's length more before the menu
  // (#310): the round he left is seen to go harmless, or to down the bandit,
  // rather than the menu coming the frame it does.
  it('holds the menu three seconds past the decision, whatever decides it', () => {
    const run = (between: string) => {
      const w = world(
        ['joust_pending', 'stand_down', 'FIREBALL', 'fireball'],
        `w.done = -1; for (let n = 0; n < 30; n++) { ${between} if (!mission_done) { fireball(1 / 60); if (mission_done) w.done = n; } }`,
        { missiles: [{ active: true, enemy: false, life: 5 }] },
        'const battle_after = () => { w.after++; };'
      ) as World & { done: number }
      return w
    }
    const spent = run('if (n === 12) missiles[0].life = 0;') // its battery runs out on the thirteenth step
    expect(spent.done, 'six half-second steps past the decision').toBe(17)
    expect(spent.after, 'the fight went on only while it was undecided').toBe(12)
    expect(spent.over).toHaveLength(1)
    const downed = run('if (n === 12) { has_enemy = false; bandit.group.visible = false; }') // his round downs the bandit between two steps (bandit_destroy)
    expect(downed.done).toBe(17)
  })

  it('ends as it always did when he left nothing flying', () => {
    const one = fireball({}, 1)
    expect(
      one.has_enemy || one.bandit.group.visible,
      'stood down at once'
    ).toBe(false)
    expect(one.mission_done, 'the fireball still plays').toBe(false)
    const w = fireball({}, 6)
    expect(w.mission_done).toBe(true)
    expect(w.over).toHaveLength(1)
    expect(w.after).toBe(0)
  })

  it('stands the bandit down at the crash itself only when nothing he left is flying', () => {
    expect(lift('crash_ownship')).toContain('stand_down();')
    expect(lift('crash_ownship')).not.toMatch(/has_enemy=false/)
  })
})

describe('the fight without him', () => {
  // after steps battle_after once, the core answering with what the test sets.
  const after = (flown: object, progress: number[], set: Partial<World> = {}) =>
    world(
      ['bandit_struck', 'bandit_decide', 'bandit_harm', 'bombs_harm', 'battle_after'],
      'battle_after(1 / 60); w.calls = calls;',
      { own_aloft: 9, flown, progress, credit, recent, ...set },
      `const calls = [], flown = w.flown, progress = w.progress, credit = w.credit, recent = w.recent;
       let hit_flash = 0;
       const flight_bomb_harm = (dt, invulnerable, aim) => { calls.push(['bombs', invulnerable, aim === bandit]); return w.harmed ?? null; };
       const audio_hit = () => {}, crash_ownship = (why) => calls.push(['crash', why]);
       let battle_acc = 0, battle_tick = 0, burst_tick = 4, traded = false;
       const BATTLE = { explode: 4 }, CREDIT = 60, cfg = { callsign: 'CHRIS' }, BANDIT = 'BANDIT', feed = () => {}, opponent = (f) => f, notice = () => {}, translate = (t) => t;
       const battle_fly = (dt, invulnerable, aim, since) => { calls.push(['fly', invulnerable, since]); return flown; };
       const battle_progress = (throttle, tick) => { calls.push(['progress', throttle, tick]); return progress; };
       const battle_aim = (st) => st, bandit_racks = () => calls.push(['racks']), cooked = () => {}, hit_sparks = () => {};
       const bandit_destroy = (why) => { w.destroyed.push(why); bandit_decide(why); has_enemy = false; };
       const ship_called = (number) => (number === 6 ? 'Zhuhai' : ''), ships_standing = (flying) => ({ flying });
       const _v = { set: () => _v, applyQuaternion: () => _v, add: () => _v };`
    ) as World & { calls: unknown[][] }

  it('flies his rounds on against the bandit, through a jet that is no longer there', () => {
    const w = after(
      { impacts: [], bandit: 2, own: 0, aloft: { own: 5, bandit: 0 } },
      new Array(64).fill(0)
    )
    expect(w.calls[0]).toEqual(['fly', true, 4])
    expect(w.own_aloft, 'his rounds still flying').toBe(5)
    expect(w.bandit.struck).toBe(2)
    expect(w.calls).toContainEqual(['progress', 0.4, 0])
    expect(w.destroyed).toEqual([])
  })

  it('lets the fire he lit finish the bandit, and scores it', () => {
    const progress = new Array(64).fill(0)
    progress[8] = 1
    progress[10] = 4
    const w = after(
      { impacts: [], bandit: 0, own: 0, aloft: { own: 0, bandit: 0 } },
      progress
    )
    expect(w.destroyed).toEqual(['fire'])
    expect(w.own_kills).toBe(1)
    expect(
      w.calls.some((c) => c[0] === 'racks'),
      'no rails to keep on a jet gone'
    ).toBe(false)
  })

  it('lets a bomb he let go strike the bandit, scored as his kill and a trade, and nothing land on his own jet', () => {
    const quiet = { impacts: [], bandit: 0, own: 0, aloft: { own: 0, bandit: 0 } }
    const harmed = {
      own: { kill: false, hits: 0, mask: 0, by: -1 },
      bandit: { kill: true, hits: 3, mask: 0, by: 0 },
      impacts: [{ x: 1, y: 2, z: 3 }],
      clouds: 1,
    }
    const bandit = () => ({ group: { visible: true }, harm: { burning: false, fire: [0, 0] }, velx: 0, vely: 0, velz: 0 })
    const w = after(quiet, new Array(66).fill(0), { strike: true, harmed, bandit: bandit() })
    expect(w.calls, 'judged with the jet he left out of it, the bandit present').toContainEqual(['bombs', true, true])
    expect(w.destroyed).toEqual(['verdict'])
    expect(w.own_kills).toBe(1)
    expect(w.calls.some((c) => c[0] === 'crash'), 'no second death').toBe(false)
    const shelled = { ...harmed, bandit: { ...harmed.bandit, ship: 6 } }
    const plain = after(quiet, new Array(66).fill(0), { harmed: shelled, bandit: bandit() })
    expect(plain.calls, "a ship's shells judged in a mission closed to air-to-ground too").toContainEqual(['bombs', true, true])
    expect(plain.destroyed, 'a bandit they down is not his kill').toEqual(['battle'])
    expect(plain.own_kills).toBe(0)
  })

  it('reads every step of the cascade into the bandit while he still flies', () => {
    const block = /\n\t\tbattle_acc\+=dt;[\s\S]*?if\(battle\[3\]>0\) downed=true; \}/.exec(source)?.[0] ?? ''
    expect(block).not.toBe('')
    const read = new Function(
      `let battle_acc = 0, battle_tick = 0, battle_reset = false, extinguish_flag = false, own_burning = false, own_leak = 0;
       const secured = [false, false], ownship = { throttle: 1 }, own_burn = [0, 0], bandit = {}, rows = [];
       const row = new Array(64).fill(0); row[12] = 0.86;
       const battle_progress = () => row, cooked = () => {}, seized = () => {}, has_enemy = true, BATTLE = { explode: 1 };
       const bandit_harm = (battle) => rows.push(battle[12]);
       const dt = 1 / 30; ${block}
       return rows;`
    )() as number[]
    expect(read, 'two steps of the cascade, each read into the bandit').toEqual([0.86, 0.86])
  })

  it('is read by the one function of its name: engine.ts declares each function once', () => {
    // engine.ts runs in one function scope, where a second declaration of a
    // name replaces the first for every call, while a test that lifts the
    // first by name still passes.
    const names = [...source.matchAll(/^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(/gm)].map((m) => m[1])
    expect(names.length).toBeGreaterThan(500)
    expect(names.filter((name, i) => names.indexOf(name) !== i)).toEqual([])
  })
})

describe('his AMRAAM after he is shot down', () => {
  // supported runs step_guided for one of the pilot's rounds with his radar
  // holding its track, and says whether the round was given support.
  const supported = (crash_t: number) => {
    const given: unknown[] = []
    new Function(
      'given',
      'RADAR_FRAME',
      `let crash_t = ${crash_t};
       const bandit = { group: { visible: true }, pos: { x: 0, y: 0, z: 0 }, fwd: { x: 1, y: 0, z: 0 }, speed: 200 };
       const m = { record: { radar: {}, warhead: 1.4 }, target: bandit, track: 7, slot: 0, mesh: { visible: true } };
       const RADAR = { silent: () => false, stt: 7, time: 5, tracks: [{ id: 7, x: 0, y: 0, z: 0, vx: 200, vy: 0, vz: 0, at: 5 }] };
       const MULTIPLAYER = false, has_enemy = true, remotes = new Map(), radar_stamp = 0, ownship = {}, bandit_acc = 0, flight_debt = () => 0;
       const stood = () => ({ x: 0, y: 0, z: 0 }), round_distract = () => false, round_drop = () => {}, post_round = () => {}, stores_laden = () => 0;
       const sim_time = 0, jammer_loud = () => false;
       const round_step = (slot, dt, support) => { given.push(support); return null; };
       const burner = () => 0;
       ${lift('ahead')}
       ${lift('filed')}
       ${lift('radar_target')}
       ${lift('step_guided')}
       step_guided(m, 1 / 60);`
    )(given, FRAME)
    return given[0] !== null
  }

  it('flies on its own seeker: a pilot shot down supports nothing, as the server has it', () => {
    expect(supported(0), 'alive, the datalink holds').toBe(true)
    expect(supported(3)).toBe(false)
  })
})

// An AMRAAM records why the core turned it loose (#345), as a heater records
// why its lock broke, and a pool slot a heater flew before carries none of its
// reason or rate into the AMRAAM launched in it.
describe("an AMRAAM's loose reason", () => {
  const stepped = (reason: string) => {
    const m: Record<string, unknown> = { record: { radar: {}, warhead: 1.4 }, target: null, track: null, slot: 0, mesh: { visible: true, position: { set: () => {} } }, why: 'flare', rate: 0.4, smoke_acc: 0 }
    new Function(
      'm',
      'reason',
      `const crash_t = 0, MULTIPLAYER = false, has_enemy = false, bandit = null, ownship = {}, sim_time = 0;
       const RADAR = { silent: () => true };
       const stood = () => ({ x: 0, y: 0, z: 0 }), round_distract = () => false, round_drop = () => {}, post_round = () => {}, stores_laden = () => 0;
       const round_steer = () => {}, flight_wind = () => ({ x: 0, y: 0, z: 0 }), sunk = () => false, round_smoke=()=>{}, jammer_loud = () => false;
       const round_step = () => ({ alive: true, phase: 3, x: 0, y: 3000, z: 0, vx: 300, vy: 0, vz: 0, range: 0, stale: 0, time: 30, life: 70, fused: false, mach: 1, least: 0, struck: { x: 0, y: 0, z: 0 }, burning: false, searching: false, reason });
       ${lift('ahead')}
       ${lift('filed')}
       ${lift('radar_target')}
       ${lift('step_guided')}
       step_guided(m, 1 / 60);`
    )(m, reason)
    return m.why
  }

  it('takes the reason the core gives, and none while it guides', () => {
    expect(['chaff', 'stale', 'lost', 'gimbal', 'battery', ''].map(stepped)).toEqual(['chaff', 'stale', 'lost', 'gimbal', 'battery', ''])
  })

  it('starts each AMRAAM with no reason or rate, ours and the bandit\'s', () => {
    for (const name of ['launch_amraam', 'launch_bandit_round']) expect(lift(name), name).toContain('m.why=""; m.rate=undefined;')
  })
})

// A mutual kill: each jet downed, the second by what the first left flying. A
// match says so at its end, and a single-player flight's log row records it.
describe('a mutual kill', () => {
  // ended runs net_end on the results a match's end carries, and says what it
  // put on the glass.
  const ended = (results: object | null, reason = 'finished') => {
    const notices: string[] = []
    new Function(
      'notices',
      'results',
      `let session_over = false, running = false;
       const net_finish = () => {}, notice = (m) => notices.push(m), translate = (m) => m, onExit = null;
       ${lift('net_end')}
       net_end('${reason}', results);`
    )(notices, results)
    return notices
  }

  it('is what a match says when both jets went down, and only then', () => {
    expect(ended({ winner: -1, loser: -1, name: '' })).toEqual(['MUTUAL KILL'])
    expect(ended({ winner: 1, loser: 0, name: 'Viper' })).toEqual([
      'Viper WINS',
    ])
    expect(
      ended({ winner: -1, loser: 1, name: '' }),
      'the winner walked out, and the fallen jet still lost'
    ).toEqual(['SESSION ENDED'])
    expect(ended(null)).toEqual(['SESSION ENDED'])
  })

  // shown runs net_end and gives how long its banner is up for and how long it
  // holds the match before it leaves, both in seconds.
  const shown = (reason: string) =>
    new Function(
      `let session_over = false, running = true, banner = 0, held = 0;
       const net_finish = () => {}, notice = (m, seconds) => { banner = seconds || 3; }, translate = (m) => m, onExit = null, sortie_upload = () => {};
       const setTimeout = (f, milliseconds) => { held = milliseconds / 1000; };
       ${lift('net_end')}
       net_end('${reason}', null);
       return [banner, held];`
    )() as [number, number]

  // A computer slow to draw its first frame was dropped as it joined, and told
  // only that the session had ended.
  it('says when the server heard nothing from the game, and only then', () => {
    expect(ended(null, 'silent')).toEqual(['NO RESPONSE'])
    for (const reason of ['gone', 'idle', 'withdrawn', 'shutdown', 'fault'])
      expect(ended(null, reason), reason).toEqual(['SESSION ENDED'])
    expect(shown('silent'), 'a sentence, held long enough to read').toEqual([6, 6])
    expect(shown('gone')).toEqual([3, 1.8])
  })

  // reason is the single-player flight's log row reason for its outcome.
  const reason = (traded: boolean, kills: number, deaths: number) =>
    new Function(
      `const traded = ${traded}, own_kills = ${kills}, own_deaths = ${deaths}; ${lift('sortie_reason')} return sortie_reason();`
    )() as string

  it("is a single-player flight's result, over the kill and the death it scores", () => {
    expect(reason(true, 1, 1)).toBe('traded')
    expect(reason(true, 0, 1), 'a midair').toBe('traded')
    expect(
      reason(false, 1, 1),
      'the bandit down, and the pilot lost on his own later'
    ).toBe('victory')
    expect(reason(false, 1, 0)).toBe('victory')
    expect(reason(false, 0, 1)).toBe('killed')
    expect(reason(false, 0, 0)).toBe('flown')
  })

  // pending runs bandit_pending in a single-player joust whose bandit fell
  // ten seconds into it, at the time given.
  const pending = (set: string, time = 10) =>
    new Function(
      `let MULTIPLAYER = false, has_enemy = false, bandit_aloft = 0, own_burning = false, own_burn = [0, 0];
       const cfg = { task: 'joust' }, bandit = { fate: 'verdict', wrecked: 10 }, ownship = {}, missiles = [], WRECKAGE = 5, sim_time = ${time};
       let stores = [];
       const burning_stores = (st) => (st === ownship ? stores : []);
       ${set}
       ${lift('lethal')}
       ${lift('bandit_pending')}
       return bandit_pending();`
    )() as boolean

  it('is the pilot falling while what the bandit left can still reach him', () => {
    expect(pending('', 12), 'its wreckage still falling').toBe(true)
    expect(pending('', 16), 'the cloud spent').toBe(false)
    expect(
      pending('missiles.push({ active: true, enemy: true });', 40),
      'its round in the air'
    ).toBe(true)
    expect(pending('bandit_aloft = 3;', 40), 'its gun rounds in the air').toBe(
      true
    )
    expect(pending('own_burning = true;', 40), 'a fuel fire in his jet').toBe(
      true
    )
    expect(pending('own_burn[0] = 0.3;', 40), 'an engine fire').toBe(true)
    expect(pending("stores = ['9m'];", 40), 'a round cooking on his rail').toBe(
      true
    )
    expect(
      pending('missiles.push({ active: true, enemy: false });', 40),
      'his own round'
    ).toBe(false)
  })

  it('is not the pilot falling once what the bandit fired is spent', () => {
    expect(
      pending('missiles.push({ active: true, enemy: true, life: 0 });', 40),
      'its spent round'
    ).toBe(false)
    expect(
      pending('missiles.push({ active: true, enemy: true, life: 3 });', 40),
      'its round with time left'
    ).toBe(true)
  })

  it('is no such thing outside a single-player joust the bandit has lost', () => {
    expect(pending('has_enemy = true;', 12), 'the bandit still flying').toBe(
      false
    )
    expect(pending('bandit.fate = undefined;', 12)).toBe(false)
    expect(pending("cfg.task = 'free';", 12)).toBe(false)
    expect(pending('MULTIPLAYER = true;', 12)).toBe(false)
  })

  // crashed runs crash_ownship with the bandit fallen at `fated` as it fell,
  // and says whether the flight is a mutual kill.
  const crashed = (fate: string, wrecked: number | undefined) =>
    new Function(
      'told',
      'recent',
      `let crash_t = 0, own_written = true, compression = 1, own_killer = '', own_deaths = 0, look_home = false, has_enemy = false, traded = false, own_wreck = 0;
       const own_damaged = -1, BANDIT = 'Bandit';
       let bandit_aloft = 0, own_aloft = 0, own_burning = false, own_burn = [0, 0];
       const MULTIPLAYER = false, sim_time = 20, WRECKAGE = 5, cfg = { task: 'joust' }, missiles = [];
       const ownship = { pos: { x: 0, y: 0, z: 0 }, group: { visible: true }, speed: 200 };
       const bandit = { group: { visible: false }, fate: ${JSON.stringify(fate)}, wrecked: ${wrecked} };
       const latch = () => {}, feed = () => {}, explosion_at = () => {}, burning_stores = () => [], audio_remote_drop = () => {}, audio_wrecked = () => {}, DEV_MODE = false;
       let mission_done = false;
       ${lift('joust_pending')}
       ${lift('stand_down')}
       ${lift('bandit_pending')}
       ${lift('lost')}${lift('crash_ownship').replace(/ as any/g, '')}
       crash_ownship('missile', 'Bandit'); return traded;`
    )(told, recent) as boolean

  it("is the pilot downed in the bandit's window, a midair included", () => {
    expect(
      crashed('verdict', 18),
      'two seconds after it, its wreckage still falling'
    ).toBe(true)
    expect(crashed('midair', 20), 'the same instant').toBe(true)
    expect(
      crashed('sea', undefined),
      'it left no wreckage and nothing else'
    ).toBe(false)
  })

  // shot runs a joust in which the pilot's rounds kill the bandit's pilot, the
  // airframe coasting on, and then the pilot is downed with what the bandit
  // left set going: the joust was decided at its pilot's death, as the
  // server's judge decides it (#575).
  const shot = (left: string) =>
    new Function(
      'credit',
      'told',
      'recent',
      `let own_wreck = 0, own_damaged = -1, crash_t = 0, own_written = true, compression = 1, own_killer = '', own_deaths = 0, own_kills = 0, look_home = false, has_enemy = true, traded = false;
       let bandit_aloft = 0, own_aloft = 0, own_burning = false, own_burn = [0, 0], mission_done = false;
       const MULTIPLAYER = false, sim_time = 20, WRECKAGE = 5, CREDIT = 60, cfg = { task: 'joust', callsign: 'CHRIS' }, missiles = [], BATTLE = { explode: 1 }, BANDIT = 'BANDIT';
       const ownship = { pos: { x: 0, y: 0, z: 0 }, group: { visible: true }, speed: 200 };
       const bandit = { group: { visible: true }, harm: { fire: [0, 0] } };
       const ship_called = () => '', own_shot = -1, own_shooter = -1, latch = () => {}, feed = () => {}, opponent = (f) => f, notice = () => {}, translate = (t) => t, explosion_at = () => {}, burning_stores = () => [], audio_remote_drop = () => {}, audio_wrecked = () => {}, DEV_MODE = false;
       const bandit_destroy = () => { throw new Error('the airframe is not destroyed by its pilot dying'); };
       ${lift('lethal')}
       ${lift('bandit_decide')}
       ${lift('bandit_harm')}
       ${lift('joust_pending')}
       ${lift('stand_down')}
       ${lift('bandit_pending')}
       ${lift('sortie_reason')}
       ${lift('lost')}${lift('crash_ownship').replace(/ as any/g, '')}
       const row = new Array(65).fill(0); row[9] = 1; row[60] = 2; row[64] = -1;
       bandit_harm(row);
       const killed = own_kills;
       ${left}
       crash_ownship('pilot', 'BANDIT');
       return { killed, traded, own_kills, own_deaths, reason: sortie_reason(), coasting: has_enemy && bandit.group.visible, decided: bandit.decided };`
    )(credit, told, recent) as { killed: number; traded: boolean; own_kills: number; own_deaths: number; reason: string; coasting: boolean; decided?: number }

  it("decides the joust at the bandit's pilot's death: what it left downing the pilot after is a mutual kill", () => {
    expect(shot('bandit_aloft = 3;')).toEqual({ killed: 1, traded: true, own_kills: 1, own_deaths: 1, reason: 'traded', coasting: true, decided: 20 })
    expect(shot('own_burning = true;')).toMatchObject({ traded: true, reason: 'traded' })
    expect(shot(''), 'nothing it left can reach him: his own loss later').toMatchObject({ traded: false, own_kills: 1, own_deaths: 1, reason: 'victory', coasting: true })
  })

  // destroyed runs bandit_destroy with the pilot's crash still burning or
  // not, and says whether the flight is a mutual kill and when the bandit's
  // wreckage was laid in the air.
  const destroyed = (crash_t: number, why = 'verdict') =>
    new Function(
      'credit',
      'recent',
      `const ship_called = () => '';
       let crash_t = ${crash_t}, traded = false, has_enemy = true, own_kills = 0;
       const bandit = { pos: { x: 0, y: 0, z: 0 }, group: { visible: true } }, sim_time = 5, cfg = {}, BANDIT = 'Bandit', CREDIT = 60;
       const explosion_at = () => {}, flight_debris_lay = () => {}, feed = () => {}, opponent = () => '', notice = () => {}, translate = (t) => t, audio_remote_drop = () => {};
       ${lift('bandit_decide')}
       ${lift('bandit_destroy')}
       bandit_destroy(${JSON.stringify(why)}); return { traded, wrecked: bandit.wrecked };`
    )(credit, recent) as { traded: boolean; wrecked?: number }

  it('is the bandit downed after the pilot, by what he left flying', () => {
    expect(destroyed(3).traded).toBe(true)
    expect(
      destroyed(0).traded,
      'the bandit down first: the pilot flies on'
    ).toBe(false)
  })

  it("times the bandit's window from the wreckage it leaves in the air", () => {
    expect(destroyed(0).wrecked).toBe(5)
    expect(destroyed(0, 'sea').wrecked, 'none from the sea').toBeUndefined()
  })

  it("counts the bandit's gun rounds still in the air, as the pilot's", () => {
    const aloft = new Function(
      `let own_aloft = 0, bandit_aloft = 0;
       const bandit = { struck: 0 }, hit_sparks = () => {};
       ${lift('bandit_struck')}
       bandit_struck({ impacts: [], bandit: 0, aloft: { own: 2, bandit: 7 } });
       return [own_aloft, bandit_aloft];`
    )() as number[]
    expect(aloft).toEqual([2, 7])
  })
})

// sandbox runs code with every name it does not define standing in as an
// inert stand-in - a function that answers itself to any call or property -
// and the names given read and written through `vars`, so a function that
// reaches far into the engine can be run for the few things it is asked about.
function sandbox(code: string, vars: Record<string, unknown>): void {
  const real = new Set(['Math', 'JSON', 'Object', 'Array', 'Number', 'String', 'Boolean', 'Set', 'Map', 'Infinity', 'NaN', 'undefined', 'console', 'globalThis'])
  const inert: unknown = new Proxy(function () {}, { get: (_, k) => (k === Symbol.toPrimitive ? () => 0 : inert), apply: () => inert })
  const scope = new Proxy(vars, {
    has: (_, k) => typeof k === 'string' && !real.has(k),
    get: (t, k) => (k === Symbol.unscopables ? undefined : k in t ? t[k as string] : inert),
    set: (t, k, v) => ((t[k as string] = v), true),
  })
  new Function('scope', `with (scope) { ${code} }`)(scope)
}

describe('a life that is over', () => {
  const crash = lift('crash_ownship').replace(/ as any/g, '')
  const lost = lift('lost')
  it('dies once: the eject chord under the game-over menu is no second death', () => {
    const vars = { crash_t: 0, mission_done: false, own_deaths: 0, MULTIPLAYER: false, ownship: { pos: {}, group: {} } as Record<string, unknown> }
    sandbox(`${lost}${crash} crash_ownship("sea")`, vars)
    expect([vars.own_deaths, vars.crash_t]).toEqual([1, 3])
    vars.crash_t = 0 // the fireball burnt out, and the mission with it
    vars.mission_done = true
    sandbox(`${lost}${crash} crash_ownship("eject")`, vars)
    expect([vars.own_deaths, vars.crash_t]).toEqual([1, 0])
  })
  it('keeps the seat in the jet once the mission is over', () => {
    const eject = /\n\t\telse if\((ch===key_of\("eject"\) && [^\n]*?)\)\{\n/.exec(source)?.[1] ?? ''
    expect(eject).not.toBe('')
    const fired = (done: boolean) => {
      const vars = { crash_t: 0, mission_done: done, ejected: false, net_waiting: false, fired: false, ch: 'E', key_of: () => 'E' }
      sandbox(`${lost} fired = (${eject})`, vars)
      return vars.fired
    }
    expect([fired(false), fired(true)]).toEqual([true, false])
  })
})

// The log line for the bandit's end names the pilot when his damage brought it
// down, as a match's feed names whoever the server credits: the last to
// damage the jet within the minute, the sea included.
describe("the bandit's fall in the log", () => {
  // fall reads one step of the cascade, the damage age in word 60, into the
  // bandit, lets the surface take it, and says what the log wrote.
  const fall = (damaged: number, fate = 'ground') => {
    const lines: (string | undefined)[] = []
    new Function(
      'lines',
      'opponent',
      'report',
      'damaged',
      'fate',
      'credit',
      'recent',
      `const ship_called = () => '';
       let own_kills = 0, has_enemy = true, traded = false;
       const crash_t = 0, sim_time = 110, BATTLE = { explode: 1 }, BANDIT = 'BANDIT', cfg = { callsign: 'CHRIS' }, CREDIT = 60;
       const bandit = { harm: {}, pos: { x: 0, y: 0, z: 0 }, group: { visible: true } };
       const explosion_at = () => {}, flight_debris_lay = () => {}, audio_remote_drop = () => {}, notice = () => {}, translate = (m) => m;
       const feed = (f, killer, victim) => lines.push(report(f, killer, victim)?.text);
       ${lift('bandit_decide')}
       ${lift('bandit_harm')}
       ${lift('bandit_destroy')}
       const row = new Array(64).fill(0); row[60] = damaged;
       bandit_harm(row);
       bandit_destroy(fate);
       if (bandit.fate !== fate) throw new Error('the recorded fate is ' + bandit.fate);`
    )(lines, opponent, report, damaged, fate, credit, recent)
    return lines
  }

  it('is his kill when he damaged it inside the minute, and the fate stays the sea', () => {
    expect(fall(43.5)).toEqual(['{killer} destroyed {victim}'])
    expect(fall(0, 'sea')).toEqual(['{killer} destroyed {victim}'])
  })

  it('is a crash when he never damaged it, or not for a minute', () => {
    expect(fall(-1)).toEqual(['{victim} crashed'])
    expect(fall(60)).toEqual(['{victim} crashed'])
  })
})

// A pilot shot down with the trigger held kept firing from where he died:
// read_input stops at his death and was the only writer of input.guns, so the
// dead jet's gun ran on, held the joust open and could still score.
describe('his gun after he is shot down', () => {
  const pulled = (crash_t: number, mission_done = false) =>
    new Function(
      `let crash_t = ${crash_t}, mission_done = ${mission_done};
       const input = { guns: true }, weapons_hold = false, ownship = { launching: false, gear: 1, rounds: 100 };
       ${lift('lost')}
       ${lift('trigger_own')}
       return trigger_own();`
    )() as boolean

  it('fires nothing once the jet is lost', () => {
    expect(pulled(0), 'alive, the trigger fires').toBe(true)
    expect(pulled(3)).toBe(false)
    expect(pulled(0, true), 'the mission over').toBe(false)
  })

  // hands runs the frame's read of the pilot's hands, read_input standing in
  // as a counter, and hands back what it left latched.
  const hands = (multiplayer: boolean, crash_t: number, waiting = false) =>
    new Function(
      `let crash_t = ${crash_t}, mission_done = false, read = 0;
       const MULTIPLAYER = ${multiplayer}, net_waiting = ${waiting};
       const input = { guns: true }, hotas = { trigger: true };
       const read_input = () => { read++; };
       ${lift('lost')}
       ${lift('hands')}
       hands(1 / 60);
       return { read, guns: input.guns, trigger: hotas.trigger };`
    )() as { read: number; guns: boolean; trigger: boolean }

  it('lets go of the trigger at his death in single player', () => {
    expect(hands(false, 0), 'alive, his hands are read').toEqual({
      read: 1,
      guns: true,
      trigger: true,
    })
    expect(hands(false, 3), 'lost, nothing he held is left held').toEqual({
      read: 0,
      guns: false,
      trigger: false,
    })
  })

  it('leaves a match to read as it does', () => {
    expect(hands(true, 3), 'a match reads the hands always').toEqual({
      read: 1,
      guns: true,
      trigger: true,
    })
    expect(hands(true, 0, true), 'waiting on the server').toEqual({
      read: 0,
      guns: true,
      trigger: true,
    })
  })
})
