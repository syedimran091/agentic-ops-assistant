import { Suspense } from "react";
import Chat from "../../Chat";

async function Thread({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Chat threadId={id} />;
}

// The thread id is only known per request, so it streams in under Suspense.
export default function ThreadPage({ params }: PageProps<"/t/[id]">) {
  return (
    <Suspense fallback={<main className="h-dvh" />}>
      <Thread params={params} />
    </Suspense>
  );
}
