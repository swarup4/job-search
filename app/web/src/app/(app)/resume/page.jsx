import { PageHeader } from "@/layout/PageHeader";
import { ResumeReview } from "@/component/ResumeReview";

export const dynamic = "force-dynamic";

export default function Page() {

    return (
        <>
            <PageHeader
                title="Resume"
                subtitle="Your default resume. Every tailored version starts from it. Regenerate it after editing My details."
            />

            <ResumeReview />
        </>
    );
}
