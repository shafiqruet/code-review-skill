import { PrismaClient } from "@prisma/client";

const prisma = new PrismaClient();

export async function buildReport(ids: number[]): Promise<string[]> {
  const rows: string[] = [];
  for (const id of ids) {
    rows.push(`tab ${id}`);
  }
  return rows;
}
