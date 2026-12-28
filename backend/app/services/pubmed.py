"""PubMed E-utilities: find systematic reviews and meta-analyses and fetch their abstracts.

Abstracts are data: they go into clearly marked fields in prompts and are never obeyed.
"""

import logging
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass

import httpx

from app import config
from app.config import settings

log = logging.getLogger("gymbro.pubmed")

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
MAX_STUDIES = 6
MIN_STUDIES = 2
YEARS = 10
TIMEOUT = 30


class NotEnoughStudies(Exception):
    pass


@dataclass
class Study:
    pmid: str
    title: str
    journal: str
    year: str
    abstract: str

    @property
    def url(self) -> str:
        return f"https://pubmed.ncbi.nlm.nih.gov/{self.pmid}/"

    def to_dict(self) -> dict:
        return {**asdict(self), "url": self.url}


def _params(extra: dict) -> dict:
    params = {"db": "pubmed", "tool": "gymbro", **extra}
    if settings.ncbi_email:
        params["email"] = settings.ncbi_email
    return params


def _get(client: httpx.Client, path: str, params: dict) -> httpx.Response:
    for attempt in (1, 2):
        try:
            r = client.get(BASE + path, params=_params(params), timeout=TIMEOUT)
            if r.status_code == 200:
                return r
            log.warning("PubMed %s attempt %d: HTTP %s", path, attempt, r.status_code)
        except httpx.TransportError as exc:
            log.warning("PubMed %s attempt %d: %s", path, attempt, type(exc).__name__)
    raise RuntimeError(f"PubMed {path} failed")


def search_term(query: str) -> str:
    year = config.today_ist().year
    return (
        f"({query}) AND (systematic review[pt] OR meta-analysis[pt]) AND english[la] "
        f'AND ("{year - YEARS}/01/01"[dp] : "{year}/12/31"[dp]) NOT retracted publication[pt]'
    )


def parse_articles(xml_text: str) -> list[Study]:
    studies = []
    for article in ET.fromstring(xml_text).iter("PubmedArticle"):
        types = {t.text for t in article.iter("PublicationType")}
        if "Retracted Publication" in types:
            continue
        pmid = article.findtext("MedlineCitation/PMID", "").strip()
        art = article.find("MedlineCitation/Article")
        if not pmid or art is None:
            continue
        parts = []
        for node in art.iter("AbstractText"):
            text = "".join(node.itertext()).strip()
            if text:
                label = node.get("Label")
                parts.append(f"{label}: {text}" if label else text)
        if not parts:
            continue
        year = art.findtext("Journal/JournalIssue/PubDate/Year") or (
            art.findtext("Journal/JournalIssue/PubDate/MedlineDate") or ""
        )[:4]
        studies.append(Study(
            pmid=pmid,
            title="".join(art.find("ArticleTitle").itertext()).strip() if art.find("ArticleTitle") is not None else "",
            journal=(art.findtext("Journal/Title") or art.findtext("Journal/ISOAbbreviation") or "").strip(),
            year=year,
            abstract=" ".join(parts),
        ))
    return studies


def find_studies(query: str) -> list[Study]:
    """Up to 6 recent English systematic reviews or meta-analyses with abstracts. Raises if fewer than 2."""
    with httpx.Client() as client:
        found = _get(client, "esearch.fcgi", {
            "term": search_term(query), "retmax": MAX_STUDIES * 2, "sort": "relevance", "retmode": "json",
        }).json()
        ids = found.get("esearchresult", {}).get("idlist", [])
        if len(ids) < MIN_STUDIES:
            raise NotEnoughStudies(f"PubMed found {len(ids)} reviews")
        xml_text = _get(client, "efetch.fcgi", {"id": ",".join(ids), "retmode": "xml"}).text
    studies = parse_articles(xml_text)[:MAX_STUDIES]
    if len(studies) < MIN_STUDIES:
        raise NotEnoughStudies(f"Only {len(studies)} reviews have abstracts")
    return studies
