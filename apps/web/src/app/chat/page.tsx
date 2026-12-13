import type { Metadata } from "next";

import { ChatView } from "@/components/chat-view";

export const metadata: Metadata = { title: "Ask Saans" };

export default function ChatPage() {
  return <ChatView />;
}
