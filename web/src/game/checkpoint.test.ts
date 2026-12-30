// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'
import { tally } from './lso'

// The network half is stubbed: each record lands at once, each recording
// upload waits for the test to finish it, so the order saves reach the server
// can be read off.
const calls: string[] = []
const uploads: (() => void)[] = []
vi.mock('./net', () => ({
  record: vi.fn(async (row: { reason: string }) => {
    calls.push(`row ${row.reason}`)
  }),
  recording_store: vi.fn(
    (_session: string, _started: number, text: string) =>
      new Promise<boolean>((done) => {
        calls.push(`upload ${text}`)
        uploads.push(() => {
          calls.push(`stored ${text}`)
          done(true)
        })
      })
  ),
}))
const { due, save, FLYING, PERIOD, SORTIE } = await import('./checkpoint')

const settle = () => new Promise((done) => setTimeout(done, 0))

describe('when a flight saves', () => {
  it('first as it becomes a sortie, then every period', () => {
    expect(due(SORTIE - 0.1, SORTIE - 0.1, -Infinity)).toBe(false) // an aborted start leaves nothing
    expect(due(SORTIE, SORTIE, -Infinity)).toBe(true)
    expect(due(SORTIE + PERIOD - 0.1, SORTIE + PERIOD - 0.1, SORTIE)).toBe(false)
    expect(due(SORTIE + PERIOD, SORTIE + PERIOD, SORTIE)).toBe(true)
  })
  it('counts the period on the wall clock, whatever the time compression', () => {
    expect(due(64 * PERIOD, PERIOD - 0.1, 0)).toBe(false) // an hour flown at 64× in under a minute
    expect(due(PERIOD / 4, SORTIE + PERIOD, SORTIE)).toBe(true) // a minute at ¼× is 15 s flown
  })
})

describe('the save queue', () => {
  it('stores the row before its recording, and holds each save until the one before it has finished', async () => {
    calls.length = 0
    const row = { world: 'local', title: '', session: 'local-1', mode: 'joust', team: '', started: 1, ended: 2, reason: FLYING, players: '2', kills: 0, deaths: 0, cheated: 0, developer: 0, grade: '', remarks: '', wire: 0, passes: 0, traps: 0, points: 0, scored: 0, disabled: 0, carriers: 0, destroyers: 0, hits: 0, parked: 0 }
    void save(row, { session: 'local-1', started: 1, text: 'first' })
    void save(null, { session: 'local-1', started: 1, text: 'final' })
    await settle()
    expect(calls).toEqual(['row flying', 'upload first']) // the final waits: the first is still uploading
    uploads.shift()!()
    await settle()
    expect(calls).toEqual(['row flying', 'upload first', 'stored first', 'upload final'])
    uploads.shift()!()
    await settle()
    expect(calls[calls.length - 1]).toBe('stored final')
  })
  it('skips a recording with no session to bind to', async () => {
    calls.length = 0
    await save(null, { session: '', started: 1, text: 'orphan' })
    await save(null, null)
    expect(calls).toEqual([])
  })
})

// engine.ts cannot be imported (WebGL at module scope): its hooks are read
// from its source, and lift cuts one top-level function out of it.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

type Saved = [Record<string, unknown> | null, { session: string; text: string } | null]
function engine(setup: string) {
  return new Function(
    'checkpoint_due',
    'tally',
    `let running=true, playback=false, MULTIPLAYER=false, DEV_MODE=false, sim_time=0, glance=0, mission_zero=0, checkpoint_at=-Infinity, onExit=null;
     const cfg={ task:'joust', cheats:{} }; let own_kills=0, own_deaths=0; const passes=[]; const mission_began=1700; const toll_row=()=>({ carriers:2 }), lot_row=()=>({ parked:3 });
     let net=null, match_started=0, session_over=false, match_mode='furball', rendered=''; const join={ server:'world', title:'Match', session:'world-session' }; const remotes=new Map();
     const saves=[], rows=[];
     const checkpoint_save=(row,replay)=>{ saves.push([row,replay]); }, net_record=(row)=>rows.push(row);
     const timers=[]; let deferred=false; const setTimeout=(f)=>deferred?timers.push(f):f(), lounge_stop=()=>{}, wrecks_clear=()=>{}, alighted_none=()=>{};
     const notice=()=>{}, translate=(m)=>m, settle=()=>{ while(timers.length) timers.shift()(); };
     const CHECKPOINT_FLYING='flying', CHECKPOINT_SORTIE=5;
     const recording_file=()=>{ rendered=MULTIPLAYER?welcome_mode():cfg.task; // the mode the real one stamps its header with
       return { session:MULTIPLAYER?'world-session':'local-1700', started:MULTIPLAYER?900:1700, text:'at '+Math.round(sim_time) }; };
     let traded=false;
     ${['passes_row', 'sortie_row', 'sortie_reason', 'welcome_mode', 'match_row', 'recording_checkpoint', 'exit_match', 'sortie_upload', 'net_finish', 'net_end'].map(lift).join('\n')}
     const fly=(seconds,rate=1)=>{ for(let k=0;k<seconds*10;k++){ sim_time=Math.round(sim_time*10+rate)/10; glance=Math.round(glance*10+1)/10; recording_checkpoint(); } };
     ${setup}`
  )(due, tally) as { saves: Saved[]; rows: Record<string, unknown>[] }
}

