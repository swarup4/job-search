import { configureStore } from "@reduxjs/toolkit";

import auth from "./auth/authSlice";
import errorLog from "./errorLog/errorLogSlice";
import processing from "./processing/processingSlice";
import profile from "./profile/profileSlice";
import status from "./status/statusSlice";

/**
 * A factory, not a singleton. A module-level store is shared between requests on
 * the server, which leaks one user's data into another's render — the reason the
 * provider builds its own per client.
 */
export function makeStore() {
    return configureStore({ reducer: { auth, errorLog, processing, profile, status } });
}
