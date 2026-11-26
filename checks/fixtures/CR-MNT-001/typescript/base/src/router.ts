export function route(kind: string): number {
  if (kind === "tab") {
    return 1;
  }
  return 0;
}
