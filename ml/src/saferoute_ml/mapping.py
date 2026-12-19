"""Authoritative IRC:53-2012 / PMC12686657 Table 3 encodings & train-serve mappers.

Source of truth:
    Paper: "A methodological framework for road accident severity prediction for
            indian highways using machine learning models" (PMCID: PMC12686657), Table tbl0003.
    Dataset: Zenodo 10.5281/zenodo.16946653 (ETP_4_New_Data_Accidents.csv).
    Severity verification: Zenodo 10.5281/zenodo.7773156 (casualty columns cross-check).
"""

from __future__ import annotations

import math
from typing import Any, Literal

AreaType = Literal["urban", "rural_highway", "unknown"]
RoadFeature = Literal[
    "single_lane",
    "two_lane",
    "three_plus_undivided",
    "four_plus_divided",
    "unknown",
]
RoadCondition = Literal[
    "straight",
    "slight_curve",
    "sharp_curve",
    "flat",
    "gentle_incline",
    "steep_incline",
    "hump",
    "dip",
    "unknown",
]
WeatherCondition = Literal[
    "clear",
    "fog_mist",
    "cloudy",
    "rain_light",
    "rain_heavy",
    "wind_dust",
    "extreme_heat_cold",
    "other",
    "unknown",
]
VehicleCategory = Literal[
    "two_wheeler",
    "car",
    "heavy_vehicle",
    "other_vru",
    "unknown",
]
VehicleSubtype = Literal[
    "car_jeep",
    "suv",
    "bus",
    "minibus",
    "truck",
    "two_wheeler",
    "three_wheeler",
    "cycle",
    "pedestrian",
    "tractor",
    "unknown",
    "animal",
    "objects",
    "lcv",
    "mav",
]

# Raw codebooks from PMC12686657 Table tbl0003
SEVERITY_LABELS: dict[int, str] = {
    1: "Fatal",
    2: "Grievous Injury",
    3: "Minor Injury",
    4: "No Injury",
}

DAY_OF_WEEK_LABELS: dict[int, str] = {
    1: "Sunday",
    2: "Monday",
    3: "Tuesday",
    4: "Wednesday",
    5: "Thursday",
    6: "Friday",
    7: "Saturday",
}

AREA_TYPE_RAW: dict[str, AreaType] = {
    "1": "urban",
    "2": "rural_highway",
    "3": "unknown",
}

ROAD_FEATURE_RAW: dict[str, RoadFeature] = {
    "1": "single_lane",
    "2": "two_lane",
    "3": "three_plus_undivided",
    "4": "four_plus_divided",
}

ROAD_CONDITION_RAW: dict[str, RoadCondition] = {
    "1": "straight",
    "2": "slight_curve",
    "3": "sharp_curve",
    "4": "flat",
    "5": "gentle_incline",
    "6": "steep_incline",
    "7": "hump",
    "8": "dip",
}

WEATHER_RAW: dict[str, WeatherCondition] = {
    "1": "clear",
    "2": "fog_mist",
    "3": "cloudy",
    "4": "rain_light",
    "5": "rain_heavy",
    "6": "rain_heavy",  # Hail/sleet -> grouped with severe precipitation
    "7": "other",  # Snow (n=7, rare on Indian NH corridors)
    "8": "wind_dust",  # Strong wind
    "9": "wind_dust",  # Dust storm
    "10": "extreme_heat_cold",  # Very hot
    "11": "extreme_heat_cold",  # Very cold
    "12": "other",  # Other extraordinary weather
}

VEHICLE_RAW: dict[str, VehicleCategory] = {
    "1": "car",  # Car/Jeep/Van
    "2": "car",  # SUV
    "3": "heavy_vehicle",  # Bus
    "4": "heavy_vehicle",  # Mini Bus
    "5": "heavy_vehicle",  # Truck
    "6": "two_wheeler",  # Two Wheeler
    "7": "other_vru",  # Three Wheeler
    "8": "other_vru",  # Cycle
    "9": "other_vru",  # Pedestrian
    "10": "heavy_vehicle",  # Tractor
    "11": "unknown",  # Unknown
    "12": "other_vru",  # Animal
    "13": "other_vru",  # Objects
    "14": "heavy_vehicle",  # LCV
    "15": "heavy_vehicle",  # MAV
}

