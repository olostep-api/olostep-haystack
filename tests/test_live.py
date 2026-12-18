# SPDX-License-Identifier: Apache-2.0
"""Live tests against the real Olostep API.

They run only when OLOSTEP_API_KEY is set: `pytest -m live`. CI runs them on a weekly
schedule, on manual dispatch and before every release (see .github/workflows/live.yml).
A full run uses roughly 50 credits.
"""

import asyncio
import os

import pytest
from haystack import Document, Pipeline
from haystack.utils import Secret

from haystack_integrations.components.websearch.olostep import (
    OlostepAnswer,
    OlostepBatchScraper,
    OlostepCrawler,
    OlostepError,
    OlostepMapper,
    OlostepScraper,
    OlostepWebSearch,
)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("OLOSTEP_API_KEY"), reason="OLOSTEP_API_KEY is not set"),
]

# toscrape.com is a public sandbox built for scraping tests.
JS_SITE = "https://quotes.toscrape.com"
STATIC_PAGE = f"{JS_SITE}/"


def _assert_documents(docs, minimum=1):
    assert len(docs) >= minimum
    for doc in docs:
        assert isinstance(doc, Document)
        assert doc.content
        assert doc.meta["url"].startswith("http")


def test_web_search():
    out = OlostepWebSearch(top_k=3).run("Haystack LLM framework by deepset")
    assert out["links"]
    assert all(link.startswith("http") for link in out["links"])
    assert out["documents"]


def test_scraper_markdown_and_text():
    docs = OlostepScraper(raise_on_failure=True).run([STATIC_PAGE])["documents"]
    _assert_documents(docs)
    assert "Albert Einstein" in docs[0].content

    text = OlostepScraper(output_format="text", raise_on_failure=True).run([STATIC_PAGE])["documents"]
    assert "Albert Einstein" in text[0].content


def test_scraper_renders_javascript():
    docs = OlostepScraper(raise_on_failure=True).run([f"{JS_SITE}/js/"])["documents"]
    _assert_documents(docs)
    # The quotes on /js/ are added by JavaScript, so they only appear when the page is rendered.
    assert "Einstein" in docs[0].content


def test_scraper_async():
    docs = asyncio.run(OlostepScraper(raise_on_failure=True).run_async([STATIC_PAGE]))["documents"]
    _assert_documents(docs)


def test_answer_text():
    out = OlostepAnswer().run("What is the capital of France? Answer with one word.")
    assert "paris" in str(out["answer"]).lower()


def test_answer_structured():
    out = OlostepAnswer(json_format={"capital": ""}).run("What is the capital of France?")
    assert isinstance(out["answer"], dict)
    assert "paris" in str(out["answer"]).lower()


def test_mapper():
    links = OlostepMapper(top_n=5, timeout=300).run(JS_SITE)["links"]
    assert links
    assert all(link.startswith("http") for link in links)


def test_mapper_feeds_scraper_in_a_pipeline():
    pipeline = Pipeline()
    pipeline.add_component("mapper", OlostepMapper(top_n=2, timeout=300))
    pipeline.add_component("scraper", OlostepScraper())
    pipeline.connect("mapper.links", "scraper.urls")
    out = pipeline.run({"mapper": {"url": JS_SITE}})
    _assert_documents(out["scraper"]["documents"])


def test_crawler():
    docs = OlostepCrawler(max_pages=2, poll_interval=3).run(JS_SITE)["documents"]
    _assert_documents(docs)
    assert all(doc.meta["crawl_id"] for doc in docs)


def test_batch_scraper():
    docs = OlostepBatchScraper(poll_interval=10, wait_timeout=900).run([STATIC_PAGE, f"{JS_SITE}/js/"])["documents"]
    _assert_documents(docs)


def test_bad_key_raises_readable_error():
    with pytest.raises(OlostepError):
        OlostepScraper(api_key=Secret.from_token("invalid-key"), raise_on_failure=True).run([STATIC_PAGE])
