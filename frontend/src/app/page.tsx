"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { newId } from "./Chat";

// "/" just starts a fresh conversation with its own URL.
export default function Home() {
  const router = useRouter();
  useEffect(() => {
    router.replace(`/t/${newId()}`);
  }, [router]);
  return <main className="h-dvh" />;
}
