import { contextBridge, ipcRenderer, webUtils } from 'electron'
import type { BmEvent, BmeditApi } from '../shared/ipc'

// Concrete functions only, each bound to ONE fixed channel. No generic invoke/send/on is ever exposed, and the Electron event
// object never reaches the page. All validation happens in the main process (src/main/controller.ts).
const call = (channel: string, params?: unknown) => ipcRenderer.invoke(channel, params) as Promise<never>

const api: BmeditApi = {
  ping: () => ipcRenderer.invoke('bm:ping'),
  engineStatus: () => call('bm:engine.status', {}),
  systemInfo: () => call('bm:system.info', {}),
  perfTable: (mode) => call('bm:perf.table', { mode }),
  settingsGet: () => call('bm:settings.get', {}),
  settingsSet: (p) => call('bm:settings.set', p),
  workspacesList: () => call('bm:workspace.list', {}),
  workspaceOpen: (workspaceId) => call('bm:workspace.open', { workspace_id: workspaceId }),
  workspacePickRoot: (kind) => call('bm:workspace.pickRoot', { kind }),
  workspaceAdd: (p) => call('bm:workspace.add', p),
  workspaceRename: (workspaceId, label) => call('bm:workspace.rename', { workspace_id: workspaceId, label }),
  workspaceRemove: (workspaceId) => call('bm:workspace.remove', { workspace_id: workspaceId }),
  uiGet: () => call('bm:ui.get', {}),
  uiSet: (p) => call('bm:ui.set', p),
  stylesList: (owner) => call('bm:styles.list', owner === undefined ? {} : { owner }),
  startAutoTestClip: (p) => call('bm:job.startAuto', { source: 'test_clip', ...p }),
  pickClips: () => call('bm:clips.pick', {}),
  // The path of a dropped File exists only here (isolated world): it goes straight to main, and the page gets clip ids back.
  dropClips: (files) => {
    const list = Array.from(files ?? []).slice(0, 20)
    const paths: string[] = []
    let unreadable = 0
    for (const f of list) {
      let p = ''
      try {
        p = webUtils.getPathForFile(f)
      } catch {
        p = ''
      }
      if (p) paths.push(p)
      else unreadable++
    }
    return call('bm:clips.drop', { paths, unreadable })
  },
  forgetClip: (clipId) => call('bm:clips.forget', { clip_id: clipId }),
  startAuto: (p) => call('bm:job.startAuto', p),
  decideProposals: (projectId, decisions) => call('bm:project.decide', { project_id: projectId, decisions }),
  rerenderProject: (projectId) => call('bm:project.rerender', { project_id: projectId }),
  projectProxy: (projectId) => call('bm:project.proxy', { project_id: projectId }),
  chooseHook: (projectId, choice) => call('bm:project.hook', { project_id: projectId, choice }),
  cancelJob: (jobId) => call('bm:job.cancel', { job_id: jobId }),
  projectsList: () => call('bm:project.list', {}),
  projectGet: (projectId) => call('bm:project.get', { project_id: projectId }),
  reportPath: (projectId) => call('bm:report.path', { project_id: projectId }),
  exportProject: (projectId, options) => call('bm:project.export', { ...options, project_id: projectId }),
  styleFromReference: (p) => call('bm:style.fromReference', p),
  styleSaveDraft: (p) => call('bm:style.saveDraft', p),
  projectExact: (projectId, start, duration) => call('bm:project.exact', duration === undefined ? { project_id: projectId, start } : { project_id: projectId, start, duration }),
  editGet: (projectId) => call('bm:edit.get', { project_id: projectId }),
  editApply: (projectId, baseRev, ops) => call('bm:edit.apply', { project_id: projectId, base_rev: baseRev, ops }),
  editUndo: (projectId) => call('bm:edit.undo', { project_id: projectId }),
  editRedo: (projectId) => call('bm:edit.redo', { project_id: projectId }),
  onEvent: (cb) => {
    const listener = (_e: unknown, payload: BmEvent): void => cb(payload)
    ipcRenderer.on('bm:event', listener)
    return () => {
      ipcRenderer.removeListener('bm:event', listener)
    }
  }
}

contextBridge.exposeInMainWorld('bmedit', api)
