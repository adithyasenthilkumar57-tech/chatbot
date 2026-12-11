import type { Metadata, Viewport } from "next";
import "./globals.css";
import { EchoProvider } from "@/hooks/EchoProvider";
import { AppShell } from "@/components/workspace/AppShell";

export const metadata: Metadata = {
  title: "ECHO — Personal AI Operating Assistant",
  description:
    "Intelligent personal AI assistant with natural conversation, live voice interaction, memory vault, and permission-controlled computer assistance.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#0a0b0e",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning className="h-full antialiased">
      <body suppressHydrationWarning className="min-h-full flex flex-col bg-[var(--echo-bg)] text-[var(--echo-fg)]">
        <EchoProvider>
          <AppShell>{children}</AppShell>
        </EchoProvider>
      </body>
    </html>
  );
}
