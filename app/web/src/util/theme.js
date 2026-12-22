export const THEME_KEY = "jobpilot_theme";
export const BACKGROUND_KEY = "jobpilot_background";
export const SIDEBAR_KEY = "jobpilot_sidebar";

// Glass backgrounds, in picker order; the first is the default. Files live in
// public/backgrounds/ with a thumb-<key>.webp each; each one's file and veil are in globals.scss.
export const BACKGROUNDS = [
    { key: "night-sky", label: "Milky Way", credit: "Venti Views" },
    { key: "blue-eclipse", label: "Blue eclipse", credit: "SVG, sharp at any size" },
    { key: "aurora", label: "Aurora night", credit: "SVG, sharp at any size" },
];

const KEYS = JSON.stringify(BACKGROUNDS.map((b) => b.key));

// "flat" (original, white) or "glass" (night sky), plus the glass background and a collapsed
// sidebar (data-sidebar). Runs in <head>
// before first paint so a saved choice never flashes; until the user picks a theme, a dark OS
// setting means glass.
export const THEME_SCRIPT = `try{var d=document.documentElement,t=localStorage.getItem("${THEME_KEY}");if(t!=="flat"&&t!=="glass")t=matchMedia("(prefers-color-scheme: dark)").matches?"glass":"flat";d.dataset.theme=t;var b=localStorage.getItem("${BACKGROUND_KEY}");if(${KEYS}.indexOf(b)>=0)d.dataset.bg=b;if(localStorage.getItem("${SIDEBAR_KEY}")==="collapsed")d.dataset.sidebar="collapsed"}catch(e){document.documentElement.dataset.theme="flat"}`;
