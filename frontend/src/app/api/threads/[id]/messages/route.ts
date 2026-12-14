import { connection, NextRequest } from "next/server";
import { prisma } from "@/lib/prisma";

type Ctx = { params: Promise<{ id: string }> };
const ROLES = new Set(["user", "assistant", "system"]);

export async function GET(_req: NextRequest, { params }: Ctx) {
  await connection();
  const { id } = await params;
  const messages = await prisma.message.findMany({
    where: { threadId: id },
    orderBy: { createdAt: "asc" },
    select: { id: true, role: true, content: true, createdAt: true },
  });
  return Response.json(messages);
}

export async function POST(req: NextRequest, { params }: Ctx) {
  const { id } = await params;
  const { role, content } = (await req.json()) as { role?: string; content?: string };
  if (!role || !ROLES.has(role) || !content) {
    return Response.json({ error: "role (user|assistant|system) and content are required" }, { status: 400 });
  }
  const [message] = await prisma.$transaction([
    prisma.message.create({ data: { threadId: id, role, content } }),
    prisma.thread.update({ where: { id }, data: { updatedAt: new Date() } }),
  ]);
  return Response.json(message, { status: 201 });
}
