import { cp, glob } from "node:fs/promises"
import { join } from "node:path"
import { fileURLToPath } from "node:url"

const src = fileURLToPath(new URL("../src/", import.meta.url))
const dist = fileURLToPath(new URL("../dist/", import.meta.url))

// tsc generates declarations for .ts files and leaves authored declarations in src.
for await (const path of glob("**/*.d.ts", { cwd: src })) {
  await cp(join(src, path), join(dist, path))
}
