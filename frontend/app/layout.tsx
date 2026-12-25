import type { Metadata } from "next";
import { Fraunces, Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-sans" });
const fraunces = Fraunces({ subsets: ["latin"], variable: "--font-display" });

export const metadata: Metadata = {
  title: "Omilo — Ask Milo to order your dinner",
  description:
    "Order food from any AI assistant over MCP, with diet and allergen guardrails enforced in code.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <head>
        {["biryani","chinese","punjabi","south-indian","street-food","italian","butter-naan","hakka-noodles","paneer-tikka","dal-makhani","masala-dosa","chole-bhature"].map((n) => (
          <link key={n} rel="preload" as="image" href={`/food/${n}.jpg`} />
        ))}
      </head>
      <body className={`${inter.variable} ${fraunces.variable}`}>{children}</body>
    </html>
  );
}
