"use client";

import { cn } from "@/util/helper";

function Field({ label, hint, error, children, className }) {
    return (
        // Not stock shadcn. A label passes a click on its text to its first control; when
        // that is a button (a token's ×, in TokenInput) the click would delete it, so
        // it focuses the text box instead.
        <label className={cn("flex flex-col gap-2", className)} onClick={focusInsteadOfPress}>
            {label ? <span className="text-13 font-medium">{label}</span> : null}
            {children}
            {error ? (
                // role="alert" announces the error when it appears; the label already reads it on focus.
                <span role="alert" className="text-[12px] text-risk-muted">
                    {error}
                </span>
            ) : hint ? (
                <span className="text-[12px] text-muted-foreground">{hint}</span>
            ) : null}
        </label>
    );
}

function focusInsteadOfPress(event) {
    const label = event.currentTarget;
    if (label.control?.tagName !== "BUTTON" || event.target.closest("button, input, textarea, select")) return;
    event.preventDefault();
    label.querySelector("input, textarea")?.focus();
}

// Fields use .field-glass from globals.scss (inset frosted well in the glass theme, plain in
// flat) and --field-radius (3px flat, 10px glass); keep both on a shadcn re-add.
function Input({ className, invalid, ...props }) {
    return (
        <input
            className={cn(
                "h-11 w-full rounded-(--field-radius) border border-input field-glass px-3.5 text-[14px] outline-none transition placeholder:text-muted-foreground focus:border-primary",
                invalid && "field-glass--invalid border-risk-rule focus:border-risk-solid",
                className
            )}
            aria-invalid={invalid || undefined}
            {...props}
        />
    );
}

function Textarea({ className, invalid, ...props }) {
    return (
        <textarea
            className={cn(
                "min-h-[104px] w-full resize-y rounded-(--field-radius) border border-input field-glass px-3.5 py-2.5 text-[14px] leading-relaxed outline-none transition placeholder:text-muted-foreground focus:border-primary",
                invalid && "field-glass--invalid border-risk-rule focus:border-risk-solid",
                className
            )}
            aria-invalid={invalid || undefined}
            {...props}
        />
    );
}

function Select({ className, invalid, ...props }) {
    return (
        <select
            className={cn(
                "h-11 w-full rounded-(--field-radius) border border-input field-glass px-3 text-[14px] outline-none transition focus:border-primary",
                invalid && "field-glass--invalid border-risk-rule focus:border-risk-solid",
                className
            )}
            aria-invalid={invalid || undefined}
            {...props}
        />
    );
}

export { Field, Input, Select, Textarea };
