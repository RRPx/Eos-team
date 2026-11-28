import type { Metadata } from "next";
import Providers from "./providers";

import "./globals.css";
import "./team-os.css";
import "./scorecard.css";
import "./issues.css";
import "./todos.css";

export const metadata: Metadata = {
  title: "Team OS | Performance Dashboard",
  description: "Team scorecards, issues, priorities, and Level 10 meetings.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
