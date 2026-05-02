from datetime import datetime
from pydantic import BaseModel
from typing import Optional


class PersonnelBase(BaseModel):
    name: str
    phone: str
    avatar: str = ""
    is_checked_in: bool = False


class PersonnelCreate(PersonnelBase):
    pass


class PersonnelResponse(PersonnelBase):
    id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class PersonnelWithWeather(PersonnelResponse):
    latest_city: Optional[str] = None
    weather_info: Optional[dict] = None


class LocationReportBase(BaseModel):
    personnel_id: int
    address: str


class LocationReportCreate(LocationReportBase):
    pass


class LocationReportResponse(LocationReportBase):
    id: int
    latitude: float
    longitude: float
    city: str
    weather_info: dict
    created_at: datetime
    personnel: Optional[PersonnelResponse] = None

    model_config = {"from_attributes": True}


class WeatherAlertResponse(BaseModel):
    id: int
    personnel_id: int | None = None
    personnel_name: str = ""
    location_report_id: int | None = None
    alert_type: str = "weather"
    earthquake_event_id: int | None = None
    level: str
    temperature_change: str = ""
    weather_change: str = ""
    message: str
    sent_sms: bool = False
    created_at: datetime

    model_config = {"from_attributes": True}


class PaginatedAlertsResponse(BaseModel):
    items: list[WeatherAlertResponse]
    total: int
    page: int
    page_size: int


class ManualWeatherCheck(BaseModel):
    personnel_id: int


class VehicleResponse(BaseModel):
    id: int
    plate: str
    vehicle_type: str = ""
    driver_name: str = ""
    driver_phone: str = ""
    is_reporting: bool = False
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class VehicleWithTrack(VehicleResponse):
    latest_lat: Optional[float] = None
    latest_lng: Optional[float] = None


class DashboardSummary(BaseModel):
    total_personnel: int = 0
    checked_in_count: int = 0
    total_vehicles: int = 0
    reporting_vehicles: int = 0
    today_alerts: int = 0
    today_eq_alerts: int = 0
    alert_by_level: dict = {}
    cities_weather: list = []
    recent_alerts: list = []
    last_weather_update: Optional[str] = None
    latest_earthquake: Optional[dict] = None
