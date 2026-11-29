import { axiosInstance } from "@/lib/axiosInstance";

/** GET /api/application/insights — funnel, replies by source, days per stage, quiet applications. */
export function getInsights() {
    return axiosInstance.get("/application/insights");
}

/** GET /api/match/skillGaps — missing keywords across your scored jobs, most asked-for first. */
export function getSkillGaps(limit = 20) {
    return axiosInstance.get("/match/skillGaps", { params: { limit } });
}
