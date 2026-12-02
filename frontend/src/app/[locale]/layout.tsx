import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Noto_Naskh_Arabic, Noto_Sans } from "next/font/google";
import PrototypeBanner from "@/components/PrototypeBanner";
import LocaleSwitcher from "@/components/LocaleSwitcher";
import { LOCALES, dirOf, getMessages, isLocale } from "@/i18n";
import "../globals.css";

const naskh = Noto_Naskh_Arabic({ subsets: ["arabic"], variable: "--font-naskh", display: "swap" });
const sans = Noto_Sans({ subsets: ["latin"], variable: "--font-noto-sans", display: "swap" });

export const dynamicParams = false;

export function generateStaticParams() {
  return LOCALES.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  return { title: isLocale(locale) ? getMessages(locale).title : "student-guide" };
}

export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  const messages = getMessages(locale);

  return (
    <html lang={locale} dir={dirOf(locale)} className={`${naskh.variable} ${sans.variable}`}>
      <body className="min-h-screen bg-white text-gray-900 antialiased">
        <PrototypeBanner text={messages.banner} />
        <header className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-4">
            <span className="font-bold">{messages.title}</span>
            <nav className="flex gap-3 text-sm">
              <Link href={`/${locale}`} className="underline-offset-4 hover:underline">
                {messages.nav.chat}
              </Link>
              <Link href={`/${locale}/orientation`} className="underline-offset-4 hover:underline">
                {messages.nav.orientation}
              </Link>
            </nav>
          </div>
          <LocaleSwitcher locale={locale} messages={messages} />
        </header>
        <main className="mx-auto max-w-3xl px-4 pb-8">{children}</main>
      </body>
    </html>
  );
}