VEHICLE_SUBTYPE_RAW: dict[str, VehicleSubtype] = {
    "1": "car_jeep",
    "2": "suv",
    "3": "bus",
    "4": "minibus",
    "5": "truck",
    "6": "two_wheeler",
    "7": "three_wheeler",
    "8": "cycle",
    "9": "pedestrian",
    "10": "tractor",
    "11": "unknown",
    "12": "animal",
    "13": "objects",
    "14": "lcv",
    "15": "mav",
}

DEFAULT_SUBTYPE_BY_CATEGORY: dict[str, VehicleSubtype] = {
    "two_wheeler": "two_wheeler",
    "car": "car_jeep",
    "heavy_vehicle": "truck",
    "other_vru": "pedestrian",
    "unknown": "unknown",
}

# v1 pre-incident features (kept intact for v1 backward compatibility)
PRE_INCIDENT_CATEGORICAL: list[str] = [
    "area_type",
    "road_feature",
    "road_condition",
    "weather_condition",
    "vehicle_category",
]

PRE_INCIDENT_NUMERIC: list[str] = [
    "hour_sin",
    "hour_cos",
    "is_night_or_twilight",
    "day_of_week",
    "is_weekend",
]

# v2 leak-free domain-engineered pre-incident features
V2_CATEGORICAL_OHE: list[str] = [
    "area_type",
    "road_feature",
    "road_condition",
    "weather_condition",
    "vehicle_category",
    "time_bucket",
]

V2_CATEGORICAL_TE: list[str] = [
    "vehicle_subtype",
    "veh_x_road",
    "veh_x_night",
    "cond_x_weather",
]

V2_NUMERIC: list[str] = [
    "hour_sin",
    "hour_cos",
    "month_sin",
    "month_cos",
    "month_missing_flag",
    "is_night_or_twilight",
    "is_late_night",
    "is_rush_hour",
    "day_of_week",
    "is_weekend",
    "is_monsoon",
    "is_winter_fog_season",
    "vehicle_unknown_flag",
    "weather_adverse_flag",
    "is_vulnerable_user",
]

V2_ALL_FEATURES: list[str] = V2_CATEGORICAL_OHE + V2_CATEGORICAL_TE + V2_NUMERIC

# Columns strictly forbidden from entering training or serving features
FORBIDDEN_LEAKAGE_COLUMNS: set[str] = {
    "Causes_D",
    "Causes_D1",
    "Causes_D2",
    "Causes_D3",
    "Causes_D4",
    "Causes_D5",
    "Vehicle_Type_Involved_J_V2",
    "Vehicle_Type_Involved_J_V3",
    "Vehicle_Type_Involved_J_V4",
    "Nature_of_Accident_B1",
    "Nature_of_Accident_B2",
    "Nature_of_Accident_B3",
    "Accident_Location_A_Chainage_km",
    "Accident_Location_A_Chainage_km_RoadSide",
    "Date",
    "Number_of_Vehicles",
    "Number_of_Casualties",
    "Number_of_Casualties_Fatel",
    "Number_of_Casualties_GrievousInjury",
    "Number_of_Casualties_MinorInjury",
    "Number_of_Casualties_NotInjured",
    "Classification_of_Accident_C1",
    "Classification_of_Accident_C2",
    "Classification_of_Accident_C3",
    "Accident_Severity_C",
    "severity_code",
    "is_high_severity",
    "severity_3class",
    "corridor_group",
    "spatial_block_id",
}

NHAI_IN_DOMAIN_HIGHWAY_CLASSES: set[str] = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
}

