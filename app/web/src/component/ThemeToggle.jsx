"use client";

import { useEffect, useState } from "react";
import { Check, Image as ImageIcon, Layers, Square } from "lucide-react";
import { cn } from "@/util/helper";
import { BACKGROUNDS, BACKGROUND_KEY, THEME_KEY } from "@/util/theme";

const THEMES = [
    ["flat", "Flat", Square],
    ["glass", "Glass", Layers],
];

function save(key, value) {
    try {
        localStorage.setItem(key, value);
    } catch {
        // Private mode refuses storage: the switch still applies for this visit.
    }
}

/** Flat | Glass switch, plus a background picker while Glass is on; both choices persist. */
export function ThemeToggle() {
    // null until mounted: the inline script in layout.jsx has already set both, and only the
    // client can read them, so the server render marks nothing.
    const [theme, setTheme] = useState(null);
    const [background, setBackground] = useState(null);
    useEffect(() => {
        const root = document.documentElement;
        setTheme(root.dataset.theme ?? "flat");
        setBackground(root.dataset.bg ?? BACKGROUNDS[0].key);
    }, []);

    function chooseTheme(next) {
        document.documentElement.dataset.theme = next;
        save(THEME_KEY, next);
        setTheme(next);
    }

    function chooseBackground(next) {
        document.documentElement.dataset.bg = next;
        save(BACKGROUND_KEY, next);
        setBackground(next);
    }

    return (
        <div className="flex shrink-0 items-center gap-1 rounded-pill bg-secondary p-1">
            <div role="radiogroup" aria-label="Design" className="flex items-center gap-1">
                {THEMES.map(([key, label, Icon]) => (
                    <button
                        key={key}
                        type="button"
                        role="radio"
                        aria-checked={theme === key}
                        onClick={() => chooseTheme(key)}
                        className={cn(
                            "flex h-8 items-center gap-1.5 rounded-pill px-3 text-[13px] font-medium transition-colors focus-visible:ring-2 focus-visible:ring-ring/40 focus-visible:outline-none",
                            theme === key ? "bg-card text-primary shadow-soft" : "text-muted-foreground hover:text-foreground"
                        )}
                    >
                        <Icon className="size-[14px]" />
                        {label}
                    </button>
                ))}
            </div>

            {theme === "glass" ? (
                <>
                    {/* Native popover: Escape and a click outside close it, no listeners needed. */}
                    <button
                        type="button"
                        popoverTarget="background-picker"
                        aria-label="Choose background"
                        title="Choose background"
                        className="grid size-8 place-items-center rounded-pill text-muted-foreground transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40 focus-visible:outline-none"
                    >
                        <ImageIcon className="size-[15px]" />
                    </button>
                    <div
                        id="background-picker"
                        popover="auto"
                        className="fixed inset-auto top-[76px] right-6 m-0 w-[296px] rounded-lg border border-border bg-card p-3 text-foreground shadow-raise"
                    >
                        <p className="mb-2.5 text-[13px] font-medium">Background</p>
                        <div role="radiogroup" aria-label="Background" className="grid grid-cols-2 gap-2.5">
                            {BACKGROUNDS.map(({ key, label, credit }) => (
                                <button
                                    key={key}
                                    type="button"
                                    role="radio"
                                    aria-checked={background === key}
                                    onClick={() => chooseBackground(key)}
                                    className={cn(
                                        "group relative overflow-hidden rounded-md border-2 text-left transition focus-visible:ring-2 focus-visible:ring-ring/40 focus-visible:outline-none",
                                        background === key ? "border-primary" : "border-transparent hover:border-border"
                                    )}
                                >
                                    <img src={`/backgrounds/thumb-${key}.webp`} alt="" className="block aspect-[8/5] w-full object-cover" />
                                    <span className="block px-2 py-1.5">
                                        <span className="block text-[12px] font-medium">{label}</span>
                                        <span className="block text-[12px] text-muted-foreground">{credit}</span>
                                    </span>
                                    {background === key ? (
                                        <Check className="absolute top-1.5 right-1.5 size-5 rounded-full bg-primary p-0.5 text-primary-foreground" />
                                    ) : null}
                                </button>
                            ))}
                        </div>
                    </div>
                </>
            ) : null}
        </div>
    );
}
