from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status

from zhishu.api.dependencies import get_file_store
from zhishu.api.schemas import SourceResponse, TopicCreateRequest, TopicResponse
from zhishu.domain.sources import Source
from zhishu.domain.topics import Topic
from zhishu.infrastructure.storage.file_store import FileStore

router = APIRouter(tags=["topics"])


@router.post("/topics", response_model=TopicResponse, status_code=status.HTTP_201_CREATED)
async def create_topic(
    payload: TopicCreateRequest,
    store: FileStore = Depends(get_file_store),
) -> TopicResponse:
    topic = store.create_topic(
        name=payload.name,
        description=payload.description,
        tags=payload.tags,
    )
    return _topic_response(topic)


@router.get("/topics", response_model=list[TopicResponse])
async def list_topics(store: FileStore = Depends(get_file_store)) -> list[TopicResponse]:
    return [_topic_response(topic) for topic in store.list_topics()]


@router.get("/topics/{topic_id}", response_model=TopicResponse)
async def get_topic(
    topic_id: str,
    store: FileStore = Depends(get_file_store),
) -> TopicResponse:
    topic = store.get_topic(topic_id)
    if topic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return _topic_response(topic)


@router.get("/topics/{topic_id}/sources", response_model=list[SourceResponse])
async def list_topic_sources(
    topic_id: str,
    store: FileStore = Depends(get_file_store),
) -> list[SourceResponse]:
    if store.get_topic(topic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return [_source_response(source) for source in store.list_sources(topic_id=topic_id)]


def _topic_response(topic: Topic) -> TopicResponse:
    # Topic/Source 领域对象使用了 slots dataclass，不能依赖 __dict__。
    # 这里统一做一次显式转换，后续 API 层都沿用这个边界，避免把领域模型直接暴露到 HTTP 层。
    return TopicResponse(**asdict(topic))


def _source_response(source: Source) -> SourceResponse:
    payload = asdict(source)
    # 枚举在领域层保留为强类型，出 HTTP 时再转换成稳定字符串值。
    payload["source_type"] = source.source_type.value
    payload["status"] = source.status.value
    return SourceResponse(**payload)
