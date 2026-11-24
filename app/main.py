import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.db import init_db, list_sections_with_counts

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def create_app(db_path):
    init_db(db_path)
    app = FastAPI()
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        sections = list_sections_with_counts(db_path)
        return templates.TemplateResponse(
            request=request, name="index.html", context={"sections": sections}
        )

    return app


app = create_app(os.environ.get("EPSILON_DB", "app.db"))
