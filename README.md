# kalshi

This repo is now organized like the start of a monorepo.

- `mentions/`: the Python mentions-market engine, its data, tests, examples, and docs
- `dashboard/`: the Kalshi dashboard tool built with Tauri, Rust, React, and Vite
- `college_basketball/`: independent basketball data, pregame models, and live simulation

For the mentions engine, start with [`mentions/README.md`](mentions/README.md).

For the dashboard app, see [`dashboard/README.md`](dashboard/README.md).

For basketball, start with [`college_basketball/CURRENT_STATUS.md`](college_basketball/CURRENT_STATUS.md) and the [current model defaults](college_basketball/modeling/defaults/README.md).

Local secrets such as `.env` and `default.txt` remain at the repo root.
