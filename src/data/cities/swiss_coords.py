"""Convert Swiss map coordinates (LV95, EPSG:2056) to GPS coordinates (WGS84).

AI use: written with the help of Claude Code Opus 5.5 (Anthropic) on 2026-12-03.

Swiss geodata often uses LV95 coordinates in metres, e.g. (2600000, 1200000)
for the old observatory in Bern. Maps and the rest of the app use WGS84
degrees (latitude, longitude). The formulas below are the "approximate
formulas" published by swisstopo (accurate to about 1 metre, which is plenty
for parking garages):
https://www.swisstopo.admin.ch/en/transformation-calculation-services
"""


def lv95_to_wgs84(east: float, north: float) -> tuple[float, float]:
    """Convert LV95 coordinates in metres to WGS84 degrees.

    Example: ``lv95_to_wgs84(2696905.96, 1261610.92)`` -> about ``(47.4981, 8.7248)`` (Winterthur).

    Args:
        east: LV95 east value in metres (about 2,480,000 to 2,840,000 in Switzerland).
        north: LV95 north value in metres (about 1,070,000 to 1,300,000).

    Returns:
        ``(latitude, longitude)`` in degrees.
    """
    # Shift the origin to Bern and use units of 1000 km, as in the swisstopo formulas.
    y = (east - 2_600_000) / 1_000_000
    x = (north - 1_200_000) / 1_000_000
    # Results in units of 10000 seconds of arc.
    lon = 2.6779094 + 4.728982 * y + 0.791484 * y * x + 0.1306 * y * x * x - 0.0436 * y * y * y
    lat = (16.9023892 + 3.238272 * x - 0.270978 * y * y - 0.002528 * x * x - 0.0447 * y * y * x
           - 0.0140 * x * x * x)
    # 10000 seconds of arc -> degrees (1 degree = 3600 seconds).
    return lat * 100 / 36, lon * 100 / 36