FEATURE_DISPLAY_NAMES: dict[str, str] = {
    "area_type": "Area Type (Urban vs Rural Highway)",
    "road_feature": "Road Cross-Section / Lane Configuration",
    "road_condition": "Road Geometry / Alignment",
    "weather_condition": "Weather Condition",
    "vehicle_category": "Vehicle Category",
    "vehicle_subtype": "Vehicle Subtype",
    "veh_x_road": "Vehicle × Road Type Interaction",
    "veh_x_night": "Vehicle × Night-Time Interaction",
    "cond_x_weather": "Road Alignment × Weather Interaction",
    "time_bucket": "Time-of-Day Window",
    "time_of_day": "Time of Day (Cyclic)",
    "hour_sin": "Time of Day (Cyclic)",
    "hour_cos": "Time of Day (Cyclic)",
    "season_month": "Month / Season (Cyclic)",
    "month_sin": "Month / Season (Cyclic)",
    "month_cos": "Month / Season (Cyclic)",
    "month_missing_flag": "Missing Month Indicator",
    "is_night_or_twilight": "Night / Low-Light Window",
    "is_late_night": "Late Night (22:00–04:59)",
    "is_rush_hour": "Peak Rush-Hour Window",
    "day_of_week": "Day of Week",
    "is_weekend": "Weekend Travel",
    "is_monsoon": "Monsoon Season (Jun–Sep)",
    "is_winter_fog_season": "Winter Fog Season (Nov–Jan)",
    "vehicle_unknown_flag": "Unknown Vehicle Type Flag",
    "weather_adverse_flag": "Adverse Weather Flag",
    "is_vulnerable_user": "Vulnerable Road User (2W/3W/Cycle/Ped)",
}


def default_subtype_for_category(vehicle_category: str) -> VehicleSubtype:
    return DEFAULT_SUBTYPE_BY_CATEGORY.get(vehicle_category, "unknown")


def compute_time_bucket(hour: int) -> str:
    if hour <= 4:
        return "late_night"
    if hour <= 7:
        return "dawn"
    if hour <= 11:
        return "morning_rush"
    if hour <= 16:
        return "midday"
    if hour <= 20:
        return "evening_rush"
    return "night"


def build_feature_row(
    *,
    area_type: str,
    road_feature: str,
    road_condition: str,
    weather_condition: str,
    vehicle_category: str,
    hour: int,
    day_of_week: int,
    month: int | None = None,
    vehicle_subtype: str | None = None,
) -> dict[str, Any]:
    """Build a canonical v2 pre-incident feature dict (100% train-serve parity)."""
    subtype = vehicle_subtype or default_subtype_for_category(vehicle_category)
    hour_rad = 2.0 * math.pi * (hour / 24.0)
    is_night = 1 if (hour >= 18 or hour < 6) else 0
    is_late_night = 1 if (hour >= 22 or hour <= 4) else 0
    is_rush_hour = 1 if (7 <= hour <= 10 or 17 <= hour <= 20) else 0
    is_weekend = 1 if day_of_week in {1, 7} else 0

    if month is not None and 1 <= month <= 12:
        month_rad = 2.0 * math.pi * (month / 12.0)
        month_sin = math.sin(month_rad)
        month_cos = math.cos(month_rad)
        month_missing_flag = 0
        is_monsoon = 1 if month in {6, 7, 8, 9} else 0
        is_winter_fog = 1 if month in {11, 12, 1} else 0
    else:
        month_sin = 0.0
        month_cos = 0.0
        month_missing_flag = 1
        is_monsoon = 0
        is_winter_fog = 0

    return {
        "area_type": area_type,
        "road_feature": road_feature,
        "road_condition": road_condition,
        "weather_condition": weather_condition,
        "vehicle_category": vehicle_category,
        "time_bucket": compute_time_bucket(hour),
        "vehicle_subtype": subtype,
        "veh_x_road": f"{vehicle_category}__{road_feature}",
        "veh_x_night": f"{vehicle_category}__{is_night}",
        "cond_x_weather": f"{road_condition}__{weather_condition}",
        "hour_sin": math.sin(hour_rad),
        "hour_cos": math.cos(hour_rad),
        "month_sin": month_sin,
        "month_cos": month_cos,
        "month_missing_flag": month_missing_flag,
        "is_night_or_twilight": is_night,
        "is_late_night": is_late_night,
        "is_rush_hour": is_rush_hour,
        "day_of_week": day_of_week,
        "is_weekend": is_weekend,
        "is_monsoon": is_monsoon,
        "is_winter_fog_season": is_winter_fog,
        "vehicle_unknown_flag": 1 if subtype == "unknown" else 0,
        "weather_adverse_flag": 0 if weather_condition in {"clear", "cloudy", "unknown"} else 1,
        "is_vulnerable_user": 1 if subtype in {"two_wheeler", "three_wheeler", "cycle", "pedestrian"} else 0,
    }


