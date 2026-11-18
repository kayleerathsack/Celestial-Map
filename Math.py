
import math


# 1. Convert Right Ascension from hours to degrees
def ra_to_degrees(ra_hours):
    return ra_hours * 15.0


# 2. Calculate Julian Date from UTC date and time
def calculate_julian_date(year, month, day, hour, minute, second):
    if month <= 2:
        year -= 1
        month += 12

    A = math.floor(year / 100)
    B = 2 - A + math.floor(A / 4)

    JD = (
        math.floor(365.25 * (year + 4716))
        + math.floor(30.6001 * (month + 1))
        + day
        + hour / 24
        + minute / 1440
        + second / 86400
        + B
        - 1524.5
    )

    return JD


# 3. Calculate Julian centuries since J2000.0
def calculate_julian_centuries(JD):
    T = (JD - 2451545.0) / 36525.0
    return T


# 4. Calculate Greenwich Mean Sidereal Time
def calculate_gmst(JD):
    T = calculate_julian_centuries(JD)

    GMST = (
        280.46061837
        + 360.98564736629 * (JD - 2451545.0)
        + 0.000387933 * T**2
        - T**3 / 38710000.0
    )

    return GMST % 360.0


# 5. Calculate latitude using the zenith method
def calculate_latitude(declination):
    return declination


# 6. Calculate longitude using the zenith method
def calculate_longitude(ra_degrees, GMST):
    longitude = ra_degrees - GMST

    # Normalize to -180 through +180 degrees
    longitude = (longitude + 180) % 360 - 180

    return longitude


# 7. Convert decimal degrees to degrees, minutes, seconds
def decimal_to_dms(decimal_degrees):
    sign = -1 if decimal_degrees < 0 else 1
    value = abs(decimal_degrees)

    degrees = int(value)
    minutes_float = (value - degrees) * 60
    minutes = int(minutes_float)
    seconds = (minutes_float - minutes) * 60

    return sign * degrees, minutes, seconds


# Example calculation
if __name__ == "__main__":

    # Observation time in UTC
    year = 2026
    month = 11
    day = 16
    hour = 7
    minute = 43
    second = 0

    # Astrometry.net coordinates (degrees)
    RA = 63.448
    Dec = 39.069

    JD = calculate_julian_date(
        year, month, day, hour, minute, second
    )

    T = calculate_julian_centuries(JD)

    GMST = calculate_gmst(JD)

    latitude = calculate_latitude(Dec)
    longitude = calculate_longitude(RA, GMST)

    print("Julian Date:", JD)
    print("Julian Centuries:", T)
    print("GMST:", GMST, "degrees")
    print("Latitude:", latitude, "degrees")
    print("Longitude:", longitude, "degrees")
