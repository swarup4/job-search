import { cva } from "class-variance-authority";
import { cn } from "@/util/helper";

const buttonVariants = cva(
    "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-(--button-radius) text-[14px] font-medium transition-all outline-none disabled:pointer-events-none disabled:opacity-45 focus-visible:ring-[3px] focus-visible:ring-ring/35 [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4",
    {
        variants: {
            // Not stock shadcn: the glossy/glass surfaces come from .btn-gloss / .btn-glass in
            // globals.scss, and the radius and default colours from the --button-* tokens.
            // Keep them on a shadcn re-add.
            variant: {
                default: "btn-gloss text-button-foreground",
                outline: "btn-glass text-foreground hover:border-primary hover:text-primary",
                soft: "btn-glass btn-glass--tint text-accent-foreground hover:border-primary",
                ghost: "text-muted-foreground hover:bg-secondary hover:text-foreground",
                attention: "btn-gloss btn-gloss--attention text-primary-foreground",
                success: "btn-gloss btn-gloss--success text-button-foreground",
                attentionQuiet: "border border-attention-rule bg-card text-attention-ink hover:bg-attention",
                link: "text-primary underline-offset-4 hover:underline",
            },
            size: {
                default: "h-10 px-5",
                sm: "h-9 gap-1.5 px-4 text-13",
                lg: "h-12 px-7 text-[15px]",
                icon: "size-10 rounded-md",
            },
        },
        defaultVariants: { variant: "default", size: "default" },
    }
);

function Button({ className, variant, size, ...props }) {
    return <button className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}

export { Button, buttonVariants };
