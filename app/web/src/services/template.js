import { axiosInstance } from "@/lib/axiosInstance";

/** GET /api/template?status=true — the live templates. No `.tex`: a listing does not need it. */
export function listTemplates(status = true) {
    return axiosInstance.get("/template", { params: { status } });
}

/** GET /api/template/render/{id} — the signed-in user's profile poured into that template. */
export function renderTemplate(templateId) {
    return axiosInstance.get(`/template/render/${templateId}`);
}
