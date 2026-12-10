from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StrictBool, StrictStr, ValidationError

from careerradar.domain import CollectionResult, NormalizedJob, Region, SourceSpec
from careerradar.providers.common import Snapshot, checked_board_key, normalize
from careerradar.providers.transport import FetchError, ProviderHttp


class SecondaryLocation(BaseModel):
    location: StrictStr | None = None


class Listing(BaseModel):
    is_listed: StrictBool = Field(alias="isListed")


class Posting(Listing):
    title: StrictStr
    job_url: StrictStr = Field(alias="jobUrl")
    description_html: StrictStr = Field(alias="descriptionHtml")
    location: StrictStr | None = None
    secondary_locations: list[SecondaryLocation] = Field(
        default_factory=list, alias="secondaryLocations"
    )
    published_at: AwareDatetime | None = Field(default=None, alias="publishedAt")


class BoardResponse(BaseModel):
    api_version: Literal["1"] = Field(alias="apiVersion")
    jobs: list[object]


def convert_post(row: object) -> NormalizedJob | None:
    if not Listing.model_validate(row).is_listed:
        return None
    post = Posting.model_validate(row)
    url = urlsplit(post.job_url)
    posting_id = url.path.rstrip("/").rsplit("/", 1)[-1]
    if url.scheme != "https" or url.hostname != "jobs.ashbyhq.com" or url.port not in {None, 443}:
        raise ValueError("Invalid Ashby hosted URL")
    return normalize(
        str(UUID(posting_id)),
        post.title,
        (post.location, *(item.location for item in post.secondary_locations)),
        post.description_html,
        post.job_url,
        post.published_at,
    )


class AshbyAdapter:
    regions = frozenset({Region.GLOBAL})

    async def collect(self, source: SourceSpec, http: ProviderHttp) -> CollectionResult:
        key = checked_board_key(source.board_key)
        try:
            payload = await http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{key}")
            board = BoardResponse.model_validate(payload)
        except FetchError as exc:
            return CollectionResult.failed(exc.code)
        except ValidationError:
            return CollectionResult.failed("invalid_board_schema")
        snapshot = Snapshot()
        snapshot.add_rows(board.jobs, convert_post)
        return snapshot.result()
