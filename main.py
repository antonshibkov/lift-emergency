# ============================================================================
# БЭКАП: emergency_shifts.db приложение — 2026-07-01
# Стабильная версия с фичами: кликабельные телефоны, автоподсчёт смен
# ============================================================================

# --- ИМПОРТЫ И ИНИЦИАЛИЗАЦИЯ ---

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import random
import shutil
import os
from datetime import datetime

from database import (
    init_db, authenticate, get_calendar, book_shifts, clear_user_month,
    approve_month, unapprove_month, get_month_status, get_all_users, get_inactive_users, get_users_with_shifts,
    add_user, delete_user, restore_user, delete_shift, assign_shift, remove_shift_by_date,
    update_user, get_today_duty, cancel_my_shift, get_shifts_count, get_upcoming_shifts,
    submit_handover, get_current_handover, confirm_handover_time, get_handover_confirmation
)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

templates = Jinja2Templates(directory="templates")

app.mount("/static", StaticFiles(directory="static"), name="static")


def auto_backup_db():
    try:
        os.makedirs("backups", exist_ok=True)
        src = "emergency_shifts.db"
        if os.path.exists(src):
            dst = f"backups/emergency_shifts_auto_{datetime.now().strftime('%Y%m%d_%H%M')}.db"
            shutil.copy2(src, dst)
    except Exception:
        pass


@app.on_event("startup")
async def startup():
    init_db()
    auto_backup_db()


# --- МОДЕЛИ ЗАПРОСОВ ---

class AuthRequest(BaseModel):
    user_id: int
    pin_code: str


class BookRequest(BaseModel):
    dates: list[str]


class AddUserRequest(BaseModel):
    name: str
    phone: str
    pin_code: str
    role: str = "mechanic"
    color: str = ""


class RegisterRequest(BaseModel):
    name: str
    phone: str
    role: str = "mechanic"
    engineer_code: str = ""


class AssignRequest(BaseModel):
    user_id: int
    date: str


class RemoveRequest(BaseModel):
    date: str


class UpdateUserRequest(BaseModel):
    user_id: int
    name: str
    phone: str
    pin_code: str
    role: str = "mechanic"
    color: str = ""


class CancelShiftRequest(BaseModel):
    user_id: int
    date: str


class HandoverRequest(BaseModel):
    date: str
    from_user_id: int
    to_user_id: int
    notes: str
    handover_time: str = "8:00"


class HandoverConfirmRequest(BaseModel):
    shift_id: int
    handover_time: str = "8:00"
    handover_status: str = "confirmed"


# --- СТРАНИЦЫ И АВТОРИЗАЦИЯ ---

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/api/auth")
async def api_auth(req: AuthRequest):
    try:
        user = authenticate(req.user_id, req.pin_code)
        if user:
            return JSONResponse(content={"ok": True, "user": user})
        return JSONResponse(content={"ok": False, "error": "Неверный ПИН-код"})
    except Exception as e:
        return JSONResponse(content={"ok": False, "error": "Ошибка сервера: " + str(e)})


@app.post("/api/register")
async def api_register(req: RegisterRequest):
    if req.role == "engineer":
        if req.engineer_code != "лифт2026":
            return JSONResponse(content={"ok": False, "error": "Неверный код доступа для инженера"})
        role = "engineer"
        color = ""
    else:
        role = "mechanic"
        color = ""
    pin = f"{random.randint(0, 9999):04d}"
    add_user(req.name, req.phone, pin, role, color)
    return JSONResponse(content={"ok": True, "pin": pin})


# --- КАЛЕНДАРЬ И СМЕНЫ ---

@app.get("/api/calendar/{year}/{month}")
async def api_calendar(year: int, month: int):
    return JSONResponse(content=get_calendar(year, month))


@app.get("/api/month_status/{year}/{month}")
async def api_month_status(year: int, month: int):
    return JSONResponse(content={"status": get_month_status(year, month)})


@app.get("/api/users_shifts/{year}/{month}")
async def api_users_shifts(year: int, month: int):
    return JSONResponse(content=get_users_with_shifts(year, month))


@app.get("/api/today_duty")
async def api_today_duty():
    return JSONResponse(content=get_today_duty() or {"none": True})


@app.get("/api/upcoming")
async def api_upcoming():
    return JSONResponse(content=get_upcoming_shifts(5))


@app.get("/api/shifts_count/{year}/{month}")
async def api_shifts_count(year: int, month: int):
    return JSONResponse(content=get_shifts_count(year, month))


@app.post("/api/book/{user_id}")
async def api_book(user_id: int, req: BookRequest):
    book_shifts(user_id, req.dates)
    return JSONResponse(content={"ok": True})


@app.post("/api/delete_shift/{shift_id}")
async def api_delete_shift(shift_id: int):
    delete_shift(shift_id)
    return JSONResponse(content={"ok": True})


@app.post("/api/cancel_shift")
async def api_cancel_shift(req: CancelShiftRequest):
    ok = cancel_my_shift(req.user_id, req.date)
    return JSONResponse(content={"ok": ok})


@app.post("/api/approve/{year}/{month}")
async def api_approve(year: int, month: int, engineer_id: int = None):
    approve_month(year, month, engineer_id)
    return JSONResponse(content={"ok": True})


@app.post("/api/unapprove/{year}/{month}")
async def api_unapprove(year: int, month: int):
    unapprove_month(year, month)
    return JSONResponse(content={"ok": True})


@app.post("/api/handover/submit")
async def api_handover_submit(req: HandoverRequest):
    submit_handover(req.date, req.from_user_id, req.to_user_id, req.notes, req.handover_time)
    return JSONResponse(content={"ok": True})


@app.get("/api/handover/current")
async def api_handover_current(user_id: int):
    return JSONResponse(content=get_current_handover(user_id) or {"none": True})


@app.get("/api/handover/confirmation")
async def api_handover_confirmation(user_id: int = None):
    return JSONResponse(content=get_handover_confirmation(user_id) or {"none": True})


@app.post("/api/handover/confirm")
async def api_handover_confirm(req: HandoverConfirmRequest):
    confirm_handover_time(req.shift_id, req.handover_time, req.handover_status)
    return JSONResponse(content={"ok": True})


# --- СПРАВОЧНИК СОТРУДНИКОВ ---

@app.get("/api/users")
async def api_users():
    return JSONResponse(content=get_all_users())


@app.get("/api/users/inactive")
async def api_inactive_users():
    return JSONResponse(content=get_inactive_users())


# --- ПАНЕЛЬ ИНЖЕНЕРА ---

@app.post("/api/engineer/add_user")
async def api_add_user(req: AddUserRequest):
    add_user(req.name, req.phone, req.pin_code, req.role, req.color)
    return JSONResponse(content={"ok": True})


@app.post("/api/engineer/delete_user/{user_id}")
async def api_delete_user(user_id: int):
    delete_user(user_id)
    return JSONResponse(content={"ok": True})


@app.post("/api/engineer/restore_user/{user_id}")
async def api_restore_user(user_id: int):
    restore_user(user_id)
    return JSONResponse(content={"ok": True})


@app.post("/api/engineer/assign")
async def api_engineer_assign(req: AssignRequest):
    assign_shift(req.user_id, req.date)
    return JSONResponse(content={"ok": True})


@app.post("/api/engineer/remove")
async def api_engineer_remove(req: RemoveRequest):
    remove_shift_by_date(req.date)
    return JSONResponse(content={"ok": True})


# --- ЗАПУСК ---

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
