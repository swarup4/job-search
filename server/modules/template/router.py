from typing import Annotated

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, Query, Response

from modules.account import CurrentUser, verify_token
from modules.profile import get_resume
from modules.template import service
from modules.template.models import (
    RenderedResume,
    Template,
    TemplateRead,
    TemplateSource,
    TemplateUpdate,
)

router = APIRouter(tags=["template"])

# `Depends(verify_token)` on a route is this codebase's `authenticate` middleware: it
# runs before the handler and rejects the request with a 401 if the token is missing,
# expired or not ours. Routes that also need to know *who* is calling take
# `user_id: CurrentUser` instead — same check, and it hands the id to the handler.


def _read(template: Template) -> TemplateRead:
    return TemplateRead(
        id=template.id,
        name=template.name,
        tokens=template.tokens,
        status=template.status,
        createdAt=template.createdAt,
        updatedAt=template.updatedAt,
    )


# Renders the caller's own profile into the template — hence no user id in the URL.
@router.get("/render/{template_id}", response_model=RenderedResume)
async def render_template(template_id: PydanticObjectId, user_id: CurrentUser) -> RenderedResume:
    template = await service.get_template(template_id)
    return RenderedResume(
        id=template.id,
        name=template.name,
        filename=service.tex_filename(template.name),
        tex=service.render(template, await get_resume(user_id)),
    )


@router.get(
    "/download/{template_id}",
    response_class=Response,
    responses={200: {"content": {"application/x-tex": {"schema": {"type": "string"}}}}},
)
async def download_template(template_id: PydanticObjectId, user_id: CurrentUser) -> Response:
    """The same render as `/render`, handed over as the .tex itself. `/render` returns
    it inside JSON, where every newline is an escape the caller has to undo before
    the source is usable."""
    template = await service.get_template(template_id)
    source = service.render(template, await get_resume(user_id))
    return Response(
        content=source,
        media_type="application/x-tex",
        headers={
            "Content-Disposition": f'attachment; filename="{service.tex_filename(template.name)}"'
        },
    )


@router.get("", response_model=list[TemplateRead], dependencies=[Depends(verify_token)])
async def list_templates(
    # Omitted returns every template; ?status=true is the Resume screen's call.
    template_status: Annotated[bool | None, Query(alias="status")] = None,
) -> list[TemplateRead]:
    return [_read(template) for template in await service.list_templates(template_status)]


@router.get(
    "/getTemplate/{template_id}",
    response_model=TemplateSource,
    dependencies=[Depends(verify_token)],
)
async def get_template(template_id: PydanticObjectId) -> TemplateSource:
    template = await service.get_template(template_id)
    return TemplateSource(**_read(template).model_dump(), tex=template.tex)


@router.patch(
    "/updateTemplate/{template_id}",
    response_model=TemplateRead,
    dependencies=[Depends(verify_token)],
)
async def update_template(template_id: PydanticObjectId, payload: TemplateUpdate) -> TemplateRead:
    return _read(await service.update_template(template_id, payload))
