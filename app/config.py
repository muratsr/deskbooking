from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Desk Booking"
    secret_key: str = "dev-secret-change-me"
    timezone: str = "UTC"
    booking_cutoff_hour_local: int = 8
    database_url: str = "sqlite:///./deskbooking.db"

    model_config = SettingsConfigDict(env_file=".env", env_prefix="DESKBOOKING_")


settings = Settings()
