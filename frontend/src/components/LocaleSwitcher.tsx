"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LOCALES, type Locale, type Messages } from "@/i18n";

export default function LocaleSwitcher({ locale, messages }: { locale: Locale; messages: Messages }) {
  const pathname = usePathname() ?? `/${locale}`;
  const rest = pathname.replace(/^\/(ar|fr)(?=\/|$)/, "");
  return (
    <nav aria-label={messages.locale.switch} className="flex gap-2 text-sm">
      {LOCALES.filter((l) => l !== locale).map((l) => (
        <Link key={l} href={`/${l}${rest}`} hrefLang={l} lang={l} className="rounded border px-2 py-1">
          {messages.locale[l]}
        </Link>
      ))}
    </nav>
  );
}
