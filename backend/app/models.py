from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Float, JSON, Boolean, ForeignKey, Index
from sqlalchemy.orm import relationship

from app.database import Base


class Personnel(Base):
    __tablename__ = "personnel"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=False)
    avatar = Column(String(255), default="")
    is_checked_in = Column(Boolean, default=False, comment="今日是否签到")
    created_at = Column(DateTime, default=datetime.now)

    location_reports = relationship("LocationReport", back_populates="personnel", cascade="all, delete-orphan")


class LocationReport(Base):
    __tablename__ = "location_reports"
    __table_args__ = (Index("ix_location_reports_personnel_time", "personnel_id", "created_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    personnel_id = Column(Integer, ForeignKey("personnel.id"), nullable=False)
    address = Column(String(255), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    city = Column(String(50), default="")
    weather_info = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.now)

    personnel = relationship("Personnel", back_populates="location_reports")


class WeatherAlert(Base):
    __tablename__ = "weather_alerts"
    __table_args__ = (Index("ix_weather_alerts_personnel", "personnel_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    personnel_id = Column(Integer, ForeignKey("personnel.id"), nullable=False)
    location_report_id = Column(Integer, ForeignKey("location_reports.id"), nullable=False)
    level = Column(String(20), nullable=False)
    temperature_change = Column(String(50), default="")
    weather_change = Column(String(100), default="")
    message = Column(String(500), default="")
    sent_sms = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)


class WeatherRecord(Base):
    __tablename__ = "weather_records"
    __table_args__ = (Index("ix_weather_records_personnel_time", "personnel_id", "fetched_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    personnel_id = Column(Integer, ForeignKey("personnel.id"), nullable=False)
    city = Column(String(50), default="")
    live_weather = Column(JSON, default=dict)
    forecast = Column(JSON, default=list)
    fetched_at = Column(DateTime, default=datetime.now)


class VehicleWeatherRecord(Base):
    __tablename__ = "vehicle_weather_records"
    __table_args__ = (Index("ix_vehicle_weather_vehicle_time", "vehicle_id", "fetched_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=False)
    city = Column(String(50), default="")
    live_weather = Column(JSON, default=dict)
    forecast = Column(JSON, default=list)
    fetched_at = Column(DateTime, default=datetime.now)

    vehicle = relationship("Vehicle")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    plate = Column(String(20), nullable=False, comment="车牌号")
    vehicle_type = Column(String(50), default="")
    driver_name = Column(String(100), default="")
    driver_phone = Column(String(20), default="")
    is_reporting = Column(Boolean, default=False, comment="是否正在上报GPS")
    created_at = Column(DateTime, default=datetime.now)


class VehicleTrack(Base):
    __tablename__ = "vehicle_tracks"
    __table_args__ = (Index("ix_vehicle_tracks_vehicle_time", "vehicle_id", "recorded_at"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    recorded_at = Column(DateTime, nullable=False, default=datetime.now)

    vehicle = relationship("Vehicle")
