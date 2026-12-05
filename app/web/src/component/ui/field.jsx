import { cn } from "@/util/helper";

function Field({ label, hint, error, children, className }) {
    return (
        <label className={cn("flex flex-col gap-2", className)}>
            {label ? <span className="text-[13px] font-medium">{label}</span> : null}
            {children}
            {error ? (
                <span className="text-[12px] text-risk-muted">{error}</span>
            ) : hint ? (
                <span className="text-[12px] text-muted-foreground">{hint}</span>
            ) : null}
        </label>
    );
}

function Input({ className, invalid, ...props }) {
    return (
        <input
            className={cn(
                "h-11 w-full rounded-sm border border-input bg-card px-3.5 text-[14px] outline-none transition-colors placeholder:text-muted-foreground focus:border-primary",
                invalid && "border-risk-rule focus:border-risk-solid",
                className
            )}
            {...props}
        />
    );
}

function Textarea({ className, invalid, ...props }) {
    return (
        <textarea
            className={cn(
                "min-h-[104px] w-full resize-y rounded-sm border border-input bg-card px-3.5 py-2.5 text-[14px] leading-relaxed outline-none transition-colors placeholder:text-muted-foreground focus:border-primary",
                invalid && "border-risk-rule focus:border-risk-solid",
                className
            )}
            {...props}
        />
    );
}

function Select({ className, invalid, ...props }) {
    return (
        <select
            className={cn(
                "h-11 w-full rounded-sm border border-input bg-card px-3 text-[14px] outline-none transition-colors focus:border-primary",
                invalid && "border-risk-rule focus:border-risk-solid",
                className
            )}
            {...props}
        />
    );
}

export { Field, Input, Select, Textarea };
