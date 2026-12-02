import { notFound } from "next/navigation";
import { getMessages, isLocale } from "@/i18n";

// Placeholder: the orientation form is built in Task 11.
export default async function OrientationPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return <h1 className="text-xl font-bold">{getMessages(locale).nav.orientation}</h1>;
}
