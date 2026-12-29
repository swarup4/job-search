/**
 * Public interface of the service layer. Screens import from "@/services" and never
 * reach into a file below it.
 */

export { AI_URL, API_URL, ApiError, ERROR_SHOWN, axiosInstance, reportError } from "@/lib/axiosInstance";

export {
    getJob,
    getJobDetails,
    listCountries,
    listTechnologies,
    listUnenriched,
    searchJobs,
} from "./job";
export { getMatch, recordSelection, skipSelection } from "./match";
export {
    getBaseResume,
    getBaseResumePdf,
    getResume,
    getResumeLayout,
    getResumePdf,
    saveBaseResume,
} from "./resume";
export { listTemplates, renderTemplate } from "./template";
export {
    getBoard,
    getBoardColumn,
    getShortlist,
    getSubmittedRecord,
    getTracker,
    resolveFollowUp,
    setApplicationStatus,
    setShortlisted,
    shortlistJob,
    unshortlistJob,
} from "./application";
export { getIndexStats, reindexProfile } from "./retrieval";
export {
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
} from "./profile";
export { getStatus } from "./status";
export {
    createCareerSource,
    detectCompany,
    getCompanyByName,
    getTierSettings,
    listCareerSources,
    testBoard,
    updateCareerSource,
} from "./discovery";
export { getPreferences, savePreferences } from "./preference";
export { createApiToken, listApiTokens, revokeApiToken } from "./apiToken";
export { getInsights, getSkillGaps } from "./insights";
export { buildInterviewPrep, completeInterviewPrep, getInterviewPrep } from "./interview";
export { followRun, startRun, stopRun } from "./runs";
export { followActiveSteps, getActiveSteps, getJobSteps } from "./progress";
export { applyCuts, suggestCuts, tailorResume } from "./tailoring";
export { clearErrorLog, getErrorLog } from "./errorLog";
export { login, signup, updateAccount } from "./auth";
