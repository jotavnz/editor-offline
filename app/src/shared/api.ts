// Contract between the preload (window.bmedit) and the renderer. Only what exists today.
export interface PingResult {
  pong: true
  appVersion: string
}

export interface BmeditApi {
  ping: () => Promise<PingResult>
}
