const { spawn } = require("child_process");
const path = require("path");
const electronPath = require("electron");

const env = { ...process.env };
// Unset ELECTRON_RUN_AS_NODE in case npm start is invoked from an Electron-based IDE terminal.
delete env.ELECTRON_RUN_AS_NODE;

const child = spawn(electronPath, [__dirname, ...process.argv.slice(2)], {
  cwd: path.resolve(__dirname),
  env,
  stdio: "inherit",
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
    return;
  }
  process.exit(code ?? 0);
});
