import { readFileSync } from "fs";

async function load(path: string) {
  readFileSync(path);
}
