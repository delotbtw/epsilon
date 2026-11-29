import os
import uuid
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db, results

BASE_DIR = Path(__file__).parent
COOKIE_MAX_AGE = 365 * 24 * 3600
DEFAULT_BOOKS_URL = "https://drive.google.com/drive/folders/1ebm7EMnJJaS1R6wVIRDEeIuCDNpHjhzH"
MAX_ID = 2**31
ERROR_MESSAGES = {404: "Не найдено", 403: "Запрещено"}


def plural(n, one, few, many):
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        form = one
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        form = few
    else:
        form = many
    return "%d %s" % (n, form)


def _books_context(request):
    return {"books_url": os.environ.get("EPSILON_BOOKS_URL", DEFAULT_BOOKS_URL)}


templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates"), context_processors=[_books_context]
)
templates.env.filters["plural"] = plural


def _set_sid(response, sid):
    response.set_cookie(
        "sid", sid, max_age=COOKIE_MAX_AGE, httponly=True, samesite="lax"
    )


def _error_page(request, status_code):
    message = ERROR_MESSAGES.get(status_code, "Некорректный запрос")
    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={"status_code": status_code, "message": message},
        status_code=status_code,
    )


def _foreign_origin(request):
    origin = request.headers.get("origin")
    if request.method != "POST" or origin is None:
        return False
    return origin != "%s://%s" % (request.url.scheme, request.url.netloc)


def create_app(db_path):
    db.init_db(db_path)
    app = FastAPI()
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return _error_page(request, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        in_path = any(e["loc"] and e["loc"][0] == "path" for e in exc.errors())
        return _error_page(request, 404 if in_path else 400)

    @app.middleware("http")
    async def sid_middleware(request: Request, call_next):
        sid = request.cookies.get("sid")
        is_new = not sid
        if is_new:
            sid = uuid.uuid4().hex
        request.state.sid = sid
        if _foreign_origin(request):
            response = _error_page(request, 403)
        else:
            response = await call_next(request)
        if is_new and not any(
            h.startswith("sid=") for h in response.headers.getlist("set-cookie")
        ):
            _set_sid(response, sid)
        return response

    def render_test(request, section, groups, selected, error, status_code=200):
        total = sum(len(g["questions"]) for g in groups)
        return templates.TemplateResponse(
            request=request,
            name="test.html",
            context={
                "section": section,
                "groups": groups,
                "selected": selected,
                "error": error,
                "total": total,
            },
            status_code=status_code,
        )

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        with db.session(db_path) as conn:
            sections = db.list_sections_with_counts(conn)
            statuses = results.topic_statuses(conn, request.state.sid)
            status = {t["id"]: t for t in statuses}
            summary = None
            if results.has_attempts(conn, request.state.sid):
                summary = {
                    "checked": sum(1 for t in statuses if t["checked"]),
                    "total": len(statuses),
                    "weak_count": len(results.weak_tickets(conn, request.state.sid)),
                }
        for s in sections:
            s["percent"] = status[s["id"]]["percent"]
            s["checked"] = status[s["id"]]["checked"]
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={"sections": sections, "summary": summary},
        )

    @app.get("/test")
    async def test_root():
        return RedirectResponse("/", status_code=303)

    @app.get("/test/{section_id}", response_class=HTMLResponse)
    async def test_page(request: Request, section_id: int = PathParam(ge=1, le=MAX_ID)):
        with db.session(db_path) as conn:
            section = db.get_section(conn, section_id)
            if section is None:
                raise HTTPException(status_code=404)
            groups = db.list_questions_by_ticket(conn, section_id)
        return render_test(request, section, groups, {}, False)

    @app.post("/test/{section_id}", response_class=HTMLResponse)
    async def test_submit(request: Request, section_id: int = PathParam(ge=1, le=MAX_ID)):
        form = await request.form()
        with db.session(db_path) as conn:
            section = db.get_section(conn, section_id)
            if section is None:
                raise HTTPException(status_code=404)
            answers = db.parse_answers(conn, section_id, form)
            if not answers:
                groups = db.list_questions_by_ticket(conn, section_id)
                return render_test(request, section, groups, {}, True, status_code=400)
            db.save_attempt(conn, request.state.sid, section_id, answers)
        return RedirectResponse("/results/%d" % section_id, status_code=303)

    @app.get("/results", response_class=HTMLResponse)
    async def summary(request: Request):
        sid = request.state.sid
        with db.session(db_path) as conn:
            has_attempts = results.has_attempts(conn, sid)
            topics = results.topic_statuses(conn, sid) if has_attempts else []
            weak = results.weak_tickets(conn, sid) if has_attempts else []
        return templates.TemplateResponse(
            request=request,
            name="results.html",
            context={"has_attempts": has_attempts, "topics": topics, "weak": weak},
        )

    @app.get("/results/{section_id}", response_class=HTMLResponse)
    async def topic_results(request: Request, section_id: int = PathParam(ge=1, le=MAX_ID)):
        sid = request.state.sid
        with db.session(db_path) as conn:
            section = db.get_section(conn, section_id)
            if section is None:
                raise HTTPException(status_code=404)
            ids = results.section_attempt_ids(conn, sid, section_id)
            context = {
                "section": section,
                "attempt": None,
                "percent": None,
                "has_prev": False,
                "prev_percent": None,
                "subtopics": [],
                "weak": [],
                "history": results.section_history(conn, sid, section_id),
            }
            if ids:
                context["attempt"] = {"id": ids[0]}
                context["percent"] = results.attempt_percent(conn, ids[0])
                context["subtopics"] = results.subtopic_percents(conn, section_id, ids[0])
                context["weak"] = results.weak_tickets(conn, sid, section_id)
                if len(ids) > 1:
                    context["has_prev"] = True
                    context["prev_percent"] = results.attempt_percent(conn, ids[1])
        return templates.TemplateResponse(
            request=request, name="topic_results.html", context=context
        )

    @app.get("/tickets/{number}", response_class=HTMLResponse)
    async def ticket_page(request: Request, number: int = PathParam(ge=1, le=MAX_ID)):
        with db.session(db_path) as conn:
            ticket = db.get_ticket(conn, number, request.state.sid)
        if ticket is None:
            raise HTTPException(status_code=404)
        return templates.TemplateResponse(
            request=request, name="ticket.html", context={"ticket": ticket}
        )

    @app.post("/cards/{card_id}")
    async def mark_card(request: Request, card_id: int = PathParam(ge=1, le=MAX_ID), known: str = Form("")):
        if known not in ("0", "1"):
            raise HTTPException(status_code=400)
        with db.session(db_path) as conn:
            number = db.set_card_mark(conn, request.state.sid, card_id, int(known))
        if number is None:
            raise HTTPException(status_code=404)
        return RedirectResponse("/tickets/%d" % number, status_code=303)

    @app.post("/reset")
    async def reset():
        response = RedirectResponse("/", status_code=303)
        _set_sid(response, uuid.uuid4().hex)
        return response

    return app


app = create_app(os.environ.get("EPSILON_DB", "app.db"))
