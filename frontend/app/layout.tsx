import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Hackathon Radar",
  description: "Find upcoming hackathons and tech events.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="light-default">
      <body className="font-sans">{children}</body>
    </html>
  );
}
