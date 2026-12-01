"""
Plot a US map and draw a circle around a location.

Input values (from the observation data):
    Julian Date:       2461360.8215277777
    Julian Centuries:  0.26874254696174416
    GMST:              171.14928318792954 deg
    Latitude:          39.069 deg
    Longitude:         -107.70128318792953 deg

Requires: matplotlib, numpy, cartopy  (pip install cartopy)
"""

from datetime import datetime, timedelta, timezone

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
import shapely
from cartopy.geodesic import Geodesic
from cartopy.io import shapereader

# ---------------------------------------------------------------------------
# Input data
# ---------------------------------------------------------------------------
JULIAN_DATE = 2461360.8215277777
JULIAN_CENTURIES = 0.26874254696174416
GMST_DEG = 171.14928318792954
LATITUDE = 39.069
LONGITUDE = -107.70128318792953

MAX_TILT_DEG = 2.5         # how far from straight up the camera may have pointed
KM_PER_DEGREE = 111.2      # distance on the ground for each degree of tilt

# Map views: projection and (west, east, south, north)
VIEWS = {
    "contiguous": (ccrs.LambertConformal(-96, 39, standard_parallels=(33, 45)), (-125, -66.5, 24, 50)),
    "alaska": (ccrs.LambertConformal(-154, 62, standard_parallels=(55, 65)), (-179, -130, 51, 72)),
    "hawaii": (ccrs.LambertConformal(-157, 20, standard_parallels=(15, 25)), (-162, -153, 17, 24)),
}
OUTPUT_FILE = "location_map.png"


def julian_to_utc(jd: float) -> datetime:
    """Convert a Julian Date to a UTC datetime (JD 2440587.5 = 1970-01-01 00:00 UTC)."""
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=round((jd - 2440587.5) * 86400))


def normalize_lon(lon: float) -> float:
    """Wrap a longitude into the range [-180, 180)."""
    return (lon + 180.0) % 360.0 - 180.0


def geodesic_circle(lon: float, lat: float, radius_km: float, n_points: int = 180) -> np.ndarray:
    """Return (lon, lat) points of a true circle of radius_km on the Earth's surface."""
    return np.asarray(
        Geodesic().circle(lon=lon, lat=lat, radius=radius_km * 1000, n_samples=n_points, endpoint=True)
    )


def nearest_us(lon, lat):
    """Return (km to the nearest US land, map view to use). 0 km means inside the US.

    Covers the 50 states and DC, but not territories such as Puerto Rico.
    """
    path = shapereader.natural_earth("50m", "cultural", "admin_0_countries")
    usa = next(r.geometry for r in shapereader.Reader(path).records()
               if r.attributes["ADM0_A3"] == "USA")
    best = None
    for part in usa.geoms:
        edge = np.asarray(shapely.segmentize(part.exterior, 0.1).coords)[:, :2]
        km = np.asarray(Geodesic().inverse((lon, lat), edge))[:, 0].min() / 1000
        if part.contains(shapely.Point(lon, lat)):
            km = 0.0
        if best is None or km < best[0]:
            best = (km, part)
    center = best[1].centroid
    if center.y > 50:
        view = "alaska"
    elif center.x < -150:
        view = "hawaii"
    else:
        view = "contiguous"
    return best[0], view


def make_map() -> None:
    lon = normalize_lon(LONGITUDE)
    lat = LATITUDE
    utc_time = julian_to_utc(JULIAN_DATE)
    radius_km = MAX_TILT_DEG * KM_PER_DEGREE

    distance, view = nearest_us(lon, lat)
    if distance > radius_km:
        raise ValueError(
            f"The result ({lat:.3f}, {lon:.3f}) is {distance:.0f} km from the US, outside the "
            f"{radius_km:.0f} km circle. Check the time, time zone and AM/PM, and how level "
            "the camera was. No map was drawn.")

    projection, (west, east, south, north) = VIEWS[view]
    circle = geodesic_circle(lon, lat, radius_km)

    # Show the whole region and the whole circle
    edge_lon, edge_lat = np.meshgrid(np.linspace(west, east, 30), np.linspace(south, north, 30))
    points = projection.transform_points(
        ccrs.PlateCarree(),
        np.concatenate([edge_lon.ravel(), circle[:, 0]]),
        np.concatenate([edge_lat.ravel(), circle[:, 1]]))[:, :2]
    low, high = points.min(axis=0), points.max(axis=0)
    margin = 0.03 * (high - low)

    fig = plt.figure(figsize=(14, 8.5))
    ax = plt.axes(projection=projection)
    ax.set_xlim(low[0] - margin[0], high[0] + margin[0])
    ax.set_ylim(low[1] - margin[1], high[1] + margin[1])
    # Base map (50m resolution for more detail at US scale)
    ax.add_feature(cfeature.OCEAN.with_scale("50m"), facecolor="#cfe3f3")
    ax.add_feature(cfeature.LAND.with_scale("50m"), facecolor="#efe9dc")
    ax.add_feature(cfeature.LAKES.with_scale("50m"), facecolor="#cfe3f3", edgecolor="#7a9cb8", linewidth=0.3)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), linewidth=0.6, edgecolor="#555555")
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), linewidth=0.8, edgecolor="#666666")
    ax.add_feature(cfeature.STATES.with_scale("50m"), linewidth=0.5, edgecolor="#999999")
    ax.gridlines(draw_labels=False, linewidth=0.3, color="gray", alpha=0.5, linestyle="--")

    # Circle around the location (geodesic, so it stays a true circle on the globe)
    ax.plot(circle[:, 0], circle[:, 1], color="crimson", linewidth=2.5, transform=ccrs.Geodetic())
    ax.fill(circle[:, 0], circle[:, 1], color="crimson", alpha=0.15, transform=ccrs.Geodetic())

    # Location marker + label
    ax.plot(lon, lat, marker="o", markersize=7, color="crimson",
            markeredgecolor="white", markeredgewidth=1.2, transform=ccrs.PlateCarree())
    ax.annotate(f"{abs(lat):.3f}°{'N' if lat >= 0 else 'S'}, {abs(lon):.3f}°{'W' if lon < 0 else 'E'}",
                xy=projection.transform_point(lon, lat, ccrs.PlateCarree()),
                xytext=(0, 16), textcoords="offset points", ha="center",
                fontsize=10, fontweight="bold", color="crimson",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="crimson", alpha=0.85))

    ax.set_title(f"Location at {utc_time:%Y-%m-%d %H:%M:%S} UTC", fontsize=14, pad=12)

    info = (
        f"Julian Date: {JULIAN_DATE:.6f}\n"
        f"Julian Centuries: {JULIAN_CENTURIES:.10f}\n"
        f"GMST: {GMST_DEG:.6f}°\n"
        f"Latitude: {lat:.6f}°\n"
        f"Longitude: {lon:.6f}°\n"
        f"Circle radius: {radius_km:.0f} km ({MAX_TILT_DEG:g}° tilt)"
    )
    ax.text(0.01, 0.02, info, transform=ax.transAxes, fontsize=9, family="monospace",
            va="bottom", bbox=dict(boxstyle="round", fc="white", alpha=0.85))

    plt.tight_layout()
    plt.savefig(OUTPUT_FILE, dpi=150, bbox_inches="tight")
    print(f"Saved map to {OUTPUT_FILE}")
    plt.show()


if __name__ == "__main__":
    make_map()