describe('the log shows a flight that never finished', () => {
  it('labels the reason a flying row keeps', () => {
    const log = readFileSync(fileURLToPath(new URL('../components/MatchLog.tsx', import.meta.url)), 'utf8')
    expect(log).toContain(`${FLYING}: t\`Unfinished\``)
  })
})

describe('the engine saves a flight as it flies', () => {
  it('saves a sortie flying at 5 s and every minute after, recording and all', () => {
    const { saves } = engine('fly(130); return { saves };')
    expect(saves.map(([row]) => row && row.reason)).toEqual(['flying', 'flying', 'flying'])
    expect(saves.map(([, replay]) => replay && replay.text)).toEqual(['at 5', 'at 65', 'at 125'])
    expect(saves[0][0]).toMatchObject({ world: 'local', session: 'local-1700', started: 1700, mode: 'joust' })
  })
  it('saves every minute of play at 64×, not every minute flown', () => {
    const { saves } = engine('fly(130, 64); return { saves };') // 8,320 s flown, which a period on the flight clock would save 139 times
    expect(saves).toHaveLength(3)
    expect(saves[0][1]?.text).toBe('at 6')
  })
  it('saves nothing while a replay plays, or before a match has started', () => {
    expect(engine('playback=true; fly(70); return { saves };').saves).toEqual([])
    expect(engine(`MULTIPLAYER=true; net={ welcome:{ spawn:{ mode:'furball' } }, teams:new Map(), slot:0, leave:()=>{} };
      fly(70); return { saves };`).saves).toEqual([]) // connected, still in the waiting room: no match to key a row on
  })
  it('saves a match against its world session once it has started', () => {
    const { saves } = engine(`MULTIPLAYER=true; net={ welcome:{ spawn:{ mode:'furball' } }, teams:new Map(), slot:0, leave:()=>{} }; match_started=900;
      fly(10); return { saves };`)
    expect(saves).toHaveLength(1)
    expect(saves[0][0]).toMatchObject({ world: 'world', session: 'world-session', started: 900, reason: 'flying' })
  })
  it('finishes the row with its real reason and queues the last recording behind the checkpoints', () => {
    const { saves, rows } = engine('fly(70); own_kills=1; exit_match(); return { saves, rows };')
    expect(rows).toHaveLength(1)
    expect(rows[0]).toMatchObject({ session: 'local-1700', reason: 'victory', kills: 1, carriers: 2 })
    expect(saves[saves.length - 1]).toEqual([null, { session: 'local-1700', started: 1700, text: 'at 70' }])
  })
  // A match the server ends, or whose connection drops, ends through net_end,
  // and only the pilot's exit uploaded the recording, which net_end's own exit
  // passes by: the stored copy stopped at the last checkpoint, without the
  // kill that ended the match.
  const match = `MULTIPLAYER=true; net={ welcome:{ spawn:{ mode:'furball' } }, teams:new Map(), slot:0, leave:()=>{} }; match_started=900;
    let exits=0; onExit=()=>{ exits++; };`
  const finals = (saves: Saved[]) => saves.filter(([row]) => row === null)
  it('uploads the recording when a match ends under the pilot, its ending included', () => {
    for (const reason of ['finished', 'gone', 'silent']) {
      const { saves, rows, exits } = engine(`${match}
        fly(70); deferred=true; net_end('${reason}', null); fly(1.8); settle();
        exit_match(); settle(); return { saves, rows, exits };`) as ReturnType<typeof engine> & { exits: number }
      expect(rows, reason).toHaveLength(1)
      expect(rows[0], reason).toMatchObject({ session: 'world-session', reason, carriers: 2 })
      expect(finals(saves), reason).toEqual([[null, { session: 'world-session', started: 900, text: 'at 72' }]])
      expect(exits, reason).toBe(1)
    }
  })
  it('uploads once when the pilot leaves before the ended match does', () => {
    const { saves } = engine(`${match}
      fly(70); deferred=true; net_end('finished', null); fly(1); exit_match(); settle(); return { saves };`)
    expect(finals(saves)).toEqual([[null, { session: 'world-session', started: 900, text: 'at 71' }]])
  })
  // net_finish lets the session go before either ending renders the
  // recording, so a header read from the welcome then named every match a
  // furball.
  it("stamps the last recording with the match's own mode, however the match ends", () => {
    const joust = match.replace("mode:'furball'", "mode:'joust'")
    for (const ending of ["deferred=true; net_end('finished', null); fly(1.8); settle();", 'exit_match();']) {
      const { saves, rows, rendered } = engine(`${joust}
        fly(70); ${ending} return { saves, rows, rendered };`) as ReturnType<typeof engine> & { rendered: string }
      expect(finals(saves), ending).toHaveLength(1)
      expect(rendered, ending).toBe('joust')
      expect(rows[0], ending).toMatchObject({ mode: 'joust' })
    }
  })
  it('uploads nothing when a match ends inside five seconds', () => {
    const { saves } = engine(`${match}
      fly(3); deferred=true; net_end('finished', null); fly(1.8); settle(); return { saves };`)
    expect(finals(saves)).toEqual([])
  })
  it('leaves nothing for an aborted start', () => {
    const { saves, rows } = engine('fly(4); exit_match(); return { saves, rows };')
    expect([saves, rows]).toEqual([[], []])
  })
  it('records a match\'s finish on its own row', () => {
    const { rows } = engine(`MULTIPLAYER=true; net={ welcome:{ spawn:{ mode:'furball' } }, teams:new Map(), slot:0, leave:()=>{} }; match_started=900;
      net_finish('left'); return { rows };`)
    expect(rows).toHaveLength(1)
    expect(rows[0]).toMatchObject({ world: 'world', session: 'world-session', started: 900, reason: 'left', mode: 'furball' })
  })
  it('marks a row flown in developer mode, solo or in a match, and no other', () => {
    expect(engine('fly(70); exit_match(); return { rows };').rows[0]).toMatchObject({ developer: 0, cheated: 0 })
    expect(engine('DEV_MODE=true; fly(70); exit_match(); return { rows };').rows[0]).toMatchObject({ developer: 1, cheated: 0 })
    const match = `MULTIPLAYER=true; net={ welcome:{ spawn:{ mode:'furball' } }, teams:new Map(), slot:0, leave:()=>{} }; match_started=900;`
    expect(engine(match + 'net_finish(\'left\'); return { rows };').rows[0]).toMatchObject({ developer: 0 })
    expect(engine('DEV_MODE=true; ' + match + 'net_finish(\'left\'); return { rows };').rows[0]).toMatchObject({ developer: 1 })
  })
  it('starts each mission\'s saves afresh', () => {
    expect(lift('start_mission')).toContain('mission_zero=sim_time; fuel_read=false; checkpoint_at=-Infinity;')
    expect(source).toContain('step_world(h); radar_step(h); pod_step(h); rwr_step(h); recording_checkpoint();')
  })
})

// The scripted landings (Shift+1..0, &scenario=N) fly the jet to a touchdown:
// developer mode alone, and never in a match, whose world the server flies, or
// in a replay, whose jets the recording flies.
describe('the developer\'s scripted flying', () => {
  const allowed = (developer: boolean, match: boolean, replay: boolean) => new Function(`const DEV_MODE=${developer}, MULTIPLAYER=${match}, playback=${replay ? '{}' : 'null'}; ${lift('scaffolding')} return scaffolding();`)() as boolean
  it('is allowed in developer mode, solo and live, only', () => {
    expect(allowed(true, false, false)).toBe(true)
    expect([allowed(false, false, false), allowed(true, true, false), allowed(true, false, true)]).toEqual([false, false, false])
  })
  it('gates the scenarios on it, from the keys and from the address alike', () => {
    expect(lift('start_test')).toMatch(/^function start_test\(i\)\{ const sc=TESTS\[i\]; if\(!sc \|\| crash_t>0 \|\| !scaffolding\(\)\) return;/)
    expect(lift('start_mission')).toMatch(/const scq=devq\.get\("scenario"\); if\(scq!==null&&scaffolding\(\)\)\{/)
  })
})
