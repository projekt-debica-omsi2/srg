const {contextBridge,ipcRenderer}=require('electron');
const sync=(name,arg)=>ipcRenderer.sendSync('srg-sync',name,arg),async=(name,arg)=>ipcRenderer.invoke('srg-async',name,arg);
contextBridge.exposeInMainWorld('SRGWindows',{sync,async,onEvent:callback=>ipcRenderer.on('native-event',(_e,v)=>callback(v)),onLcd:callback=>ipcRenderer.on('lcd-state',(_e,v)=>callback(v))});
