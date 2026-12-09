const { contextBridge } = require("electron");

contextBridge.exposeInMainWorld("ecolensDesktop", {
  isDesktop: true,
  platform: process.platform,
  arch: process.arch,
});
