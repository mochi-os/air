// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Work done ahead of when it is needed, in a worker (preparer.ts), so that
// neither the menu nor the loading page waits on it: arithmetic whose answer
// rests on nothing but what it is given (jobs.ts), such as the sea's waves for
// a wind or the samples of a sound. Whoever needs an answer that is not in yet
// works it out there and then, so that nothing depends on the worker.

// Job is one of the works, by its name and what it is given. Its answer is held
// for prepared, or handed to take, once, the moment it is in.
export interface Job {
  name: string
  given: unknown[]
  take?: Take
}
type Take = (value: any) => void

interface Asked {
  takes: Take[]
  make?: () => unknown
}
const asked = new Map<string, Asked>() // what the worker has yet to answer
const held = new Map<string, unknown>() // its answers, until they are wanted, and those worked out here
const spent = new Set<string>() // those handed to whoever takes them, which the menu does not ask for again
let wanted = new Set<string>() // what the menu last asked for
let worker: Promise<Worker> | null = null
let failed = false // it could not be started, or died: not tried again this visit

const key = (job: Job): string => JSON.stringify([job.name, ...job.given])

function fail(message: string): void {
  if (failed) return
  failed = true
  console.warn('work ahead:', message)
  worker?.then((made) => made.terminate()).catch(() => {})
  worker = null
  const left = [...asked.values()]
  asked.clear()
  for (const { takes, make } of left) if (make) for (const take of takes) take(make())
}

function answered({ key: name, value, fault }: { key: string; value?: unknown; fault?: string }): void {
  const one = asked.get(name)
  if (!one) return
  asked.delete(name)
  if (fault) console.warn('work ahead:', fault)
  const answer = fault ? one.make?.() : value
  if (answer !== undefined) {
    if (one.takes.length) {
      spent.add(name)
      for (const take of one.takes) take(answer)
    } else if (wanted.has(name) && !held.has(name)) held.set(name, answer)
  }
  if (asked.size || !worker) return
  void worker.then((made) => made.terminate())
  worker = null
}

function begin(): Promise<Worker> {
  // inline: a blob of the whole script, as the shell's frame has an opaque
  // origin, which may start no worker from an address (head.ts)
  return (worker ??= import('./preparer.ts?worker&inline').then(({ default: Preparer }) => {
    const made: Worker = new Preparer()
    made.onmessage = ({ data }: MessageEvent) => answered(data)
    made.onerror = (event: ErrorEvent) => {
      event.preventDefault()
      fail(event.message || 'the worker failed')
    }
    return made
  }))
}

// ask has the worker work out those it has not been asked for.
function ask(jobs: Job[]): void {
  const fresh = jobs.filter((job) => !asked.has(key(job)))
  for (const job of fresh) asked.set(key(job), { takes: [] })
  if (!fresh.length) return
  begin()
    .then((made) => made.postMessage(fresh.map((job) => ({ key: key(job), name: job.name, given: job.given }))))
    .catch((error) => fail(String(error)))
}

const able = (): boolean => !failed && typeof Worker !== 'undefined'

// prepare has jobs worked out ahead, the first needed first, in place of those
// given before, whose answers are let go.
export function prepare(jobs: Job[]): void {
  wanted = new Set(jobs.map(key))
  for (const name of [...held.keys()]) if (!wanted.has(name)) held.delete(name)
  if (!able()) return
  const left = jobs.filter((job) => !held.has(key(job)) && !spent.has(key(job)))
  ask(left)
  for (const job of left) if (job.take) asked.get(key(job))!.takes = [job.take]
}

// prepared is a job's answer, worked out by make where it is not in yet, and held
// for the next flight.
export function prepared<T>(name: string, given: unknown[], make: () => T): T {
  const one = key({ name, given })
  if (!held.has(one)) held.set(one, make())
  return held.get(one) as T
}

// arrive hands take a job's answer: at once where it is in, once the worker has
// it where not, and worked out by make where there is no worker.
export function arrive<T>(name: string, given: unknown[], make: () => T, take: (value: T) => void): void {
  const job = { name, given }
  const one = key(job)
  const ready = held.has(one)
  if (!ready && able()) {
    ask([job])
    const waiting = asked.get(one)!
    waiting.make = make
    waiting.takes.push(take)
    return
  }
  const value = ready ? (held.get(one) as T) : make()
  held.delete(one)
  spent.add(one)
  take(value)
}

// reset forgets it all: for tests, which share the module across cases.
export function reset(): void {
  asked.clear()
  held.clear()
  spent.clear()
  wanted = new Set()
  worker = null
  failed = false
}
