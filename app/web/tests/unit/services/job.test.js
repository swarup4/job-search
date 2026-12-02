import { describe, expect, it } from "vitest";

import {
    countUnenriched,
    getJob,
    getJobDetails,
    listLocations,
    listTechnologies,
    listUnenriched,
    searchJobs,
    updateJob,
} from "@/services/job";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();

describe("job service", () => {
    it("searchJobs posts the filled filters with paging, dropping empty ones", async () => {
        await searchJobs(
            { keywords: ["python"], techStack: [], company: "", location: "Springfield", title: null, workMode: undefined },
            { limit: 20, skip: 40 }
        );
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "POST",
            url: "/job/search",
            body: { keywords: ["python"], techStack: [], location: "Springfield", limit: 20, skip: 40 },
        });
    });

    it("searchJobs defaults to the first page of 20", async () => {
        await searchJobs({});
        expect(onlyRequest(mocks.api).body).toEqual({ limit: 20, skip: 0 });
    });

    it("searchJobs keeps a 0 filter, which is not empty", async () => {
        await searchJobs({ postedWithin: 0 });
        expect(onlyRequest(mocks.api).body).toEqual({ postedWithin: 0, limit: 20, skip: 0 });
    });

    it("getJobDetails reads one job with its description", async () => {
        mocks.api.reset();
        mocks.api.onGet("/job/getJobDetails/j1").reply(200, { id: "j1" });
        await expect(getJobDetails("j1")).resolves.toEqual({ id: "j1" });
    });

    it("getJobDetails is null for a job that is gone", async () => {
        mocks.api.reset();
        mocks.api.onGet("/job/getJobDetails/j1").reply(404, { detail: "Not found" });
        await expect(getJobDetails("j1")).resolves.toBeNull();
    });

    it("getJob is null for a job that is gone, and throws other failures", async () => {
        mocks.api.reset();
        mocks.api.onGet("/job/getJob/gone").reply(404);
        mocks.api.onGet("/job/getJob/broken").reply(500, { detail: "boom" });
        await expect(getJob("gone")).resolves.toBeNull();
        await expect(getJob("broken")).rejects.toMatchObject({ status: 500, message: "boom" });
    });

    it("updateJob patches the listing", async () => {
        await updateJob("j1", { title: "New title" });
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "PATCH",
            url: "/job/updateJob/j1",
            body: { title: "New title" },
        });
    });

    it("listLocations and listTechnologies are plain reads", async () => {
        await listLocations();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/job/locations" });
        mocks.api.resetHistory();
        await listTechnologies();
        expect(onlyRequest(mocks.api)).toMatchObject({ method: "GET", url: "/job/technologies" });
    });

    it("listUnenriched pages through unread jobs", async () => {
        await listUnenriched();
        expect(onlyRequest(mocks.api)).toMatchObject({
            method: "GET",
            url: "/job/unenriched",
            params: { limit: 50, skip: 0 },
        });
        mocks.api.resetHistory();
        await listUnenriched({ limit: 10, skip: 30 });
        expect(onlyRequest(mocks.api).params).toEqual({ limit: 10, skip: 30 });
    });

    it("countUnenriched asks for no rows and returns the total", async () => {
        mocks.api.reset();
        mocks.api.onGet("/job/unenriched").reply(200, { total: 7, jobs: [] });
        await expect(countUnenriched()).resolves.toBe(7);
        expect(onlyRequest(mocks.api).params).toEqual({ limit: 0 });
    });
});
