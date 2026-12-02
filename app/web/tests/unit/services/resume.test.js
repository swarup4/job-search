import { describe, expect, it } from "vitest";

import {
    getBaseResume,
    getBaseResumePdf,
    getResume,
    getResumeLayout,
    getResumePdf,
    saveBaseResume,
} from "@/services/resume";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("resume service", () => {
    it("getResume reads the latest tailored version", async () => {
        await getResume("j1");
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/resume/getResume/j1" });
    });

    it.each([
        ["getResume", () => getResume("j1"), "/resume/getResume/j1"],
        ["getBaseResume", () => getBaseResume(), "/resume/base"],
    ])("%s is null before one exists", async (_, call, url) => {
        mocks.api.reset();
        mocks.api.onGet(url).reply(404);
        await expect(call()).resolves.toBeNull();
    });

    it("saveBaseResume puts the template id and tex verbatim", async () => {
        await saveBaseResume({ templateId: "t1", tex: "\\documentclass{article}", extra: "ignored" });
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "PUT",
            url: "/resume/base",
            body: { templateId: "t1", tex: "\\documentclass{article}" },
        });
    });

    it.each([
        ["getBaseResumePdf", () => getBaseResumePdf(), "/resume/base/pdf"],
        ["getResumePdf", () => getResumePdf("j1"), "/resume/pdf/j1"],
    ])("%s asks for a blob", async (_, call, url) => {
        await call();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url, responseType: "blob" });
    });

    it("getResumeLayout allows a minute for two pdflatex runs", async () => {
        await getResumeLayout("j1");
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/resume/layout/j1", timeout: 60000 });
    });
});
