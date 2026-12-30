// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync, statSync } from 'fs'
import { fileURLToPath } from 'url'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import aim9m_model_url from '../assets/aim9m.glb?url'
import rounds_far_url from '../assets/rounds-far.glb?url'

// Outside the shell, as a test runs: an asset is fetched directly.
vi.mock('@mochi/web', () => ({
  isInShell: () => false,
  initShellBridge: async () => ({}),
  shellGet: async () => null,
}))

// The shell's carrying, as a test of 'through the shell' sets it, and the
// module itself otherwise, which outside the shell answers null. One mock for
// the whole file (#254): a vi.doMock queued in each test raced the
// vi.doUnmock queued after the test before it, both resolved as the next
// import ran, and under load the unmock could land last, so the test ran
// against a carried it never set and its shell never failed.
type Carried = (url: string, progress?: (received: number) => void) => Promise<ArrayBuffer | null>
const shell = vi.hoisted(() => ({ carried: undefined as Carried | undefined }))
vi.mock('./carried', async (original) => {
  const real = await original<typeof import('./carried')>()
  return { carried: ((url, progress) => (shell.carried ?? real.carried)(url, progress)) as Carried }
})

// A response whose body the test feeds by hand, as a download arrives.
function feed(headers: Record<string, string>) {
  let push: (bytes: number) => void = () => {}
  let end: () => void = () => {}
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      push = (bytes) => controller.enqueue(new Uint8Array(bytes))
      end = () => controller.close()
    },
  })
  return {
    response: new Response(body, { headers }),
    push: (n: number) => push(n),
    end: () => end(),
  }
}

// A response of chosen bytes, fed by hand.
function stream() {
  let controller: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({ start: (given) => void (controller = given) })
  return {
    response: new Response(body),
    push: (...bytes: number[]) => controller.enqueue(new Uint8Array(bytes)),
    end: () => controller.close(),
  }
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

// The round's distant stage as a build leaves a model it cut in two (#375),
// which a test's own run never does. A test says so by asking for that model.
vi.mock('../assets/rounds-far.glb?parts', () => ({ default: ['/assets/rounds-far-1.glb', '/assets/rounds-far-2.glb'] }))

describe('the loading percentage', () => {
  let preload: typeof import('./preload')
  beforeEach(async () => {
    vi.resetModules()
    preload = await import('./preload')
    preload.PAUSES.length = 0
  })
  afterEach(() => vi.unstubAllGlobals())

  it('counts a compressed model against its size as built', async () => {
    const size = statSync(
      fileURLToPath(new URL('../assets/aim9m.glb', import.meta.url))
    ).size
    const download = feed({
      'Content-Encoding': 'br',
      'Content-Type': 'model/gltf-binary',
    })
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => download.response)
    )

    const done = preload.asset(aim9m_model_url)
    await settle()
    const half = Math.floor(size / 2)
    download.push(half)
    await settle()
    expect(preload.progress().percent).toBe(Math.floor((half / size) * 100))
    expect(preload.progress()).toMatchObject({ received: half, total: size }) // the bytes behind it, which the loading page counts from its own first frame
    download.push(size - half)
    download.end()
    expect((await done).byteLength).toBe(size)
    expect(preload.progress().percent).toBe(100)
  })

  it('takes a length only from a response that is not encoded', async () => {
    const plain = feed({ 'Content-Length': '200' })
    const packed = feed({ 'Content-Encoding': 'br', 'Content-Length': '40' })
    const responses = [plain.response, packed.response]
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => responses.shift()!)
    )

    void preload.asset('/elsewhere/plain.bin')
    await settle()
    plain.push(100)
    await settle()
    expect(preload.progress().percent).toBe(50)

    // The compressed length is not the decoded total: it adds nothing.
    void preload.asset('/elsewhere/packed.bin')
    await settle()
    packed.push(60)
    await settle()
    expect(preload.progress().percent).toBe(Math.floor((160 / 200) * 100))
  })
})

