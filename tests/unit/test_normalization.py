import pytest
from careerradar.providers.common import normalize


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "data:text/plain,a",
        "//example.com/job",
        "https:example.com/job",
        "https://user:pass@example.com/job",
        "https://localhost/job",
        "https://127.0.0.1/job",
        "https://[::1]/job",
        "https://example.com:8080/job",
        "https://exam\tple.com/job",
        "https://example.com\\@other.example/job",
    ],
)
def test_invalid_posting_link_is_rejected(url):
    with pytest.raises(ValueError, match="Unsafe posting"):
        normalize("123", "Engineer", [], "", url)


def test_normalizer_preserves_legacy_http_and_sanitizes_markup():
    posting = normalize(
        "123",
        "Engineer",
        [],
        '<svg><script>discard()</script></svg><p onclick="discard()">Job</p>'
        '<a href="data:text/plain,a">Text</a><a href="https://example.com">Site</a>',
        "http://example.com/job",
    )
    assert posting.posting_url == "http://example.com/job"
    assert posting.description_html == (
        '<p>Job</p><a rel="noopener noreferrer nofollow">Text</a>'
        '<a href="https://example.com" rel="noopener noreferrer nofollow">Site</a>'
    )
