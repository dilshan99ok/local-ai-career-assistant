"""Test-only API used for browser verification with a disposable database."""

from __future__ import annotations

from app.config import Settings
from app.job_intake import FetchError
from app.main import create_app


SYNTHETIC_POSTING = """
<html><head><script type="application/ld+json">
{"@type":"JobPosting","title":"Network Support Officer",
 "hiringOrganization":{"name":"Synthetic Health"},
 "jobLocation":{"address":{"addressLocality":"Sydney","addressRegion":"NSW","addressCountry":"Australia"}},
 "description":"<p>Support network services and hospital users.</p><p>Maintain clear incident records.</p>"}
</script></head><body><h1>Network Support Officer</h1></body></html>
"""


class BrowserFixtureFetcher:
    def fetch(self, url: str) -> tuple[str, str]:
        if "success.example.test" in url:
            return url, SYNTHETIC_POSTING
        raise FetchError("URL_RETRIEVAL_FAILED", "The synthetic job page could not be retrieved.")


settings = Settings.from_environment()
app = create_app(settings, intake_fetcher=BrowserFixtureFetcher())
