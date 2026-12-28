"use client";

import { useState } from "react";
import { AlertTriangle, Check, FlaskConical, RefreshCw, ScanSearch } from "lucide-react";

import { Button } from "@/component/ui/button";
import { Dialog, DialogBody, DialogFooter } from "@/component/ui/dialog";
import { Field, Input, Select } from "@/component/ui/field";
import { createCareerSource, detectCompany, testBoard, updateCareerSource } from "@/services";
import { PLATFORMS, sameBoard } from "@/util/company";
import { cn } from "@/util/helper";

const SETTING_LABEL = {
    tenant: "Tenant",
    wd: "Server (wd…)",
    site: "Site",
    host: "Host",
    board: "Board",
    company: "Company number",
};

/**
 * Add a company, or edit one. Its careers address is enough for most: Find platform fills
 * in the rest, which stays editable. The name is fixed once added, because it is part of
 * what recognises a job already stored. Render it only while open, so it starts clean.
 */
export function CompanyDialog({ source, sources, onClose, onSaved }) {
    const [name, setName] = useState(source?.name ?? "");
    const [address, setAddress] = useState(source?.careersUrl ?? "");
    const [mode, setMode] = useState(source?.mode ?? "scrape");
    const [platform, setPlatform] = useState(source?.platform ?? "");
    const [config, setConfig] = useState(source?.config ?? {});
    const [found, setFound] = useState(null);
    const [tested, setTested] = useState(null);
    const [busy, setBusy] = useState(null);
    const [error, setError] = useState(null);

    const scraped = mode === "scrape";
    const keys = scraped ? (PLATFORMS[platform]?.keys ?? []) : [];
    const settings = Object.fromEntries(keys.map((key) => [key, (config[key] ?? "").trim()]));
    const readable = keys.length > 0 && keys.every((key) => settings[key]);
    const ready = name.trim() && address.trim() && (!scraped || readable);
    // A result belongs to the settings it was read with, so editing one hides it.
    const board = JSON.stringify([platform, settings]);
    const twin = ready && scraped ? sameBoard(sources, { platform, config: settings }, source?.id) : null;

    async function find() {
        if (!address.trim() || busy) return;
        setBusy("find");
        setError(null);
        setFound(null);
        try {
            const result = await detectCompany(address.trim());
            setFound(result);
            setAddress(result.careersUrl);
            if (result.blocked) setMode("capture_only");
            else if (result.platform) {
                setMode("scrape");
                setPlatform(result.platform);
                setConfig(result.config);
            }
        } catch (failure) {
            setError(failure.message);
        } finally {
            setBusy(null);
        }
    }

    async function test() {
        setBusy("test");
        setError(null);
        setTested(null);
        try {
            setTested({ board, result: await testBoard(platform, settings) });
        } catch (failure) {
            setError(failure.message);
        } finally {
            setBusy(null);
        }
    }

    async function save(event) {
        event.preventDefault();
        if (!ready || busy) return;
        setBusy("save");
        setError(null);
        const values = {
            careersUrl: address.trim(),
            mode,
            ...(scraped ? { platform, config: settings } : {}),
        };
        try {
            if (source) await updateCareerSource(source.id, values);
            else await createCareerSource({ name: name.trim(), ...values });
            onSaved(name.trim());
        } catch (failure) {
            setError(failure.message);
            setBusy(null);
        }
    }

    return (
        <Dialog
            open
            onClose={onClose}
            title={source ? `Edit ${source.name}` : "Add a company"}
            description={source ? undefined : "Paste its careers page, or better, the page that lists its jobs."}
        >
            <form onSubmit={save}>
                <DialogBody className="flex flex-col gap-4">
                    <div className="flex items-end gap-3">
                        <Field label="Careers address" className="min-w-0 grow">
                            <Input
                                autoFocus={!source}
                                placeholder="https://acme.com/careers"
                                maxLength={2000}
                                value={address}
                                disabled={busy === "find"}
                                onChange={(event) => setAddress(event.target.value)}
                                onKeyDown={(event) => {
                                    // Enter here means "look it up", not "save a half-filled form".
                                    if (event.key !== "Enter") return;
                                    event.preventDefault();
                                    find();
                                }}
                            />
                        </Field>
                        <Button type="button" variant="outline" onClick={find} disabled={!address.trim() || busy !== null}>
                            {busy === "find" ? <RefreshCw className="animate-spin" /> : <ScanSearch />}
                            {busy === "find" ? "Looking…" : "Find platform"}
                        </Button>
                    </div>

                    {found ? <Found found={found} /> : null}

                    <Field label="Name" hint={source ? "Fixed: stored jobs are recognised by it." : undefined}>
                        <Input
                            maxLength={120}
                            placeholder="Acme"
                            value={name}
                            disabled={Boolean(source)}
                            onChange={(event) => setName(event.target.value)}
                        />
                    </Field>

                    <div className="grid grid-cols-2 gap-4">
                        <Field label="How its jobs come in">
                            <Select value={mode} onChange={(event) => setMode(event.target.value)}>
                                <option value="scrape">Discovery reads them</option>
                                <option value="capture_only">Capture only</option>
                            </Select>
                        </Field>
                        {scraped ? (
                            <Field label="Platform">
                                <Select value={platform} onChange={(event) => setPlatform(event.target.value)}>
                                    <option value="" disabled>
                                        Choose…
                                    </option>
                                    {Object.entries(PLATFORMS).map(([key, { label }]) => (
                                        <option key={key} value={key}>
                                            {label}
                                        </option>
                                    ))}
                                </Select>
                            </Field>
                        ) : null}
                    </div>

                    {scraped ? (
                        keys.length ? (
                            <div className={cn("grid gap-4", keys.length === 3 ? "grid-cols-3" : "grid-cols-2")}>
                                {keys.map((key) => (
                                    <Field key={key} label={SETTING_LABEL[key]}>
                                        <Input
                                            value={config[key] ?? ""}
                                            onChange={(event) =>
                                                setConfig((current) => ({ ...current, [key]: event.target.value }))
                                            }
                                        />
                                    </Field>
                                ))}
                            </div>
                        ) : null
                    ) : (
                        <p className="text-[12.5px] leading-relaxed text-muted-foreground">
                            Never scraped. Open its jobs yourself and press Capture in the extension.
                        </p>
                    )}

                    {scraped && keys.length ? (
                        <div className="flex flex-col items-start gap-3">
                            <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={test}
                                disabled={!readable || busy !== null}
                            >
                                {busy === "test" ? <RefreshCw className="animate-spin" /> : <FlaskConical />}
                                {busy === "test" ? "Reading the board…" : "Test"}
                            </Button>
                            {tested?.board === board ? <Tested result={tested.result} /> : null}
                        </div>
                    ) : null}

                    {twin ? (
                        <Note tone="attention">
                            {twin.name} already reads this board, so the same jobs could be stored under both names.
                        </Note>
                    ) : null}
                    {error ? (
                        <p role="alert" className="text-[12.5px] text-risk-ink">
                            {error}
                        </p>
                    ) : null}
                </DialogBody>
                <DialogFooter>
                    <Button type="button" variant="ghost" onClick={onClose}>
                        Cancel
                    </Button>
                    <Button type="submit" disabled={!ready || busy !== null}>
                        {busy === "save" ? "Saving…" : source ? "Save changes" : "Add company"}
                    </Button>
                </DialogFooter>
            </form>
        </Dialog>
    );
}

