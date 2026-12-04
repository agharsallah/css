"""Settings, from the environment (prefix ``BAGCORPUS_``) or a ``.env`` file in the working directory."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from bag_corpus import __version__
from bag_corpus.domain.model import Language


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BAGCORPUS_", env_file=".env", extra="ignore")

    # ---------- site
    base_url: str = "https://www.bag.admin.ch"
    news_api_url: str = "https://d-nsbc-p.admin.ch/v1"
    news_publisher_id: int = 20                  # BAG in the federal news service
    languages: str = "de,fr,it,en"               # subset to collect; the site offers these four
    terms_url: str = "https://www.admin.ch/gov/en/start/terms-and-conditions.html"
    publisher: str = "Federal Office of Public Health FOPH (BAG)"
    # css.ch: the insurer's public pages (private customers by default; sections are path prefixes per language)
    css_base_url: str = "https://www.css.ch"
    css_publisher: str = "CSS Kranken-Versicherung AG"
    css_terms_url: str = "https://www.css.ch/en/about-css/who-we-are/company/css-group/legal-notice.html"
    css_sections: str = "de/privatkunden,fr/clients-prives,it/clienti-privati,en/private-customers"

    # ---------- politeness: one request at a time, at most this many per second, with jitter
    requests_per_second: float = Field(1.0, gt=0, le=5)
    timeout_seconds: float = 30.0
    max_retries: int = 4
    contact: str = ""                            # a URL or address for the site's operators; goes in the User-Agent
    respect_robots: bool = True
    abort_after_consecutive_errors: int = 25     # circuit breaker: the site is down or we are blocked
    max_document_bytes: int = 80_000_000
    document_mime_types: str = (
        "application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,"
        "application/msword,text/plain,text/csv"
    )
    documents_time_budget_minutes: float = 150   # per run; the rest stays pending for the next run
    extract_workers: int = 3                     # processes extracting PDF text (CPU-bound) while downloads go on
    pdf_ocr: bool = False                        # OCR scanned PDFs (needs Tesseract); off: recorded as "empty"
    removed_after_missing_runs: int = 2          # complete sweeps in a row without the page before a tombstone
    news_overlap_days: int = 14                  # press releases re-listed behind the last run (late edits)
    news_backfill_since: str = "2000-01-01"      # first run: list releases since then

    # ---------- storage
    database_url: str = "postgresql://bag_corpus:bag_corpus@127.0.0.1:5432/bag_corpus"
    read_database_url: str | None = None         # the dashboard's (read-only) login; default: database_url
    data_dir: Path = Path("data")                # raw/ (payloads, files), export/ (Markdown tree)
    status_file: Path | None = None              # JSON summary for the Observatory dashboard

    # ---------- retrieval
    qdrant_url: str | None = "http://127.0.0.1:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "bag_corpus"
    embed_model: str = "Xenova/multilingual-e5-large-q8"   # e5-large in int8 (see vectors.CUSTOM_MODELS)
    embed_cache_dir: Path | None = None
    embed_batch_size: int = 32
    embed_group_chunks: int = 128          # chunks of several pages embedded together, sorted by length
    chunk_max_chars: int = 1500
    embed_threads: int | None = None   # ONNX threads; set it to the CPU quota (more threads than cores spin-wait)
    control_jobs: str = ""          # e.g. "pipeline,news": the dashboard can start/stop bagcorpus-<job>.service
    index_time_budget_minutes: float = 240       # per run; a first full embedding on CPU takes several runs

    # ---------- operations
    log_format: str = "console"                  # console | json
    log_level: str = "INFO"
    code_revision: str = ""

    @cached_property
    def language_list(self) -> list[Language]:
        return [Language.parse(x) for x in self.languages.split(",") if x.strip()]

    @cached_property
    def mime_allowlist(self) -> set[str]:
        return {m.strip() for m in self.document_mime_types.split(",") if m.strip()}

    @property
    def user_agent(self) -> str:
        contact = f"; +{self.contact}" if self.contact else ""
        purpose = "research crawler for a health-information assistant; polite, robots.txt"
        return f"bag-corpus/{__version__} ({purpose}{contact})"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def export_dir(self) -> Path:
        return self.data_dir / "export"

    @property
    def control_job_list(self) -> list[str]:
        return [j.strip() for j in self.control_jobs.split(",") if j.strip()]

    @property
    def css_section_list(self) -> list[str]:
        return [x.strip().strip("/") for x in self.css_sections.split(",") if x.strip()]

    @property
    def dashboard_database_url(self) -> str:
        return self.read_database_url or self.database_url
