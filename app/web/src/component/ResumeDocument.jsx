"use client";

import { useLayoutEffect, useRef, useState } from "react";

import { ResumeIcon } from "@/component/ResumeIcon";
import { cn } from "@/util/helper";

/** US Letter, 8.5in. Everything inside is laid out against this, never against the
 *  column it happens to be sitting in. */
const PAGE_WIDTH = 816;

/**
 * The resume as a page, not as source.
 *
 * It depicts the printed page of `templates/resume.tex`, so its look is `.resume-page` in
 * `globals.scss`: that file's own colours and point sizes, the same in both app themes.
 * Change one with the other.
 *
 * The page is a FIXED width and deliberately not responsive: a resume is printed at
 * one size, and reflowing it into a narrow column would show a layout that does not
 * exist in the document being approved. A narrow column shrinks the whole page
 * instead — see `FitToWidth` — so the proportions are always the real ones.
 */
export function ResumeDocument({ blocks, className }) {
    return (
        <div className={cn("bg-well px-6 py-8", className)}>
            <FitToWidth>
                <article className="resume-page shadow-card">
                    {group(blocks).map((block, i) => (
                        <Block key={i} block={block} />
                    ))}
                </article>
            </FitToWidth>
        </div>
    );
}

/**
 * Scales a fixed-width page down until it fits the space available, and never up —
 * past full size there is nothing to gain, so a wide column just centres the page.
 *
 * A transform does not change layout size, so the scaled page would still reserve its
 * full 816px of width and height. The measured height is put back on the wrapper to
 * close that gap.
 */
function FitToWidth({ children }) {
    const holder = useRef(null);
    const page = useRef(null);
    const [fit, setFit] = useState({ scale: 1, height: undefined });

    // Layout effect, not effect: measuring after paint would show one frame of the
    // page at full width before it shrinks.
    useLayoutEffect(() => {
        const holderEl = holder.current;
        const pageEl = page.current;
        if (!holderEl || !pageEl) return undefined;

        const measure = () => {
            const available = holderEl.clientWidth;
            if (!available) return;

            const scale = Math.min(1, available / PAGE_WIDTH);
            const height = pageEl.offsetHeight * scale;

            // Same numbers, same object — otherwise writing the height back onto the
            // wrapper re-triggers the observer that just measured it.
            setFit((was) =>
                Math.abs(was.scale - scale) < 0.001 && Math.abs((was.height ?? 0) - height) < 0.5
                    ? was
                    : { scale, height }
            );
        };

        measure();

        // The page is observed too: its height changes with the content, and the
        // wrapper has to follow it.
        const observer = new ResizeObserver(measure);
        observer.observe(holderEl);
        observer.observe(pageEl);
        return () => observer.disconnect();
    }, []);

    return (
        <div ref={holder} className="overflow-hidden" style={{ height: fit.height }}>
            <div
                ref={page}
                className="mx-auto w-[816px] origin-top-left"
                style={{ transform: `scale(${fit.scale})` }}
            >
                {children}
            </div>
        </div>
    );
}

const TABLE_ROWS = ["skill", "skillRow", "cert"];

/** Consecutive skill and cert rows render as one table, so group them first. */
function group(blocks) {
    const out = [];
    for (const block of blocks) {
        const last = out[out.length - 1];
        if (TABLE_ROWS.includes(block.kind) && last?.kind === `${block.kind}s`) {
            last.rows.push(block);
        } else if (TABLE_ROWS.includes(block.kind)) {
            out.push({ kind: `${block.kind}s`, rows: [block] });
        } else {
            out.push(block);
        }
    }
    return out;
}

function Bullets({ items }) {
    if (!items.length) return null;
    return (
        <ul className="resume-page__bullets">
            {items.map((item, i) => (
                <li key={i}>{item}</li>
            ))}
        </ul>
    );
}

/** `Title | Company` on the left, the muted text on the right. */
function Row({ as: Title, title, detail, right }) {
    return (
        <div className="resume-page__row">
            <Title className="resume-page__title">{title}</Title>
            {detail ? <span className="resume-page__detail">{detail}</span> : null}
            <span className="resume-page__right">{right}</span>
        </div>
    );
}

function Block({ block }) {
    switch (block.kind) {
        case "name":
            return <h1 className="resume-page__name">{block.text}</h1>;

        case "headerLine":
            return <p className="resume-page__headline">{block.text}</p>;

        case "contact":
            return (
                <ul className="resume-page__contact">
                    {block.entries.map(({ icon, text, href }) => (
                        <li key={text}>
                            <ResumeIcon name={icon} />
                            {href ? (
                                <a href={href} target="_blank" rel="noreferrer">
                                    {text}
                                </a>
                            ) : (
                                text
                            )}
                        </li>
                    ))}
                </ul>
            );

        case "section":
            return (
                <h2 className="resume-page__section">
                    <ResumeIcon name={block.icon} />
                    {block.text}
                </h2>
            );

        case "paragraph":
            return <p className="resume-page__paragraph">{block.text}</p>;

        case "skills":
            return (
                <div className="resume-page__skills">
                    {block.rows.map((row, i) => (
                        <div key={i}>
                            {row.cells.map((cell, j) => (
                                <span key={j}>{cell}</span>
                            ))}
                        </div>
                    ))}
                </div>
            );

        case "skillRows":
            return (
                <dl className="resume-page__skill-rows">
                    {block.rows.map((row) => (
                        <div key={row.name}>
                            <dt>{row.name}</dt>
                            <dd>{row.skills}</dd>
                        </div>
                    ))}
                </dl>
            );

        case "pills":
            return <p className="resume-page__paragraph">{block.items.join(", ")}</p>;

        case "job":
            return (
                <section className="resume-page__job">
                    <Row
                        as="h3"
                        title={block.title}
                        detail={block.company}
                        right={[block.dates, block.location].filter(Boolean).join(" · ")}
                    />
                    <Bullets items={block.bullets} />
                    {block.projects.map((project) => (
                        <div key={project.name}>
                            <h4 className="resume-page__project">{project.name}</h4>
                            <Bullets items={project.bullets} />
                        </div>
                    ))}
                </section>
            );

        case "degree":
            return (
                <section className="resume-page__degree">
                    <Row as="h3" title={block.degree} right={block.dates} />
                    <p className="resume-page__muted">
                        {[block.institution, block.location].filter(Boolean).join(", ")}
                    </p>
                </section>
            );

        case "certs":
            return (
                <div className="resume-page__certs">
                    {block.rows.map((row) => (
                        <Row key={row.name} as="h3" title={row.name} detail={row.issuer} right={row.year} />
                    ))}
                </div>
            );

        default:
            return null;
    }
}
