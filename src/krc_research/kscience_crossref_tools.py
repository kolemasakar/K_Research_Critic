"""Opt-in Crossref metadata-only ResearchAgent toolset; no publisher requests."""
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import json
import re

from tools import FetchedDocument, SearchHit

from .doi_provenance import normalize_doi
from .kscience_report_assembly import need
from .kscience_research_worker import run_baseline_report

PROVIDER_ID = "crossref-public-metadata"
ENDPOINT = "https://api.crossref.org/v1/works"
MAX_RESPONSE = 512 * 1024
MAX_QUERY_BYTES = 4096
MAX_ROWS = 8


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_public_json(parameters):
    # This is the only network boundary: a TLS GET to this fixed Crossref path.
    request = Request(ENDPOINT + "?" + urlencode(parameters), headers={
        "Accept": "application/json", "Accept-Encoding": "identity",
        "User-Agent": "KRC-research-metadata/1.0",
    }, method="GET")
    with build_opener(ProxyHandler({}), _NoRedirect()).open(request, timeout=8) as response:
        need(response.status == 200 and response.headers.get_content_type() == "application/json"
             and response.headers.get("Content-Encoding", "identity") == "identity",
             "CROSSREF_RESPONSE")
        raw = response.read(MAX_RESPONSE + 1)
    need(0 < len(raw) <= MAX_RESPONSE, "CROSSREF_RESPONSE_SIZE")
    return json.loads(raw.decode("utf-8"))


def _safe_title(raw):
    if type(raw) is not list or not raw or type(raw[0]) is not str:
        return None
    result = " ".join(raw[0].split()).translate(str.maketrans("[]<>`", "()()\u0027"))
    return result if 0 < len(result) <= 500 and result.isprintable() else None


class CrossrefMetadataTools:
    def __init__(self, *, read_json=_read_public_json):
        self._read_json = read_json
        self._cache = {}
        self._searched = False

    def web_search(self, query, *, limit):
        need(not self._searched and type(query) is str and bool(query.strip()) and
             len(query.encode("utf-8")) <= MAX_QUERY_BYTES and
             type(limit) is int and 1 <= limit <= MAX_ROWS, "CROSSREF_SEARCH_SCOPE")
        self._searched = True
        response = self._read_json({
            "query.bibliographic": query, "rows": limit, "select": "DOI,title",
        })
        need(type(response) is dict and response.get("status") == "ok" and
             response.get("message-type") == "work-list" and
             type(response.get("message")) is dict, "CROSSREF_RESPONSE")
        items = response["message"].get("items")
        need(type(items) is list and len(items) <= limit, "CROSSREF_RESULT_LIMIT")
        cache = {}
        for item in items:
            need(type(item) is dict, "CROSSREF_ITEM")
            title = _safe_title(item.get("title"))
            raw_doi = item.get("DOI")
            if not title or type(raw_doi) is not str or len(raw_doi) > 300:
                continue
            try:
                doi = normalize_doi(raw_doi)
            except ValueError:
                continue
            if not re.fullmatch(r"10\.[0-9]{4,9}/[!-~]+", doi):
                continue
            url = "https://doi.org/" + quote(doi, safe="/")
            prior = cache.setdefault(url, title)
            need(prior == title, "CROSSREF_CONFLICTING_METADATA")
        need(not items or bool(cache), "CROSSREF_NO_USABLE_METADATA")
        self._cache = cache
        return [SearchHit(url=url, title=title) for url, title in cache.items()]

    def web_fetch(self, url):
        # This is a cache lookup, not a DOI resolver call. Never treat
        # provider metadata, snippets or abstracts as inspected article text.
        need(type(url) is str and url in self._cache, "CROSSREF_ARTICLE_NOT_FOUND")
        return FetchedDocument(url=url, title=self._cache[url], content="")


def run_crossref_report(request, *, trusted_rid, approved_request_sha256,
                        claim_execution, can_continue, read_json=_read_public_json):
    """Only invoke with consent explicitly allowing this question to reach Crossref."""
    return run_baseline_report(
        request, trusted_rid=trusted_rid, approved_request_sha256=approved_request_sha256,
        free_tools=CrossrefMetadataTools(read_json=read_json),
        claim_execution=claim_execution, can_continue=can_continue,
        provider_id=PROVIDER_ID, metadata_only=True,
    )
