"""Compatibility entry point for the explicitly approved Greenhouse check."""

from careerradar.domain import Provider
from live_ats import main

if __name__ == "__main__":
    raise SystemExit(main(Provider.GREENHOUSE))
