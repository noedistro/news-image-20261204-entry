// news-image-20261204 entrypoint (v3 recognisable-pictogram rebuild).
// Copies the pre-rendered entry.png (rendered locally by render.py)
// into the output directory. Node standard library only.
import { copyFileSync, existsSync, mkdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const source = join(here, "entry.png");
const outDir = process.env.MAKEFUN_OUTPUT_DIR ?? "/output";
const target = join(outDir, "entry.png");

if (!existsSync(source)) {
  console.error(`entry.png not found next to main.ts: ${source}`);
  process.exit(1);
}

// Create the output directory if needed. Never delete the directory
// itself: the grader mounts /output as a volume, so removing it
// would fail with EBUSY. mkdir recursive + overwrite is enough.
mkdirSync(outDir, { recursive: true });
copyFileSync(source, target);

const bytes = readFileSync(target);
const size = statSync(target).size;
console.log(`wrote ${target} (${size} bytes)`);

// Self-check against the competition gate: PNG signature, at most
// 1 MiB (1048576 bytes), at most 1024x1024 pixels (IHDR fields).
const MAX_BYTES = 1048576;
const MAX_DIM = 1024;
const isPng =
  bytes.length >= 24 &&
  bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47;
if (!isPng) {
  console.error("gate check failed: entry.png is not a PNG");
  process.exit(1);
}
const width = bytes.readUInt32BE(16);
const height = bytes.readUInt32BE(20);
console.log(`png ${width}x${height}, ${size} bytes`);
if (size > MAX_BYTES) {
  console.error(`gate check failed: ${size} bytes exceeds ${MAX_BYTES}`);
  process.exit(1);
}
if (width > MAX_DIM || height > MAX_DIM) {
  console.error(`gate check failed: ${width}x${height} exceeds ${MAX_DIM}x${MAX_DIM}`);
  process.exit(1);
}
console.log("gate check passed: PNG within 1 MiB and 1024x1024 (v3)");
