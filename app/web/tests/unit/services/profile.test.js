import { describe, expect, it } from "vitest";

import {
    addCertification,
    addEducation,
    addExperience,
    addSkill,
    createProfile,
    deleteCertification,
    deleteEducation,
    deleteExperience,
    deleteSkill,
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
        ["deleteExperience", () => deleteExperience("e1"), "DELETE", "/profile/deleteExperience/e1", undefined],
        ["addEducation", () => addEducation(entry), "POST", "/profile/addEducation", entry],
        ["updateEducation", () => updateEducation("d1", entry), "PUT", "/profile/updateEducation/d1", entry],
        ["deleteEducation", () => deleteEducation("d1"), "DELETE", "/profile/deleteEducation/d1", undefined],
        ["addSkill", () => addSkill(entry), "POST", "/profile/addSkill", entry],
        ["updateSkill", () => updateSkill("s1", entry), "PUT", "/profile/updateSkill/s1", entry],
        ["deleteSkill", () => deleteSkill("s1"), "DELETE", "/profile/deleteSkill/s1", undefined],
        ["addCertification", () => addCertification(entry), "POST", "/profile/addCertification", entry],
        ["updateCertification", () => updateCertification("c1", entry), "PUT", "/profile/updateCertification/c1", entry],
        ["deleteCertification", () => deleteCertification("c1"), "DELETE", "/profile/deleteCertification/c1", undefined],
    ])("%s", async (_, call, method, url, body) => {
        await call();
        const request = onlyRequest(mocks.api);
        expect(request).toMatchObject({ method, url });
        expect(request.body).toEqual(body);
    });
});
