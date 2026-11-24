import os
import uuid
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import db

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
COOKIE_MAX_AGE = 365 * 24 * 3600


def _set_sid(response, sid):
    response.set_cookie(
        "sid", sid, max_age=COOKIE_MAX_AGE, httponly=True, samesite="lax"
    )


def create_app(db_path):
    db.init_db(db_path)
    app = FastAPI()
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    @app.middleware("http")
    async def sid_middleware(request: Request, call_next):
        sid = request.cookies.get("sid")
        is_new = not sid
        if is_new:
            sid = uuid.uuid4().hex
        request.state.sid = sid
        response = await call_next(request)
        if is_new and not any(
            h.startswith("sid=") for h in response.headers.getlist("set-cookie")
        ):
            _set_sid(response, sid)
        return response

    def render_test(request, groups, selected, error, status_code=200):
        return templates.TemplateResponse(
            request=request,
            name="test.html",
            context={"groups": groups, "selected": selected, "error": error},
            status_code=status_code,
        )

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        with db.session(db_path) as conn:
            sections = db.list_sections_with_counts(conn)
        return templates.TemplateResponse(
            request=request, name="index.html", context={"sections": sections}
        )

    @app.get("/test", response_class=HTMLResponse)
    async def test_page(request: Request):
        with db.session(db_path) as conn:
            groups = db.list_questions_by_section(conn)
        return render_test(request, groups, {}, False)

    @app.post("/test", response_class=HTMLResponse)
    async def test_submit(request: Request):
        form = await request.form()
        with db.session(db_path) as conn:
            answers, valid = db.parse_answers(conn, form)
            if not valid or not answers:
                groups = db.list_questions_by_section(conn)
                return render_test(request, groups, answers, True, status_code=400)
            db.save_attempt(conn, request.state.sid, answers)
        return RedirectResponse("/results", status_code=303)

    @app.get("/results", response_class=HTMLResponse)
    async def results(request: Request):
        sid = request.state.sid
        with db.session(db_path) as conn:
            attempt = db.latest_attempt(conn, sid)
            scores = weak = None
            if attempt:
                scores = db.section_scores(conn, attempt["id"])
                weak = db.weak_tickets(conn, sid, attempt["id"])
        return templates.TemplateResponse(
            request=request,
            name="results.html",
            context={"attempt": attempt, "scores": scores, "weak": weak},
        )

    @app.get("/tickets/{number}", response_class=HTMLResponse)
    async def ticket_page(request: Request, number: int):
        with db.session(db_path) as conn:
            ticket = db.get_ticket(conn, number, request.state.sid)
        if ticket is None:
            raise HTTPException(status_code=404, detail="Билет не найден")
        return templates.TemplateResponse(
            request=request, name="ticket.html", context={"ticket": ticket}
        )

    @app.post("/cards/{card_id}")
    async def mark_card(request: Request, card_id: int, known: str = Form(...)):
        if known not in ("0", "1"):
            raise HTTPException(status_code=400, detail="known must be 0 or 1")
        with db.session(db_path) as conn:
            number = db.set_card_mark(conn, request.state.sid, card_id, int(known))
        if number is None:
            raise HTTPException(status_code=404, detail="Карточка не найдена")
        return RedirectResponse("/tickets/%d" % number, status_code=303)

    @app.post("/reset")
    async def reset():
        response = RedirectResponse("/", status_code=303)
        _set_sid(response, uuid.uuid4().hex)
        return response

    return app


app = create_app(os.environ.get("EPSILON_DB", "app.db"))
