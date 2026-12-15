from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Qinggangshu Backend"
    db_path: str = "./data/qinggangshu.db"
    feishu_webhook: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
