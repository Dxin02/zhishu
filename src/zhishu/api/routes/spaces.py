from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status

from zhishu.api.dependencies import get_file_store
from zhishu.api.schemas import KBResponse, SpaceCreateRequest, SpaceResponse
from zhishu.domain.spaces import Space
from zhishu.infrastructure.storage.file_store import FileStore

router = APIRouter(tags=["spaces"])


@router.post("/spaces", response_model=SpaceResponse, status_code=status.HTTP_201_CREATED)
async def create_space(
    payload: SpaceCreateRequest,
    store: FileStore = Depends(get_file_store),
) -> SpaceResponse:
    space = store.create_space(name=payload.name, description=payload.description)
    default_kb = store.create_default_kb(space_id=space.space_id)
    return SpaceResponse(
        **asdict(space),
        default_kb=_kb_response(default_kb),
    )


@router.get("/spaces", response_model=list[SpaceResponse])
async def list_spaces(
    store: FileStore = Depends(get_file_store),
) -> list[SpaceResponse]:
    responses: list[SpaceResponse] = []
    for space in store.list_spaces():
        default_kb = store.get_default_kb(space.space_id)
        responses.append(
            SpaceResponse(
                **asdict(space),
                default_kb=_kb_response(default_kb) if default_kb else None,
            )
        )
    return responses


@router.get("/spaces/{space_id}", response_model=SpaceResponse)
async def get_space(
    space_id: str,
    store: FileStore = Depends(get_file_store),
) -> SpaceResponse:
    space = store.get_space(space_id)
    if space is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    default_kb = store.get_default_kb(space_id)
    return SpaceResponse(
        **asdict(space),
        default_kb=_kb_response(default_kb) if default_kb else None,
    )


def _kb_response(kb) -> KBResponse:
    return KBResponse(**asdict(kb))
