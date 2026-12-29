/// <reference types="vite/client" />

declare module '*.po' {
  import { type Messages } from '@lingui/core'
  export const messages: Messages
}

// Go's runtime for the flight core, which the build puts in assets: named here
// so that a checkout that has not built the core passes its type check.
declare module '*/wasm_exec.js'
