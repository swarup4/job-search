from pathlib import PurePosixPath

from beanie import PydanticObjectId
from fastapi import APIRouter, Response, status

from modules.account import CurrentUser
from modules.resume import service
from modules.resume.compile import pdf_filename, to_pdf
from modules.resume.models import (
    BaseResume,
    BaseResumeRead,
    BaseResumeStore,
    LayoutReport,
    ResumeRead,
    ResumeStore,
    TailoredResume,
)

router = APIRouter(tags=["resume"])


@router.get("/base", response_model=BaseResumeRead)
async def get_base_resume(user_id: CurrentUser) -> BaseResume:
    return await service.get_base_resume(user_id)


@router.get(
    "/base/pdf",
    responses={
        200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
async def download_base_pdf(user_id: CurrentUser) -> Response:
    """The stored .tex compiled, not re-rendered: the PDF has to be the document the
    user is looking at, including anything the model rectified since the last render."""
    resume = await service.get_base_resume(user_id)
    return Response(
        content=await to_pdf(resume.tex),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{pdf_filename(resume.templateName)}"'
        },
    )


@router.put("/base", response_model=BaseResumeRead)
async def save_base_resume(payload: BaseResumeStore, user_id: CurrentUser) -> BaseResume:
    return await service.save_base_resume(user_id, payload)


@router.post("/storeResume", response_model=ResumeRead, status_code=status.HTTP_201_CREATED)
async def store_resume(payload: ResumeStore, user_id: CurrentUser) -> TailoredResume:
    return await service.store_resume(user_id, payload)


@router.get("/layout/{job_id}", response_model=LayoutReport)
async def layout(job_id: PydanticObjectId, user_id: CurrentUser) -> LayoutReport:
    """The tailored PDF's page count against the base resume's, and stranded headings."""
    return await service.layout(user_id, job_id)


@router.get("/getResume/{job_id}", response_model=ResumeRead)
async def get_resume(job_id: PydanticObjectId, user_id: CurrentUser) -> TailoredResume:
    return await service.get_resume(user_id, job_id)


@router.get(
    "/pdf/{job_id}",
    responses={
        200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
async def download_tailored_pdf(job_id: PydanticObjectId, user_id: CurrentUser) -> Response:
    resume = await service.get_resume(user_id, job_id)
    filename = pdf_filename(PurePosixPath(resume.filePath).stem)
    return Response(
        content=await to_pdf(resume.tex),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