describe('a model the build cut into parts', () => {
  const size = statSync(fileURLToPath(new URL('../assets/rounds-far.glb', import.meta.url))).size
  let preload: typeof import('./preload')
  beforeEach(async () => {
    vi.resetModules()
    shell.carried = async () => null // outside the shell, without waiting on its library's import for each part
    preload = await import('./preload')
  })
  afterEach(() => {
    shell.carried = undefined
    vi.unstubAllGlobals()
  })

  it('fetches its parts, never the whole, and joins them in order however they land', async () => {
    const arrivals = new Map<string, ReturnType<typeof stream>>()
    const fetch = vi.fn(async (url: string) => {
      const arrival = stream()
      arrivals.set(url, arrival)
      return arrival.response
    })
    vi.stubGlobal('fetch', fetch)

    const done = preload.asset(rounds_far_url)
    await settle()
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/assets/rounds-far-1.glb', '/assets/rounds-far-2.glb'])

    // The second part lands first, whole; the bar counts both against the model's own size.
    arrivals.get('/assets/rounds-far-2.glb')!.push(3, 4, 5)
    arrivals.get('/assets/rounds-far-2.glb')!.end()
    await settle()
    expect(preload.progress()).toMatchObject({ received: 3, total: size })
    arrivals.get('/assets/rounds-far-1.glb')!.push(1, 2)
    await settle()
    expect(preload.progress()).toMatchObject({ received: 5, total: size })
    arrivals.get('/assets/rounds-far-1.glb')!.end()
    expect([...new Uint8Array(await done)]).toEqual([1, 2, 3, 4, 5])
  })

  it('takes each part through the shell, and fetches itself only one the shell will not carry', async () => {
    shell.carried = async (url, progress) => {
      progress?.(1)
      return url === '/assets/rounds-far-1.glb' ? new Uint8Array([1, 2]).buffer : null
    }
    const arrival = stream()
    const fetch = vi.fn(async (_url: string) => arrival.response)
    vi.stubGlobal('fetch', fetch)

    const done = preload.asset(rounds_far_url)
    await settle()
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/assets/rounds-far-2.glb'])
    // The byte the shell counted of the second part is not kept: it is fetched afresh.
    expect(preload.progress().received).toBe(2)
    arrival.push(3, 4)
    arrival.end()
    expect([...new Uint8Array(await done)]).toEqual([1, 2, 3, 4])
  })

  it('fails when one part does, and fetches afresh when asked again', async () => {
    let broken = true
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (url === '/assets/rounds-far-1.glb') return new Response(new Uint8Array([1, 2]))
        return broken ? new Response(null, { status: 503 }) : new Response(new Uint8Array([3]))
      })
    )

    await expect(preload.asset(rounds_far_url)).rejects.toThrow('HTTP 503')
    broken = false
    expect([...new Uint8Array(await preload.asset(rounds_far_url))]).toEqual([1, 2, 3])
  })
})

