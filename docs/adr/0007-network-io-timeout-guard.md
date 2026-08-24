# 0007. Non-Blocking Network I/O with Strict Timeout Guards

## Context
Windows SMB network shares (e.g. `Q:`, `Z:`) can cause OS system calls like `os.path.exists` and `os.scandir` to block synchronously for 30–60 seconds when network connections degrade.

## Decision
Isolate all network path probing and directory scanning in background threads guarded by a strict timeout (2.5 seconds per target). Expose disk availability (`Q: Online`, `Z: Degraded/Offline`) as asynchronous observables to the UI.

## Why
This guarantees immediate GUI startup time, eliminates UI thread freezes, and allows the operator to seamlessly switch to local cached copies when network shares are unreachable.
