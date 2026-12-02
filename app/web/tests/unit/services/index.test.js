import { describe, expect, it } from "vitest";

import * as services from "@/services";

describe("services public interface", () => {
    it("re-exports the infrastructure screens need", () => {
        for (const name of ["AI_URL", "API_URL", "ApiError", "axiosInstance", "reportError"]) {
            expect(services[name]).toBeDefined();
        }
    });

    it("exposes every service a screen calls, as functions", () => {
        const calls = [
            "countUnenriched", "getJob", "getJobDetails", "listLocations", "listTechnologies", "listUnenriched",
            "searchJobs", "updateJob", "getMatch", "recordSelection", "skipSelection", "getBaseResume",
            "getBaseResumePdf", "getResume", "getResumeLayout", "getResumePdf", "saveBaseResume",
            "getTemplatePreview", "listTemplates", "renderTemplate", "getBoard", "getBoardColumn", "getShortlist",
            "getSubmittedRecord", "getTracker", "setApplicationStatus", "setShortlisted", "shortlistJob",
            "unshortlistJob", "getIndexStats", "reindexProfile", "addCertification", "addEducation", "addExperience",
            "addSkill", "createProfile", "deleteCertification", "deleteEducation", "deleteExperience", "deleteSkill",
            "getProfile", "updateCertification", "updateEducation", "updateExperience", "updateProfile", "updateSkill",
            "getStatus", "getTierSettings", "listCareerSources", "updateCareerSource", "getPreferences",
            "savePreferences", "createApiToken", "listApiTokens", "revokeApiToken", "getInsights", "getSkillGaps",
            "buildInterviewPrep", "getInterviewPrep", "followRun", "startRun", "stopRun", "applyCuts", "suggestCuts",
            "tailorResume", "clearErrorLog", "getErrorLog",
        ];
        for (const name of calls) expect(typeof services[name], name).toBe("function");
    });

    it("offers no bulk keyword selection", () => {
        const bulk = Object.keys(services).filter((name) => /all|bulk|approve/i.test(name));
        expect(bulk).toEqual([]);
    });
});
