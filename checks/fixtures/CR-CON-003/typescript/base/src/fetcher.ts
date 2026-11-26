import { readFile } from "fs/promises";

async function load(path: string) {
  await readFile(path);
}
