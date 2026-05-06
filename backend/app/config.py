import os
from pydantic_settings import BaseSettings

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Settings(BaseSettings):
    amap_api_key: str = ""
    database_url: str = ""
    mysql_host: str = ""
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_db: str = "mappingwisdom_v2"
    sms_account: str = ""
    sms_password: str = ""
    weather_monitor_interval: int = 600
    enable_auto_monitor: bool = True
    qweather_api_host: str = ""
    qweather_api_key: str = ""
    lm_studio_base_url: str = "http://10.62.111.200:1234/v1"
    lm_studio_model: str = "qwen/qwen3.5-9b"

    @property
    def mysql_url(self) -> str:
        if self.database_url:
            return self.database_url
        if self.mysql_host:
            return f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}"
        return f"sqlite:///{os.path.join(_BASE_DIR, 'mappingwisdom.db')}"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
