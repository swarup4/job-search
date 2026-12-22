import { cn } from "@/util/helper";

/** Frosted glass: translucent white, blurred backdrop, hairline white rule, 12px. */
function Panel({ className, hover = false, ...props }) {
    return (
        <div
            className={cn(
                "panel",
                hover && "transition-shadow hover:shadow-raise",
                className
            )}
            {...props}
        />
    );
}

function PanelHeader({ className, ...props }) {
    return (
        <div
            className={cn("flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-border px-5 py-4", className)}
            {...props}
        />
    );
}

function PanelTitle({ className, ...props }) {
    return <h2 className={cn("widget-title", className)} {...props} />;
}

function PanelBody({ className, ...props }) {
    return <div className={cn("px-5 py-4", className)} {...props} />;
}

export { Panel, PanelHeader, PanelTitle, PanelBody };
