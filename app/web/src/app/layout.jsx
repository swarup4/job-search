import "@/style/globals.scss";
import { Toaster } from "@/component/ui/toast";
import { StoreProvider } from "@/store/StoreProvider";
import { THEME_SCRIPT } from "@/util/theme";

export const metadata = {
    title: "JobPilot",
    description: "Personal agentic job-search co-pilot",
    icons: "/icon.svg",
};

export default function RootLayout({ children }) {
    return (
        // suppressHydrationWarning: THEME_SCRIPT sets data-theme on <html> before React hydrates.
        <html lang="en" suppressHydrationWarning>
            <head>
                <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
                <link rel="preconnect" href="https://fonts.googleapis.com" />
                <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
                <link
                    href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;600;700&family=Geist+Mono:wght@400;500&display=swap"
                    rel="stylesheet"
                />
            </head>
            {/* Extensions such as Grammarly add attributes to <body> before React
                hydrates, which it then reports as a mismatch. This suppresses that one
                element's own attributes; everything inside still reports normally. */}
            <body suppressHydrationWarning>
                <StoreProvider>{children}</StoreProvider>
                {/* Outside StoreProvider: toasts carry their own store and must
                    survive any screen that unmounts, including a sign-out.
                    `position` is the only knob — see PLACEMENT in toast.jsx. */}
                <Toaster position="top-right" />
            </body>
        </html>
    );
}
