"use client";

import { useEffect, useState } from "react";
import { Provider } from "react-redux";

import { sessionRestored } from "./auth/authSlice";
import { makeStore } from "./store";

export function StoreProvider({ children }) {
    const [store] = useState(makeStore);

    // In an effect, not during render: sessionStorage does not exist on the server.
    useEffect(() => {
        store.dispatch(sessionRestored());
    }, [store]);

    return <Provider store={store}>{children}</Provider>;
}
