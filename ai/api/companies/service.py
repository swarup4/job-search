from __future__ import annotations

import logging

from config.errors import Invalid
from sources import detect as detection
from sources.detect import Detection
from sources.http import Fetcher

logger = logging.getLogger(__name__)


async def detect(url: str) -> Detection:
    address = detection.public_address(url)
    if address is None:
        raise Invalid("Paste the address of a careers page, such as https://acme.com/careers")
    async with Fetcher() as http:
        found = await detection.detect(address, http)
    logger.info("careers address: %s", found.platform or found.reason)
    return found
