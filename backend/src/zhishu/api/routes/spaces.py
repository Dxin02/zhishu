from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from zhishu.api.dependencies import get_file_store, get_vector_store
from zhishu.api.schemas import KBResponse, SpaceCreateRequest, SpaceResponse, SpaceUpdateRequest
from zhishu.domain.spaces import Space
from zhishu.infrastructure.storage.file_store import FileStore
from zhishu.infrastructure.vectorstore.milvus import MilvusConfigurationError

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


@router.patch("/spaces/{space_id}", response_model=SpaceResponse)
async def update_space(
    space_id: str,
    payload: SpaceUpdateRequest,
    store: FileStore = Depends(get_file_store),
) -> SpaceResponse:
    space = store.update_space(
        space_id=space_id,
        name=payload.name.strip() if isinstance(payload.name, str) else None,
        description=payload.description.strip() if isinstance(payload.description, str) else None,
    )
    if space is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    default_kb = store.get_default_kb(space_id)
    return SpaceResponse(
        **asdict(space),
        default_kb=_kb_response(default_kb) if default_kb else None,
    )


@router.delete("/spaces/{space_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_space(
    request: Request,
    space_id: str,
    store: FileStore = Depends(get_file_store),
) -> Response:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    vector_store = None
    for source in store.list_sources(space_id=space_id):
        if not source.kb_id:
            continue
        if vector_store is None:
            try:
                vector_store = _resolve_dependency(request, get_vector_store)
            except MilvusConfigurationError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                ) from exc
        vector_store.delete_source(kb_id=source.kb_id, source_id=source.source_id)
    if not store.delete_space(space_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _kb_response(kb) -> KBResponse:
    return KBResponse(**asdict(kb))


def _resolve_dependency(request: Request, dependency):
    override = request.app.dependency_overrides.get(dependency)
    if override is not None:
        return override()
    return dependency()
