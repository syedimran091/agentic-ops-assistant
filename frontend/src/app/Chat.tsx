"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";
import { ChatItem, useAgentSocket } from "@/lib/useAgentSocket";

type Thread = { id: string; title: string };

const SUGGESTIONS = [
  "What is the refund policy for annual plans?",
  "Customer C001 says export is broken, open a ticket P2",
  "Please issue a refund for INV-1002",
];

export const newId = () => crypto.randomUUID().replaceAll("-", "");

async function save(threadId: string, role: string, content: string) {
  await fetch(`/api/threads/${threadId}/messages`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ role, content }),
  }).catch(() => {});
}

export default function Chat({ threadId }: { threadId: string }) {
  const router = useRouter();
  const [threads, setThreads] = useState<Thread[]>([]);

  useEffect(() => {
    fetch("/api/threads")
      .then((r) => (r.ok ? r.json() : []))
      .then(setThreads)
      .catch(() => setThreads([]));
  }, [threadId]);

  return (
    <div className="flex h-dvh">
      <aside className="hidden w-64 shrink-0 border-r border-zinc-200 p-3 md:block dark:border-zinc-800">
        <button
          onClick={() => router.push(`/t/${newId()}`)}
          className="mb-3 w-full rounded-md bg-zinc-900 px-3 py-2 text-sm text-white hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900"
        >
          New conversation
        </button>
        <ul className="space-y-1 text-sm">
          {threads.map((t) => (
            <li key={t.id}>
              <Link
                href={`/t/${t.id}`}
                className={`block w-full truncate rounded px-2 py-1 hover:bg-zinc-100 dark:hover:bg-zinc-800 ${
                  t.id === threadId ? "bg-zinc-100 font-medium dark:bg-zinc-800" : ""
                }`}
              >
                {t.title}
              </Link>
            </li>
          ))}
        </ul>
      </aside>
      <ThreadView
        key={threadId}
        threadId={threadId}
        onFirstMessage={(title) => setThreads((ts) => [{ id: threadId, title }, ...ts])}
      />
    </div>
  );
}

function ThreadView({ threadId, onFirstMessage }: { threadId: string; onFirstMessage: (title: string) => void }) {
  const { items, setItems, send, decide, busy, connected } = useAgentSocket(threadId, (text) =>
    save(threadId, "assistant", text),
  );
  const [input, setInput] = useState("");
  const [approver, setApprover] = useState("finance-lead");
  const started = useRef(false);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch(`/api/threads/${threadId}/messages`)
      .then((r) => (r.ok ? r.json() : []))
      .then((ms: { role: string; content: string }[]) => {
        if (ms.length) {
          started.current = true;
          setItems(ms.map((m) => ({ kind: m.role === "user" ? "user" : "assistant", text: m.content }) as ChatItem));
        }
      })
      .catch(() => {});
  }, [threadId, setItems]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [items]);

  async function submit(text: string) {
    const t = text.trim();
    if (!t || busy) return;
    if (!started.current) {
      started.current = true;
      await fetch("/api/threads", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: threadId, title: t }),
      }).catch(() => {});
      onFirstMessage(t.slice(0, 80));
    }
    if (send(t)) {
      setInput("");
      save(threadId, "user", t);
    }
  }

  return (
    <main className="flex min-w-0 flex-1 flex-col">
      <header className="flex items-center justify-between border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <h1 className="text-sm font-semibold">Ops Assistant</h1>
        <span className={`text-xs ${connected ? "text-emerald-600" : "text-zinc-400"}`}>
          {connected ? "connected" : "connecting…"}
        </span>
      </header>

      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-6">
        {items.length === 0 && (
          <div className="mx-auto max-w-xl space-y-2 pt-16 text-center">
            <p className="text-sm text-zinc-500">Ask about policies, look up customers, or process a refund.</p>
            <div className="flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => submit(s)}
                  className="rounded-full border border-zinc-300 px-3 py-1 text-xs hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {items.map((it, i) => {
          if (it.kind === "step")
            return (
              <p key={i} className="text-center text-[11px] uppercase tracking-wide text-zinc-400">
                → {it.node}
              </p>
            );
          if (it.kind === "approval")
            return (
              <div key={i} className="mx-auto max-w-md rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm dark:border-amber-700 dark:bg-amber-950">
                <p className="font-medium">Approval needed</p>
                <p className="mt-1">
                  Refund ₹{it.data.amount.toLocaleString("en-IN")} on {it.data.invoice_id} ({it.data.customer_id}): {it.data.reason}.
                </p>
                {!it.resolved && (
                  <div className="mt-3 flex items-center gap-2">
                    <input
                      value={approver}
                      onChange={(e) => setApprover(e.target.value)}
                      className="w-36 rounded border border-zinc-300 bg-white px-2 py-1 text-xs dark:bg-zinc-900"
                      aria-label="Approver name"
                    />
                    <button onClick={() => decide(true, approver)} className="rounded bg-emerald-600 px-3 py-1 text-xs text-white">
                      Approve
                    </button>
                    <button onClick={() => decide(false, approver)} className="rounded bg-zinc-200 px-3 py-1 text-xs dark:bg-zinc-700">
                      Decline
                    </button>
                  </div>
                )}
              </div>
            );
          return (
            <div key={i} className={`flex ${it.kind === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[75%] whitespace-pre-wrap rounded-2xl px-4 py-2 text-sm ${
                  it.kind === "user" ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900" : "bg-zinc-100 dark:bg-zinc-800"
                }`}
              >
                {it.text}
              </div>
            </div>
          );
        })}
        {busy && <p className="text-xs text-zinc-400">thinking…</p>}
        <div ref={bottom} />
      </div>

      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          submit(input);
        }}
        className="flex gap-2 border-t border-zinc-200 p-3 dark:border-zinc-800"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Message the ops assistant"
          className="flex-1 rounded-md border border-zinc-300 bg-transparent px-3 py-2 text-sm outline-none focus:border-zinc-500 dark:border-zinc-700"
        />
        <button disabled={busy || !input.trim()} className="rounded-md bg-zinc-900 px-4 text-sm text-white disabled:opacity-40 dark:bg-zinc-100 dark:text-zinc-900">
          Send
        </button>
      </form>
    </main>
  );
}
