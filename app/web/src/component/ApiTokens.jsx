"use client";

import { useEffect, useState } from "react";
import { Copy, KeyRound, Plus } from "lucide-react";

import { createApiToken, listApiTokens, revokeApiToken } from "@/services";
import { Button } from "@/component/ui/button";
import { Dialog, DialogBody, DialogFooter } from "@/component/ui/dialog";
import { Field, Input } from "@/component/ui/field";
import { Panel, PanelHeader, PanelTitle } from "@/component/ui/panel";
import { toast } from "@/component/ui/toast";
import { ago, cn } from "@/util/helper";

// Mirrors MAX_LIVE_API_TOKENS on the server, which refuses a sixth with 409 anyway.
const MAX_TOKENS = 5;

/**
 * Settings → API tokens: read-only personal tokens for the jobpilot MCP server.
 * The secret is shown once, in the create dialog, and is dropped from state when it
 * closes.
 */
export function ApiTokens() {
    const [tokens, setTokens] = useState(null);
    const [error, setError] = useState(null);
    const [creating, setCreating] = useState(false);
    const [confirming, setConfirming] = useState(null);

    useEffect(() => {
        listApiTokens()
            .then(setTokens)
            .catch((failure) => setError(failure.message));
    }, []);

    async function revoke(token) {
        try {
            await revokeApiToken(token.id);
            setTokens((current) => current.filter((row) => row.id !== token.id));
            toast.success(`Revoked “${token.name}”.`);
        } catch (failure) {
            toast.error(failure.message);
        } finally {
            setConfirming(null);
        }
    }

    const full = (tokens?.length ?? 0) >= MAX_TOKENS;

    return (
        <Panel>
            <PanelHeader>
                <KeyRound className="size-[16px] text-primary" />
                <PanelTitle>API tokens</PanelTitle>
                <span className="grow" />
                <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setCreating(true)}
                    disabled={tokens === null || full}
                    title={full ? `At most ${MAX_TOKENS} tokens — revoke one first` : undefined}
                >
                    <Plus />
                    New token
                </Button>
            </PanelHeader>

            <p className="border-b border-border px-5 py-3 text-[12.5px] leading-relaxed text-muted-foreground">
                Read-only access to your jobs, matches and applications for the jobpilot MCP server in
                Claude Code. A token can&apos;t change anything, and revoking it cuts off access at once.
            </p>

            {error ? <p className="px-5 py-3 text-[12.5px] text-risk-ink">{error}</p> : null}

            {tokens?.length === 0 ? (
                <p className="px-5 py-3 text-[12.5px] text-muted-foreground">No tokens yet.</p>
            ) : null}

            {(tokens ?? []).map((token, i) => (
                <div
                    key={token.id}
                    className={cn(
                        "flex items-center gap-3 px-5 py-3",
                        i < tokens.length - 1 && "border-b border-border"
                    )}
                >
                    <div className="min-w-0 grow">
                        <p className="truncate text-[14px]">{token.name}</p>
                        <p className="mt-0.5 truncate text-[12px] text-muted-foreground">
                            created {ago(token.createdAt)} · {token.lastUsedAt ? `used ${ago(token.lastUsedAt)}` : "never used"}
                        </p>
                    </div>
                    {confirming === token.id ? (
                        <>
                            <Button size="sm" variant="ghost" onClick={() => setConfirming(null)}>
                                Cancel
                            </Button>
                            <Button size="sm" variant="attention" onClick={() => revoke(token)}>
                                Revoke
                            </Button>
                        </>
                    ) : (
                        <Button size="sm" variant="ghost" onClick={() => setConfirming(token.id)}>
                            Revoke
                        </Button>
                    )}
                </div>
            ))}

            <CreateTokenDialog
                open={creating}
                onClose={() => setCreating(false)}
                onCreated={(created) => setTokens((current) => [created, ...(current ?? [])])}
            />
        </Panel>
    );
}

function CreateTokenDialog({ open, onClose, onCreated }) {
    const [name, setName] = useState("");
    const [secret, setSecret] = useState(null);
    const [saving, setSaving] = useState(false);

    function close() {
        setName("");
        setSecret(null);
        onClose();
    }

    async function create(event) {
        event.preventDefault();
        setSaving(true);
        try {
            const { token, ...row } = await createApiToken(name.trim());
            setSecret(token);
            onCreated(row);
        } catch (failure) {
            toast.error(failure.message);
        } finally {
            setSaving(false);
        }
    }

    async function copy() {
        try {
            await navigator.clipboard.writeText(secret);
            toast.success("Token copied.");
        } catch {
            toast.error("Could not copy to the clipboard.");
        }
    }

    if (secret) {
        return (
            <Dialog
                open={open}
                onClose={close}
                title="Copy your token now"
                description="It won't be shown again. If you lose it, revoke it and create another."
            >
                <DialogBody className="flex flex-col gap-4">
                    <div className="flex items-center gap-2">
                        <Input readOnly value={secret} className="font-mono text-[12.5px]" onFocus={(e) => e.target.select()} />
                        <Button size="icon" variant="outline" onClick={copy} aria-label="Copy token">
                            <Copy />
                        </Button>
                    </div>
                    <p className="text-[12.5px] leading-relaxed text-muted-foreground">
                        Export it in the shell you start Claude Code from, then restart Claude Code:
                    </p>
                    <code className="block overflow-x-auto rounded-sm bg-secondary px-3 py-2 text-[12.5px]">
                        export JOBPILOT_PAT={secret}
                    </code>
                </DialogBody>
                <DialogFooter>
                    <Button onClick={close}>Done</Button>
                </DialogFooter>
            </Dialog>
        );
    }

    return (
        <Dialog
            open={open}
            onClose={close}
            title="New API token"
            description="Read-only. Name it after where it will be used."
        >
            <form onSubmit={create}>
                <DialogBody>
                    <Field label="Name">
                        <Input
                            autoFocus
                            maxLength={60}
                            placeholder="claude code on my laptop"
                            value={name}
                            onChange={(event) => setName(event.target.value)}
                        />
                    </Field>
                </DialogBody>
                <DialogFooter>
                    <Button type="button" variant="ghost" onClick={close}>
                        Cancel
                    </Button>
                    <Button type="submit" disabled={saving || !name.trim()}>
                        {saving ? "Creating…" : "Create token"}
                    </Button>
                </DialogFooter>
            </form>
        </Dialog>
    );
}
