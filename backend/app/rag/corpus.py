"""The corpus allowlist — the single source of truth for what may be loaded.

PRD §5: only these pages may be fetched. Internal links on these pages must
never be followed. Anything not listed here is rejected downstream.
"""

from dataclasses import dataclass

AMC_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"


@dataclass(frozen=True)
class Scheme:
    scheme_id: str
    scheme_name: str
    aliases: tuple[str, ...]
    url: str
    # Guard against Groww re-pointing a slug at a different scheme.
    title_must_contain: str = ""


CORPUS: tuple[Scheme, ...] = (
    Scheme(
        scheme_id="amc",
        scheme_name="HDFC Mutual Fund (AMC Overview)",
        aliases=("hdfc mutual fund", "hdfc amc", "fund house", "amc"),
        url=AMC_URL,
    ),
    Scheme(
        scheme_id="large_cap",
        scheme_name="HDFC Large Cap Fund - Direct Growth",
        aliases=("hdfc large cap", "large cap fund", "large cap"),
        url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    ),
    Scheme(
        scheme_id="flexi_cap",
        scheme_name="HDFC Flexi Cap Fund - Direct Plan Growth",
        # The slug still uses the scheme's former name, "HDFC Equity Fund".
        aliases=("hdfc flexi cap", "flexi cap fund", "flexi cap", "hdfc equity fund"),
        url="https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
        title_must_contain="Flexi Cap",
    ),
    Scheme(
        scheme_id="elss",
        scheme_name="HDFC ELSS Tax Saver - Direct Plan Growth",
        aliases=("hdfc elss", "elss tax saver", "elss", "tax saver", "tax saving fund"),
        url="https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    ),
    Scheme(
        scheme_id="mid_cap",
        scheme_name="HDFC Mid Cap Fund - Direct Growth",
        aliases=("hdfc mid cap", "mid cap fund", "mid cap", "midcap"),
        url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    ),
)

BY_ID: dict[str, Scheme] = {scheme.scheme_id: scheme for scheme in CORPUS}

ALLOWED_URLS: frozenset[str] = frozenset(scheme.url for scheme in CORPUS)
