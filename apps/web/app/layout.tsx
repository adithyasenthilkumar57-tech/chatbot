import type { Metadata, Viewport } from "next";
import "./globals.css";
import { EchoProvider } from "@/hooks/EchoProvider";
import { AppShell } from "@/components/workspace/AppShell";

const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL || "https://chatbot-zvey.vercel.app";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  applicationName: "ECHO",
  title: {
    default: "ECHO — Your Intelligent AI Assistant",
    template: "%s · ECHO",
  },
  description:
    "Intelligent personal AI assistant with natural conversation, live voice interaction, memory vault, and permission-controlled computer assistance.",
  manifest: "/manifest.webmanifest",
  openGraph: {
    type: "website",
    siteName: "ECHO",
    title: "ECHO — Your Intelligent AI Assistant",
    description:
      "Living AI companion with voice interaction, multi-model intelligence, memory control, and Windows desktop integration.",
    images: [
      {
        url: "/brand/echo-logo-og.png",
        width: 1200,
        height: 630,
        alt: "ECHO — Your Intelligent AI Assistant",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "ECHO — Your Intelligent AI Assistant",
    description:
      "Living AI companion with voice interaction, multi-model intelligence, memory control, and Windows desktop integration.",
    images: ["/brand/echo-logo-og.png"],
  },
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
