import type { Metadata } from "next";
import "./globals.css";
import { EchoProvider } from "@/hooks/EchoProvider";
import { AppShell } from "@/components/workspace/AppShell";

export const metadata: Metadata = {
  title: "ECHO — AI Companion Workspace",
  description: "Personal AI workspace with animated companion, voice interface, memory vault, and local computer control.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="light" suppressHydrationWarning className="h-full antialiased">
      <body suppressHydrationWarning className="min-h-full flex flex-col">
        <EchoProvider>
          <AppShell>{children}</AppShell>
        </EchoProvider>
      </body>
    </html>
  );
}
