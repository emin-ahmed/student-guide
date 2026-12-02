import { notFound } from "next/navigation";
import ChatWindow from "@/components/ChatWindow";
import { getMessages, isLocale } from "@/i18n";

export default async function ChatPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return <ChatWindow locale={locale} messages={getMessages(locale)} />;
}
