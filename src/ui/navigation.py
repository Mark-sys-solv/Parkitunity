"""Google Maps route links.

AI use: This file was created with the help of Claude Code (Anthropic).
AI was used to implement Google Maps route links based on the
official Maps URLs documentation, without requiring an API key.

Uses the documented "Maps URLs" format, which needs no API key:
https://developers.google.com/maps/documentation/urls/get-started#directions-action
"""

from urllib.parse import urlencode

from src.models import Location

GOOGLE_MAPS_DIRECTIONS = "https://www.google.com/maps/dir/"


def google_maps_url(destination: Location, travelmode: str, origin: Location | None = None) -> str:
    """Directions link, e.g. ``…/maps/dir/?api=1&origin=47.41,8.54&destination=…&travelmode=transit``.

    Args:
        destination: Where the route ends.
        travelmode: "driving", "transit", "walking" or "bicycling".
        origin: Start of the route. Without it, Google Maps starts at the
            user's current position.

    Returns:
        The link.
    """
    params = {"api": "1"}
    if origin is not None:
        params["origin"] = f"{origin.lat},{origin.lon}"
    params["destination"] = f"{destination.lat},{destination.lon}"
    params["travelmode"] = travelmode
    return GOOGLE_MAPS_DIRECTIONS + "?" + urlencode(params)
