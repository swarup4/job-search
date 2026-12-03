import { describe, expect, it } from "vitest";

import { getTemplatePreview, listTemplates, renderTemplate } from "@/services/template";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("template service", () => {
    it("lists active templates by default", async () => {
        await listTemplates();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/template", params: { status: true } });
        mocks.api.resetHistory();
        await listTemplates(false);
        expect(onlyRequest(mocks.api).params).toEqual({ status: false });
    });

    it("renders one template", async () => {
        await renderTemplate("t1");
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/template/render/t1" });
    });

    it("fetches the preview as a blob", async () => {
        await getTemplatePreview("t1");
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "GET",
            url: "/template/preview/t1",
            responseType: "blob",
        });
    });
});
