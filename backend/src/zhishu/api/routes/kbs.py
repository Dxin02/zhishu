from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status

from zhishu.api.dependencies import get_file_store
from zhishu.api.schemas import KBResponse
from zhishu.infrastructure.storage.file_store import FileStore

router = APIRouter(tags=["kbs"])


@router.get("/spaces/{space_id}/kbs", response_model=list[KBResponse])
async def list_space_kbs(
    space_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[KBResponse]:
    if store.get_space(space_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Space not found")
    return [KBResponse(**asdict(kb)) for kb in store.list_kbs(space_id=space_id)]