describe('a failed download', () => {
  let preload: typeof import('./preload')
  beforeEach(async () => {
    vi.resetModules()
    preload = await import('./preload')
    preload.PAUSES.length = 0
  })
  afterEach(() => vi.unstubAllGlobals())

  it('hands a failure to whoever asked, and fetches afresh when asked again', async () => {
    const download = feed({ 'Content-Length': '10' })
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(new Response(null, { status: 503 }))
      .mockResolvedValueOnce(download.response)
    vi.stubGlobal('fetch', fetch)

    await expect(preload.asset('/elsewhere/lost.bin')).rejects.toThrow(
      'HTTP 503'
    )
    // A failed download is not outstanding work: no stall clock runs on it.
    expect(preload.progress().idle).toBe(0)

    // The next mission asks again, and the download starts afresh.
    const again = preload.asset('/elsewhere/lost.bin')
    await settle()
    download.push(10)
    download.end()
    expect((await again).byteLength).toBe(10)
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('lets go of a file it is told to forget, and fetches it afresh when asked again', async () => {
    const first = feed({ 'Content-Length': '10' }), under = feed({ 'Content-Length': '30' }), again = feed({ 'Content-Length': '10' })
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(first.response)
      .mockResolvedValueOnce(under.response)
      .mockResolvedValueOnce(again.response)
    vi.stubGlobal('fetch', fetch)
    const done = preload.asset('/elsewhere/spent.bin')
    await settle()
    first.push(10)
    first.end()
    await done
    const waiting = preload.asset('/elsewhere/under.bin')
    await settle()
    under.push(20)
    await settle()
    expect(preload.progress()).toMatchObject({ received: 30, total: 40 })
    preload.forget('/elsewhere/spent.bin')
    expect(preload.progress()).toMatchObject({ received: 20, total: 30 }) // it counts no more, in or to come

    const fresh = preload.asset('/elsewhere/spent.bin')
    expect(fresh).not.toBe(done)
    await settle()
    expect(fetch).toHaveBeenCalledTimes(3)
    again.push(10)
    again.end()
    expect((await fresh).byteLength).toBe(10)

    preload.forget('/elsewhere/under.bin') // one still coming reaches whoever waits on it
    under.push(10)
    under.end()
    expect((await waiting).byteLength).toBe(30)
  })

  it('tries a download again after each pause, and only then fails', async () => {
    const answers = [503, 0, 200]
    const fetch = vi.fn(async () => {
      const status = answers.shift()!
      if (!status) throw new TypeError('network down')
      return new Response(status === 200 ? new Uint8Array([1, 2]) : null, { status })
    })
    vi.stubGlobal('fetch', fetch)
    preload.PAUSES.push(0, 0)
    expect([...new Uint8Array(await preload.asset('/elsewhere/dropped.bin'))]).toEqual([1, 2])
    expect(fetch).toHaveBeenCalledTimes(3)
    answers.push(503, 503, 404, 200)
    await expect(preload.asset('/elsewhere/gone.bin')).rejects.toThrow('HTTP 404') // the last failure is what is said
    expect(fetch).toHaveBeenCalledTimes(6)
  })

  it('leaves no unhandled rejection when nobody waits on a preload', async () => {
    const unhandled: unknown[] = []
    const listen = (reason: unknown) => unhandled.push(reason)
    process.on('unhandledRejection', listen)
    shell.carried = async () => null // the stand-in for the web library is imported by one download at a time
    try {
      const fetch = vi.fn(async () => {
        throw new TypeError('network down')
      })
      vi.stubGlobal('fetch', fetch)
      preload.preload(['/a.bin', '/b.bin', '/c.bin', '/d.bin', '/e.bin'])
      for (let i = 0; i < 25; i++) await settle()
      expect(fetch).toHaveBeenCalledTimes(5) // and each that fails makes way for the next
      expect(unhandled).toEqual([])
    } finally {
      shell.carried = undefined
      process.off('unhandledRejection', listen)
    }
  })
})

// What the menu has begun ahead: a few at a time, in order, and never in the way
// of what a flight waits on.
describe('downloads begun ahead', () => {
  let preload: typeof import('./preload')
  let asked: string[], land: Record<string, () => void>
  beforeEach(async () => {
    vi.resetModules()
    asked = []
    land = {}
    shell.carried = (url) => {
      asked.push(url)
      return new Promise((resolve) => (land[url] = () => resolve(new ArrayBuffer(8))))
    }
    preload = await import('./preload')
  })
  afterEach(() => (shell.carried = undefined))
  const files = (names: string) => [...names].map((n) => `/${n}.bin`)

  it('come a few at a time, the first needed first, each once', async () => {
    preload.preload([...files('abcdef'), '/a.bin'])
    expect(asked).toEqual(files('abcd'))
    land['/c.bin']()
    await settle()
    expect(asked).toEqual(files('abcde'))
    for (const url of files('abde')) land[url]()
    await settle()
    expect(asked).toEqual(files('abcdef'))
  })

  it('give way to another list, but for those already on their way', async () => {
    preload.preload(files('abcdef'))
    preload.preload(files('gb'))
    for (const url of files('abcd')) land[url]()
    await settle()
    expect(asked).toEqual(files('abcdg'))
    preload.preload(files('hi'))
    preload.preload([])
    land['/g.bin']()
    await settle()
    expect(asked).toEqual(files('abcdghi')) // begun at once: there was room
  })

  it('wait while somebody waits on a download, and count for nothing on the loading page until they are asked for', async () => {
    void preload.asset('/own.bin')
    preload.preload(files('ab'))
    expect(asked).toEqual(['/own.bin'])
    land['/own.bin']()
    await settle()
    expect(asked).toEqual(['/own.bin', ...files('ab')])
    expect(preload.progress()).toMatchObject({ received: 8, total: 8, percent: 100, idle: 0 })
    land['/a.bin']()
    await settle()
    expect(preload.progress().received).toBe(8)
    void preload.asset('/a.bin')
    expect(preload.progress().received).toBe(16)
    preload.afresh() // a new flight has asked for none of them yet
    expect(preload.progress()).toMatchObject({ received: 0, total: 0 })
  })

  it('keep a parsed file in the count without its bytes, and fetch it afresh when asked again', async () => {
    const done = preload.asset('/jet.bin')
    land['/jet.bin']()
    await done
    preload.spend('/jet.bin')
    expect(preload.progress()).toMatchObject({ received: 8, total: 8 })
    void preload.asset('/jet.bin')
    expect(asked).toEqual(['/jet.bin', '/jet.bin'])
  })
})

describe('through the shell', () => {
  afterEach(() => {
    shell.carried = undefined
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('takes a model the shell carried, counting its progress, and fetches nothing', async () => {
    const size = statSync(
      fileURLToPath(new URL('../assets/aim9m.glb', import.meta.url))
    ).size
    let report: (received: number) => void = () => {}
    let land: (bytes: ArrayBuffer) => void = () => {}
    vi.resetModules()
    shell.carried = (_url, progress) => {
      report = progress ?? (() => {})
      return new Promise<ArrayBuffer>((resolve) => (land = resolve))
    }
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const preload = await import('./preload')

    const done = preload.asset(aim9m_model_url)
    await settle()
    const half = Math.floor(size / 2)
    report(half)
    expect(preload.progress().percent).toBe(Math.floor((half / size) * 100))
    land(new ArrayBuffer(size))
    expect((await done).byteLength).toBe(size)
    expect(preload.progress().percent).toBe(100)
    expect(fetch).not.toHaveBeenCalled()
  })

  it('fetches it itself when the shell will not carry it', async () => {
    vi.resetModules()
    shell.carried = async () => null
    const download = feed({ 'Content-Length': '10' })
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => download.response)
    )
    const preload = await import('./preload')
    const done = preload.asset('/elsewhere/direct.bin')
    await settle()
    download.push(10)
    download.end()
    expect((await done).byteLength).toBe(10)
  })

  it('starts the count and the stall clock again when the shell fails part way', async () => {
    let clock = 0
    vi.spyOn(performance, 'now').mockImplementation(() => clock)
    let report: (received: number) => void = () => {}
    let fail: () => void = () => {}
    vi.resetModules()
    shell.carried = (_url, progress) => {
      report = progress ?? (() => {})
      return new Promise<null>((resolve) => (fail = () => resolve(null)))
    }
    const download = feed({ 'Content-Length': '10' })
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => download.response)
    )
    const preload = await import('./preload')
    const done = preload.asset('/elsewhere/broken.bin')
    await settle()
    report(7)
    clock = 15000
    fail()
    await settle()
    clock = 16000
    // The direct fetch has just begun: idle since it started, not since the
    // shell's last report.
    expect(preload.progress().idle).toBe(1000)
    download.push(10)
    download.end()
    const bytes = await done
    // Exactly the file: the shell's seven bytes are not added to it.
    expect(bytes.byteLength).toBe(10)
    expect(preload.progress().percent).toBe(100)
  })
})

