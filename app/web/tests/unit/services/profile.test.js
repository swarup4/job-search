import { describe, expect, it } from "vitest";

import {
    addCertification,
    addEducation,
    addExperience,
    addSkill,
    createProfile,
    getProfile,
    updateCertification,
    updateEducation,
    updateExperience,
    updateProfile,
    updateSkill,
} from "@/services/profile";
import { onlyRequest, useMockApi } from "./harness";

const mocks = useMockApi();
const entry = { name: "x" };

describe("profile service", () => {
    it.each([
        ["getProfile", () => getProfile(), "GET", "/profile/getProfile", undefined],
        ["createProfile", () => createProfile(entry), "POST", "/profile/createProfile", entry],
        ["updateProfile", () => updateProfile({ phone: "555" }), "PATCH", "/profile/updateProfile", { phone: "555" }],
        ["addExperience", () => addExperience(entry), "POST", "/profile/addExperience", entry],
        ["updateExperience", () => updateExperience("e1", entry), "PUT", "/profile/updateExperience/e1", entry],
        ["addEducation", () => addEducation(entry), "POST", "/profile/addEducation", entry],
        ["updateEducation", () => updateEducation("d1", entry), "PUT", "/profile/updateEducation/d1", entry],
        ["addSkill", () => addSkill(entry), "POST", "/profile/addSkill", entry],
        ["updateSkill", () => updateSkill("s1", entry), "PUT", "/profile/updateSkill/s1", entry],
        ["addCertification", () => addCertification(entry), "POST", "/profile/addCertification", entry],
        ["updateCertification", () => updateCertification("c1", entry), "PUT", "/profile/updateCertification/c1", entry],
    ])("%s", async (_, call, method, url, body) => {
        await call();
        const request = onlyRequest(mocks.api);
        expect(request).toMatchObject({ method, url });
        expect(request.body).toEqual(body);
    });
});