def map_osm_to_ml_features(
    *,
    highway_class: str | None,
    lanes: int | None = None,
    is_divided: bool | None = None,
    curvature_deg_per_100m: float | None = None,
    gradient_pct: float | None = None,
    is_urban: bool | None = None,
) -> dict[str, str]:
    """Map real OSM road attributes to canonical SafeRoute ML feature values.

    Never fabricates a safe default when OSM attributes are missing; returns 'unknown'.
    """
    if is_urban is True:
        area_type: AreaType = "urban"
    elif is_urban is False:
        area_type = "rural_highway"
    else:
        area_type = "unknown"

    road_feature: RoadFeature = "unknown"
    if lanes is not None and lanes >= 4 and (is_divided is True or highway_class in {"motorway", "trunk"}):
        road_feature = "four_plus_divided"
    elif lanes is not None and lanes >= 3:
        road_feature = "three_plus_undivided" if is_divided is False else "four_plus_divided"
    elif lanes == 2:
        road_feature = "two_lane"
    elif lanes == 1:
        road_feature = "single_lane"
    elif highway_class in {"motorway", "motorway_link"}:
        road_feature = "four_plus_divided"
    elif highway_class in {"trunk", "primary"} and is_divided is True:
        road_feature = "four_plus_divided"

    road_condition: RoadCondition = "unknown"
    if curvature_deg_per_100m is not None:
        if curvature_deg_per_100m >= 35.0:
            road_condition = "sharp_curve"
        elif curvature_deg_per_100m >= 12.0:
            road_condition = "slight_curve"
        elif gradient_pct is not None and abs(gradient_pct) >= 6.0:
            road_condition = "steep_incline"
        elif gradient_pct is not None and abs(gradient_pct) >= 3.0:
            road_condition = "gentle_incline"
        else:
            road_condition = "straight"

    return {
        "area_type": area_type,
        "road_feature": road_feature,
        "road_condition": road_condition,
    }


def map_open_meteo_to_weather(
    *,
    weather_code: int | None,
    rain_mm: float | None = None,
    visibility_m: float | None = None,
    wind_kph: float | None = None,
    temp_c: float | None = None,
) -> WeatherCondition:
    """Map live Open-Meteo WMO weather telemetry into canonical ML weather categories."""
    if weather_code is None and rain_mm is None and visibility_m is None:
        return "unknown"

    if rain_mm is not None:
        if rain_mm >= 4.0:
            return "rain_heavy"
        if rain_mm > 0.2:
            return "rain_light"

    if visibility_m is not None and visibility_m < 1000:
        return "fog_mist"

    if weather_code is not None:
        if weather_code == 0:
            if temp_c is not None and (temp_c >= 39.0 or temp_c <= 8.0):
                return "extreme_heat_cold"
            return "clear"
        if weather_code in {1, 2, 3}:
            return "cloudy"
        if weather_code in {45, 48}:
            return "fog_mist"
        if weather_code in {51, 53, 55, 56, 57, 61, 80}:
            return "rain_light"
        if weather_code in {63, 65, 66, 67, 81, 82, 95, 96, 99}:
            return "rain_heavy"
        if weather_code in {71, 73, 75, 77, 85, 86}:
            return "other"

    if wind_kph is not None and wind_kph >= 45.0:
        return "wind_dust"

    return "unknown"
