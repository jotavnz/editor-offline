import type { BmeditApi } from '../shared/api'

declare global {
  interface Window {
    bmedit: BmeditApi
  }
}
export {}
