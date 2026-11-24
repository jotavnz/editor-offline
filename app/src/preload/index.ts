import { contextBridge, ipcRenderer } from 'electron'
import type { BmeditApi } from '../shared/api'

// Minimal typed surface: concrete functions only, never ipcRenderer or a generic channel.
const api: BmeditApi = {
  ping: () => ipcRenderer.invoke('bm:ping')
}

contextBridge.exposeInMainWorld('bmedit', api)
