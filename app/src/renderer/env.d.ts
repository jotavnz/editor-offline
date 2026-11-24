import type { BmeditApi } from '../shared/ipc'

declare global {
  interface Window {
    bmedit: BmeditApi
  }
}
export {}
