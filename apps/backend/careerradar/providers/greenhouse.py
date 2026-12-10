from html import unescape
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, Field, StrictInt, StrictStr, ValidationError

from careerradar.domain import CollectionResult, NormalizedJob, Region, SourceSpec
from careerradar.providers.common import Snapshot, checked_board_key, normalize
from careerradar.providers.transport import FetchError, ProviderHttp


class Location(BaseModel):
    name: StrictStr


class BoardPost(BaseModel):
    id: Annotated[StrictInt, Field(gt=0)]
    internal_job_id: Annotated[StrictInt, Field(gt=0)] | None = None
    title: StrictStr
    absolute_url: StrictStr
    location: Location | None
    content: StrictStr
    first_published: AwareDatetime | None = None


class BoardMeta(BaseModel):
    total: Annotated[StrictInt, Field(ge=0)]


class BoardResponse(BaseModel):
    jobs: list[object]
    meta: BoardMeta


def convert_post(row: object) -> NormalizedJob | None:
    post = BoardPost.model_validate(row)
    if "internal_job_id" in post.model_fields_set and post.internal_job_id is None:
        return None
    return normalize(
        str(post.id),
        post.title,
        (post.location.name,) if post.location else (),
        unescape(post.content),
        post.absolute_url,
        post.first_published,
    )


class GreenhouseAdapter:
    regions = frozenset({Region.GLOBAL})

    async def collect(self, source: SourceSpec, http: ProviderHttp) -> CollectionResult:
        key = checked_board_key(source.board_key)
        try:
            payload = await http.get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{key}/jobs",
                params={"content": "true"},
            )
            board = BoardResponse.model_validate(payload)
        except FetchError as exc:
            return CollectionResult.failed(exc.code)
        except ValidationError:
            return CollectionResult.failed("invalid_board_schema")
        snapshot = Snapshot()
        snapshot.add_rows(board.jobs, convert_post)
        return snapshot.result("count_mismatch" if board.meta.total != len(board.jobs) else None)
