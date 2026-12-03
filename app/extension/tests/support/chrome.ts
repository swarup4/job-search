import { vi, type Mock } from "vitest";

export type MessageListener = (
    message: unknown,
    sender: chrome.runtime.MessageSender,
    respond: (reply: unknown) => void,
) => boolean | undefined | void;

export class FakeEvent<L> {
    readonly listeners: L[] = [];
    addListener = (listener: L): void => {
        this.listeners.push(listener);
    };
    removeListener = (listener: L): void => {
        const index = this.listeners.indexOf(listener);
        if (index >= 0) this.listeners.splice(index, 1);
    };
    hasListener = (listener: L): boolean => this.listeners.includes(listener);
}

export class FakeStorageArea {
    readonly data = new Map<string, unknown>();

    get = vi.fn(async (keys?: string | string[] | null): Promise<Record<string, unknown>> => {
        const wanted = keys == null ? [...this.data.keys()] : Array.isArray(keys) ? keys : [keys];
        const out: Record<string, unknown> = {};
        for (const key of wanted) {
            if (this.data.has(key)) out[key] = structuredClone(this.data.get(key));
        }
        return out;
    });

    set = vi.fn(async (items: Record<string, unknown>): Promise<void> => {
        for (const [key, value] of Object.entries(items)) this.data.set(key, structuredClone(value));
    });

    remove = vi.fn(async (keys: string | string[]): Promise<void> => {
        for (const key of Array.isArray(keys) ? keys : [keys]) this.data.delete(key);
    });
}

export interface FakeTab {
    id?: number;
    url?: string;
}

export interface FakeChrome {
    storage: { session: FakeStorageArea; local: FakeStorageArea };
    runtime: {
        sendMessage: Mock<(message: unknown) => Promise<unknown>>;
        onMessage: FakeEvent<MessageListener>;
    };
    tabs: {
        get: Mock<(tabId: number) => Promise<FakeTab>>;
        query: Mock<(query: chrome.tabs.QueryInfo) => Promise<FakeTab[]>>;
        sendMessage: Mock<
            (tabId: number, message: unknown, options?: { frameId?: number }) => Promise<unknown>
        >;
        onRemoved: FakeEvent<(tabId: number) => void>;
    };
    scripting: {
        executeScript: Mock<(injection: chrome.scripting.ScriptInjection<unknown[], unknown>) => Promise<unknown[]>>;
    };
    webNavigation: {
        getAllFrames: Mock<(details: { tabId: number }) => Promise<{ frameId: number }[] | null>>;
    };
    action: {
        setBadgeText: Mock<(details: { tabId?: number; text: string }) => Promise<void>>;
        setBadgeBackgroundColor: Mock<(details: { tabId?: number; color: string }) => Promise<void>>;
    };
}

export function createChrome(): FakeChrome {
    return {
        storage: { session: new FakeStorageArea(), local: new FakeStorageArea() },
        runtime: {
            sendMessage: vi.fn(async () => undefined),
            onMessage: new FakeEvent<MessageListener>(),
        },
        tabs: {
            get: vi.fn(async (tabId: number) => ({ id: tabId, url: "" })),
            query: vi.fn(async () => []),
            sendMessage: vi.fn(async () => undefined),
            onRemoved: new FakeEvent<(tabId: number) => void>(),
        },
        scripting: { executeScript: vi.fn(async () => []) },
        webNavigation: { getAllFrames: vi.fn(async () => [{ frameId: 0 }]) },
        action: {
            setBadgeText: vi.fn(async () => undefined),
            setBadgeBackgroundColor: vi.fn(async () => undefined),
        },
    };
}

let current: FakeChrome = createChrome();

export function installChrome(): FakeChrome {
    current = createChrome();
    Object.defineProperty(globalThis, "chrome", { value: current, configurable: true, writable: true });
    return current;
}

export function fakeChrome(): FakeChrome {
    return current;
}

/** Delivers a message to the first registered `runtime.onMessage` listener and
 * resolves with whatever it responds, the way Chrome holds the channel open. */
export function deliver(
    message: unknown,
    sender: chrome.runtime.MessageSender = {},
): Promise<unknown> {
    const listener = current.runtime.onMessage.listeners[0];
    if (!listener) throw new Error("No runtime.onMessage listener registered");
    return new Promise((resolve) => {
        const keepOpen = listener(message, sender, resolve);
        if (keepOpen !== true) queueMicrotask(() => resolve(undefined));
    });
}
