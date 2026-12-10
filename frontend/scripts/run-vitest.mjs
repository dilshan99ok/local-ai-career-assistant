import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";

process.env.LOCALAPPDATA = process.env.AIJA_VITEST_DATA_DIR || path.join(os.tmpdir(), "AI Job Assistant v2", "vitest-data");
const result = spawnSync(process.execPath, ["node_modules/vitest/vitest.mjs", "run", "--configLoader", "runner"], { stdio: "inherit", env: process.env });
process.exit(result.status ?? 1);
