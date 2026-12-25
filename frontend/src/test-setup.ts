import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Node 26 jsdom environment omits localStorage unless --localstorage-file is set.
if (typeof window !== 'undefined' && !window.localStorage) {
  const store = new Map<string, string>()
  const storageShim: Storage = {
    get length() {
      return store.size
    },
    clear() {
      store.clear()
    },
    getItem(key: string) {
      return store.get(key) ?? null
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null
    },
    removeItem(key: string) {
      store.delete(key)
    },
    setItem(key: string, value: string) {
      store.set(key, String(value))
    },
  }
  Object.defineProperty(window, 'localStorage', {
    value: storageShim,
    configurable: true,
  })
}

afterEach(() => {
  cleanup()
})
