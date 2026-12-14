"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export type Approval = { invoice_id: string; amount: number; customer_id: string; reason: string };
export type ChatItem =
  | { kind: "user" | "assistant"; text: string }
  | { kind: "step"; node: string }
  | { kind: "approval"; data: Approval; resolved?: boolean };

type ServerEvent =
  | { type: "step"; node: string }
  | { type: "message"; text: string }
  | { type: "approval_required"; data: Approval }
  | { type: "done" };

const WS_BASE = process.env.NEXT_PUBLIC_AGENT_WS_URL ?? "ws://localhost:8000";

/** One WebSocket per thread. Streams graph steps, messages and approval requests. */
export function useAgentSocket(threadId: string, onAssistantMessage?: (text: string) => void) {
  const ws = useRef<WebSocket | null>(null);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [connected, setConnected] = useState(false);
  const onMsg = useRef(onAssistantMessage);
  useEffect(() => {
    onMsg.current = onAssistantMessage;
  });

  useEffect(() => {
    const sock = new WebSocket(`${WS_BASE}/ws/${threadId}`);
    ws.current = sock;
    sock.onopen = () => setConnected(true);
    sock.onclose = () => setConnected(false);
    sock.onmessage = (e) => {
      const ev = JSON.parse(e.data) as ServerEvent;
      if (ev.type === "done") return setBusy(false);
      if (ev.type === "step") return setItems((xs) => [...xs, { kind: "step", node: ev.node }]);
      if (ev.type === "approval_required") return setItems((xs) => [...xs, { kind: "approval", data: ev.data }]);
      if (ev.type === "message") {
        onMsg.current?.(ev.text);
        setItems((xs) => [...xs, { kind: "assistant", text: ev.text }]);
      }
    };
    return () => sock.close();
  }, [threadId]);

  const send = useCallback((text: string) => {
    if (!ws.current || ws.current.readyState !== WebSocket.OPEN) return false;
    setItems((xs) => [...xs, { kind: "user", text }]);
    setBusy(true);
    ws.current.send(JSON.stringify({ type: "message", text }));
    return true;
  }, []);

  const decide = useCallback((approved: boolean, approver: string) => {
    setItems((xs) => xs.map((x) => (x.kind === "approval" && !x.resolved ? { ...x, resolved: true } : x)));
    setBusy(true);
    ws.current?.send(JSON.stringify({ type: "approve", approved, approver }));
  }, []);

  return { items, setItems, send, decide, busy, connected };
}
