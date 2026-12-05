import { PrismaClient } from "@prisma/client";

const prisma = new PrismaClient();

export async function buildReport(ids: number[]): Promise<string[]> {
  const rows: string[] = [];
  for (const id of ids) {
    const tab = await prisma.tab.findUnique({ where: { id } });
    rows.push(tab ? tab.title : "unknown");
  }
  return rows;
}