function Found({ found }) {
    if (found.reason) return <Note tone="attention">{found.reason}</Note>;
    return (
        <Note>
            Found {PLATFORMS[found.platform]?.label ?? found.platform}: {Object.values(found.config).join(" / ")}.
            Check it is this company&apos;s main job board.
        </Note>
    );
}

function Tested({ result }) {
    if (result.error) {
        return (
            <Note tone="attention">
                {result.blocked ? "Its robots.txt refuses this, so use Capture only. " : "The board could not be read. "}
                {result.error}
            </Note>
        );
    }
    const { fetched, matches, otherTitles, failed } = result;
    return (
        <Note tone={matches.length ? undefined : "attention"}>
            {matches.length
                ? `Works. Read ${fetched} listings; some that match your Search targets:`
                : `Read ${fetched} listings, but found none that match your Search targets. Check it is the main job board.`}
            {matches.map(({ title, location }) => (
                <span key={`${title} ${location}`} className="block text-foreground">
                    {title} — {location}
                </span>
            ))}
            {!matches.length && otherTitles.length ? (
                <span className="block">Other titles there: {otherTitles.join(", ")}.</span>
            ) : null}
            {failed ? <span className="block">{failed} could not be read.</span> : null}
        </Note>
    );
}

function Note({ tone, children }) {
    const Icon = tone === "attention" ? AlertTriangle : Check;
    return (
        <p
            role="status"
            className={cn(
                "flex items-start gap-2 text-[12.5px] leading-relaxed",
                tone === "attention" ? "text-attention-ink" : "text-muted-foreground"
            )}
        >
            <Icon className="mt-0.5 size-[13px] shrink-0" />
            <span>{children}</span>
        </p>
    );
}
