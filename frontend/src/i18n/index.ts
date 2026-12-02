import ar from "./messages/ar.json";
import fr from "./messages/fr.json";

export const LOCALES = ["ar", "fr"] as const;
export type Locale = (typeof LOCALES)[number];
export type Messages = typeof fr;

const catalogs: Record<Locale, Messages> = { ar, fr };

export function isLocale(value: string): value is Locale {
  return (LOCALES as readonly string[]).includes(value);
}

export function getMessages(locale: Locale): Messages {
  return catalogs[locale];
}

export function dirOf(locale: Locale): "rtl" | "ltr" {
  return locale === "ar" ? "rtl" : "ltr";
}
