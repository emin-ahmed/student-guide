import { notFound } from "next/navigation";
import { getMessages, isLocale } from "@/i18n";
import OrientationForm from "@/components/OrientationForm";

export default async function OrientationPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return <OrientationForm locale={locale} messages={getMessages(locale)} />;
}