// The engine's LOADING screen. It used to leave only on a failed download in
// the preload map, which forgot the failure at once, so a failed carrier or
// aircraft held the screen for good; read off every download in the map, a
// model the menu began and this mission never asks for would fail every
// mission instead. The gate fails on its own loads.
describe("the engine's loading gate", () => {
  const engine = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )

  it('hears the carrier, the aircraft and the map fail', () => {
    // the pilot's own and, in a joust, the bandit's; another player's loads when it is first met
    expect(engine).toContain(
      '\nfor(const kind of new Set([jet_kind(own_aircraft()), ...(bandit_flown()?[jet_kind(cfg.opponent)]:[])])) init_external_model(kind).catch(e=>load_failed("aircraft",e));'
    )
    expect(engine).toContain('if(!home.loading) init_carrier_model(home).catch(e=>load_failed("carrier",e));') // the ship he starts by; any other comes while he flies, and only warns
    expect(engine).toContain('catch(error){ load_failed("map",error); }')
  })

  it('fails on its own loads and the flight core, not on the preload map', () => {
    expect(engine).toMatch(
      /const failure=load_failure\|\|\(flight_failure\(\)\?\{ part:"core", detail:flight_failure\(\) \}:null\);\s*if\(failure \|\| lp\.idle>20000\)/
    )
    expect(engine).not.toMatch(/lp\.failed/)
  })

  // The detailed cockpit is its own download (#572): fired after the gate
  // with nothing to hear it fail, a failed one left the mission flying with
  // a cockpit of dead glass and nothing to click. It is the gate's own load,
  // as the aircraft it replaced part of was.
  it("waits on the player's cockpit and fails on it, naming it", async () => {
    const start = engine.indexOf('async function init_external_model(kind){')
    const body = engine.slice(start, engine.indexOf('\n}\n', start) + 2)
    const load = (cockpit: () => Promise<unknown>) =>
      new Function(
        'cockpit',
        `const cfg = { opponent: 'fa18c' }, bandit_flown = () => true, own_aircraft = () => 'fa18c', jet_kind = (kind) => kind, fleet = {}, fleet_loading = {}, fleet_exterior = {}, renderer = {}, PIT_NEW = true, PIT_NEW_URL = 'fa18c-cockpit.glb';
         const AIRCRAFT_MODELS = { fa18c: { cockpit: true, exterior: { url: 'fa18c.glb' } } }, said = [];
         let model_active = false, pit_new_stock = null, pit_module = null;
         const exterior_load = async () => ({}), exterior_profile = () => ({}), own_warned = () => {}, init_far_model = async () => {};
         const model_stock = (url) => url === PIT_NEW_URL ? cockpit() : Promise.resolve({});
         const apply_model_all = () => said.push(['applied', model_active, !!pit_new_stock]);
         ${body}
         return init_external_model('fa18c').then(() => said, (e) => [...said, ['failed', model_active, e.message]]);`
      )(cockpit) as Promise<unknown[][]>
    expect(await load(async () => ({ scene: {} }))).toEqual([['applied', true, true]])
    expect(await load(async () => { throw new Error('503') })).toEqual([
      ['failed', false, 'aircraft model: not loaded fa18c-cockpit.glb (503)'],
    ])
  })

  // The bandit flies in a joust alone (#374): a free flight neither waits for its
  // aircraft's model nor draws it, and a match draws it as the first remote.
  it("waits for the bandit's aircraft in a joust alone", async () => {
    const line = (start: string) => { const at = engine.indexOf(start); return engine.slice(at, engine.indexOf('\n', at)) }
    const start = engine.indexOf('async function init_external_model(kind){')
    const body = engine.slice(start, engine.indexOf('\n}\n', start) + 2)
    const flight = (task: string, match: boolean) =>
      new Function(
        `const cfg = { opponent: 'j20', task: '${task}' }, MULTIPLAYER = ${match}, own_aircraft = () => 'fa18c', jet_kind = (kind) => kind, fleet = {}, fleet_loading = {}, fleet_exterior = {}, renderer = {}, PIT_NEW = false;
         const AIRCRAFT_MODELS = { fa18c: { exterior: { url: 'fa18c.glb' } }, j20: { exterior: { url: 'j20.glb' } } };
         let model_active = false, pit_new_stock = null, pit_module = null, PIT_NEW_URL = '';
         const exterior_load = async () => ({}), exterior_profile = () => ({}), own_warned = () => {}, init_far_model = async () => {}, model_stock = async () => ({}), dressed = [];
         const ownship = { group: 'own' }, bandit = { group: 'bandit' }, jet_dress = (group, kind) => dressed.push([group, kind]), jet_named = () => 'j20', jet_worn = () => {}, position_aircraft_lights = () => {}, airframe_show = () => {}, assign_loadout = () => {}, loadout = () => {}, bandit_fit = () => {}, update_rails = () => {}, bandit_remaining = () => 0;
         ${line('function bandit_flown(')}
         ${engine.slice(engine.indexOf('function apply_model_all('), engine.indexOf('// own_mask: the core attach'))}
         ${body}
         return init_external_model('fa18c').then(() => { const alone = model_active; return init_external_model('j20').then(() => ({ alone, active: model_active, dressed })) });`
      )() as Promise<unknown>
    expect(await flight('free', false)).toEqual({ alone: true, active: true, dressed: [['own', 'fa18c']] })
    expect(await flight('joust', false)).toEqual({ alone: false, active: true, dressed: [['own', 'fa18c'], ['bandit', 'j20']] })
    expect(await flight('joust', true)).toEqual({ alone: true, active: true, dressed: [['own', 'fa18c'], ['bandit', 'j20']] })
  })

  // An aircraft with a cockpit of its own (station.ts) names its module, which is
  // loaded first and gives the model; one whose module has none is flown from its HUD.
  it("loads the cockpit an aircraft's own module names", async () => {
    const start = engine.indexOf('async function init_external_model(kind){')
    const body = engine.slice(start, engine.indexOf('\n}\n', start) + 2)
    const load = (module: () => Promise<unknown>) =>
      new Function(
        'module',
        `const cfg = { opponent: 'fa18c' }, bandit_flown = () => true, own_aircraft = () => 'j20', jet_kind = (kind) => kind, fleet = { fa18c: {} }, fleet_loading = {}, fleet_exterior = {}, renderer = {}, PIT_NEW = true, loaded = [];
         const AIRCRAFT_MODELS = { j20: { cockpit: module, exterior: { url: 'j20.glb' } } };
         let model_active = false, pit_new_stock = null, pit_module = null, PIT_NEW_URL = 'fa18c-cockpit.glb', PIT_NEW_POINTS = 'fa18c points';
         const exterior_load = async () => ({}), exterior_profile = () => ({}), own_warned = () => {}, init_far_model = async () => {}, apply_model_all = () => {}, sounds = [], audio_sounds = (set) => sounds.push(set);
         const model_stock = async (url) => { loaded.push(url); return {} };
         ${body}
         return init_external_model('j20').then(() => ({ loaded, sounds, points: PIT_NEW_POINTS, fitted: !!AIRCRAFT_MODELS.j20.cockpit, active: model_active }));`
      )(module) as Promise<unknown>
    expect(await load(async () => ({ model: 'j20-cockpit.glb', points: 'j20 points', sounds: { chime: 'chime.mp3' } }))).toEqual({ loaded: ['j20-cockpit.glb'], sounds: [{ chime: 'chime.mp3' }], points: 'j20 points', fitted: true, active: true })
    expect(await load(async () => null)).toEqual({ loaded: [], sounds: [], points: 'fa18c points', fitted: false, active: true })
  })
})
