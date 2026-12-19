"""NASA GPM IMERG Early (V07, half-hourly) provider for the rainfall adapter.

The granule list is anonymous (CMR); data needs an Earthdata Login bearer token, an
authorised "NASA GESDISC DATA ARCHIVE" app and the accepted GES DISC EULA.
"""

import os
from datetime import datetime

import pandas as pd

from floodlens.ingest.rain import MissingCredentials


def _token() -> str:
    token = os.environ.get("EARTHDATA_TOKEN")
    if not token:
        raise MissingCredentials("EARTHDATA_TOKEN is not set")
    return token


def fetch(since: datetime) -> pd.DataFrame:
    """AOI cells for every half-hour that ended after `since` (rain_mm = mm/h x 0.5)."""
    _token()
    # Reader (OPeNDAP AOI subset or HDF5) is chosen on the first authorised call: PRD §14.
    raise NotImplementedError("IMERG reader pending GES DISC access (EULA 403)")
