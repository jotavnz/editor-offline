import { contextBridge, ipcRenderer } from 'electron'
import type { BmEvent, BmeditApi } from '../shared/ipc'

// Concrete functions only, each bound to ONE fixed channel. No generic invoke/send/on is ever exposed, and the Electron event
// object never reaches the page. All validation happens in the main process (src/main/controller.ts).
const call = (channel: string, params?: unknown) => ipcRenderer.invoke(channel, params) as Promise<never>

const api: BmeditApi = {
  ping: () => ipcRenderer.invoke('bm:ping'),
  engineStatus: () => call('bm:engine.status', {}),
  systemInfo: () => call('bm:system.info', {}),
  settingsGet: () => call('bm:settings.get', {}),
  settingsSet: (p) => call('bm:settings.set', p),
  workspacesList: () => call('bm:workspace.list', {}),
  workspaceOpen: (workspaceId) => call('bm:workspace.open', { workspace_id: workspaceId }),
  uiGet: () => call('bm:ui.get', {}),
  uiSet: (p) => call('bm:ui.set', p),
  stylesList: (owner) => call('bm:styles.list', owner === undefined ? {} : { owner }),
  startAutoTestClip: (p) => call('bm:job.startAuto', { source: 'test_clip', ...p }),
  cancelJob: (jobId) => call('bm:job.cancel', { job_id: jobId }),
  projectsList: () => call('bm:project.list', {}),
  projectGet: (projectId) => call('bm:project.get', { project_id: projectId }),
  reportPath: (projectId) => call('bm:report.path', { project_id: projectId }),
  exportProject: (projectId) => call('bm:project.export', { project_id: projectId, approve: true }),
  onEvent: (cb) => {
    const listener = (_e: unknown, payload: BmEvent): void => cb(payload)
    ipcRenderer.on('bm:event', listener)
    return () => {
      ipcRenderer.removeListener('bm:event', listener)
    }
  }
}

contextBridge.exposeInMainWorld('bmedit', api)
