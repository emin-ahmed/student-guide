import type { Metadata } from "next";
import AdminShell from "@/components/admin/AdminShell";
import "../globals.css";

export const metadata: Metadata = { title: "Administration — student-guide" };

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" dir="ltr">
      <body className="min-h-screen bg-white text-gray-900 antialiased">
        <AdminShell>{children}</AdminShell>
      </body>
    </html>
  );
}
