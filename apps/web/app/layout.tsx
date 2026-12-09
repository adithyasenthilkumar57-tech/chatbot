import type { Metadata } from "next";
import "./globals.css";
import { EchoProvider } from "@/hooks/EchoProvider";
import { AppShell } from "@/components/workspace/AppShell";

export const metadata: Metadata = {
  title: "ECHO — Living AI Companion",
  description: "Your AI. Always Around.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="dark" className="h-full antialiased">
      <body className="min-h-full flex flex-col">
        <EchoProvider>
          <AppShell>{children}</AppShell>
        </EchoProvider>
      </body>
    </html>
  );
}
