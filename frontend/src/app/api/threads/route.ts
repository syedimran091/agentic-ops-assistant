import { connection, NextRequest } from "next/server";
import { prisma } from "@/lib/prisma";

export async function GET() {
  await connection(); // always read fresh from the DB, never prerender
  const threads = await prisma.thread.findMany({
    orderBy: { updatedAt: "desc" },
    take: 50,
    select: { id: true, title: true, updatedAt: true },
  });
  return Response.json(threads);
}

export async function POST(req: NextRequest) {
  const { id, title } = (await req.json()) as { id?: string; title?: string };
  if (!id || !title) return Response.json({ error: "id and title are required" }, { status: 400 });
  const thread = await prisma.thread.upsert({
    where: { id },
    create: { id, title: title.slice(0, 80) },
    update: {},
  });
  return Response.json(thread, { status: 201 });
}
