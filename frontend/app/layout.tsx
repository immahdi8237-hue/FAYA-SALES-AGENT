import type { Metadata, Viewport } from "next";
import "./globals.css";
import { ThemeProvider } from "@/components/ThemeProvider";
import { ToastProvider } from "@/components/Toast";
import { AuthProvider } from "@/lib/auth";
import { BrandingProvider } from "@/lib/branding";

export const metadata: Metadata = {
  title: "فایاتک — عامل فروش هوشمند",
  description:
    "پلتفرم فروش و سرنخ‌یابی خودکار فایاتک: کشف فرصت‌ها، تحلیل AI، امتیازدهی، تولید پیشنهاد و مذاکره به زبان فارسی.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f1f5f9" },
    { media: "(prefers-color-scheme: dark)", color: "#0b1220" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <head>
        {/* فونت وزیرمتن از CDN — در زمان ساخت به شبکه نیاز ندارد */}
        <link rel="preconnect" href="https://cdn.jsdelivr.net" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://cdn.jsdelivr.net/gh/rastikerdar/vazirmatn@v33.003/Vazirmatn-font-face.css"
        />
      </head>
      <body>
        <ThemeProvider>
          <ToastProvider>
            <BrandingProvider>
              <AuthProvider>{children}</AuthProvider>
            </BrandingProvider>
          </ToastProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
