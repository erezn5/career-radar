from html import escape

from pydantic import BaseModel, Field, StrictStr

from careerradar.domain import CollectionResult, NormalizedJob, Region, SourceSpec
from careerradar.providers.common import Snapshot, checked_board_key, normalize
from careerradar.providers.transport import FetchError, ProviderHttp

HOSTS = {Region.GLOBAL: "api.lever.co", Region.EU: "api.eu.lever.co"}


class Categories(BaseModel):
    location: StrictStr | None = None
    all_locations: list[StrictStr] = Field(default_factory=list, alias="allLocations")


class DescriptionList(BaseModel):
    text: StrictStr
    content: StrictStr


class Posting(BaseModel):
    id: StrictStr
    text: StrictStr
    categories: Categories
    description: StrictStr
    extra_lists: list[DescriptionList] = Field(default_factory=list, alias="lists")
    additional: StrictStr | None = None
    hosted_url: StrictStr = Field(alias="hostedUrl")


def convert_post(row: object) -> NormalizedJob:
    post = Posting.model_validate(row)
    sections = [post.description]
    sections.extend(
        f"<h3>{escape(section.text)}</h3><ul>{section.content}</ul>" for section in post.extra_lists
    )
    if post.additional:
        sections.append(post.additional)
    return normalize(
        post.id,
        post.text,
        (post.categories.location, *post.categories.all_locations),
        "".join(sections),
        post.hosted_url,
    )


class LeverAdapter:
    regions = frozenset(HOSTS)

    async def collect(self, source: SourceSpec, http: ProviderHttp) -> CollectionResult:
        key = checked_board_key(source.board_key)
        endpoint = f"https://{HOSTS[source.region]}/v0/postings/{key}"
        snapshot = Snapshot()
        page_size = http.settings.lever_page_size
        offset = 0
        for _ in range(http.settings.lever_max_pages):
            try:
                page = await http.get_json(
                    endpoint, params={"mode": "json", "skip": offset, "limit": page_size}
                )
            except FetchError as exc:
                return snapshot.result(exc.code)
            if not isinstance(page, list) or len(page) > page_size:
                return snapshot.result("invalid_page_schema")
            if not page:
                return snapshot.result()
            snapshot.add_rows(page, convert_post)
            if "duplicate_posting_id" in snapshot.diagnostics:
                return snapshot.result()
            offset += len(page)
        return snapshot.result("page_limit_reached")
