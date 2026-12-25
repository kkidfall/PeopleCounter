'use strict';
const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('counterDesktop',{
  request:(path,body)=>ipcRenderer.invoke('counter-request',path,body??null),
  onPreview(callback) {
    ipcRenderer.on('preview',(_event,packet)=>callback(packet));
  },
  drawn:(slot,run)=>ipcRenderer.send('drawn',slot,run),
  gesture:args=>ipcRenderer.send('gesture',args),
  version:()=>ipcRenderer.invoke('version'),
  github:(action,value='')=>ipcRenderer.invoke('github',action,value),
  onUpdateProgress:callback=>ipcRenderer.on('update-progress',(_event,percent)=>callback(percent)),
  update:hash=>ipcRenderer.invoke('update',hash),
  startup:value=>ipcRenderer.invoke('startup',value),
  staff:request=>ipcRenderer.invoke('staff-review',request),
  save:report=>ipcRenderer.invoke('save',report)
});
