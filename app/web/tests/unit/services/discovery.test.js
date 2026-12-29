import { describe, expect, it } from "vitest";

import {
    createCareerSource,
    detectCompany,
    getCompanyByName,
    getTierSettings,
    listCareerSources,
    testBoard,
    updateCareerSource,
} from "@/services/discovery";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("discovery service", () => {
    it("lists career sources on the API server", async () => {
        await listCareerSources();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/career-source" });
    });

    it("finds a company by the name its jobs carry", async () => {
        await getCompanyByName("AT&T");
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "GET",
            url: "/career-source/getByName",
            params: { name: "AT&T" },
        });
    });

    it("patches one source", async () => {
        await updateCareerSource("s1", { enabled: false });
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "PATCH",
            url: "/career-source/s1",
            body: { enabled: false },
        });
    });

    it("adds a company on the API server", async () => {
        const source = { name: "Acme", careersUrl: "https://jobs.lever.co/acme", platform: "lever", config: { board: "acme" } };
        await createCareerSource(source);
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "POST", url: "/career-source", body: source });
    });

    it("asks the AI tier for a platform, which is the only one that fetches career sites", async () => {
        await detectCompany("https://acme.com/careers");
        expect(onlyRequest(mocks.ai)).toMatchObject({
            method: "POST",
            url: "/companies/detect",
            body: { url: "https://acme.com/careers" },
        });
        expect(mocks.api.history).toHaveLength(0);
    });

    it("tests a board on the AI tier", async () => {
        await testBoard("lever", { board: "acme" });
        expect(onlyRequest(mocks.ai)).toMatchObject({
            method: "POST",
            url: "/companies/test",
            body: { platform: "lever", config: { board: "acme" } },
        });
    });

    it("reads tier settings from the AI tier, not the API server", async () => {
        await getTierSettings();
        expect(onlyRequest(mocks.ai)).toMatchObject({ method: "GET", url: "/settings" });
        expect(mocks.api.history).toHaveLength(0);
    });
});
