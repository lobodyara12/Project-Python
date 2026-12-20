import html
import os
from datetime import date
from urllib.parse import parse_qs, quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from src.db import get_db, hash_password, init_db, verify_password
from src.logic import (
    add_exercise_to_workout,
    get_exercise_progress,
    get_user_exercises,
    get_user_overview,
    get_user_workouts,
)
from src.plots import draw_progress_chart
from src.schema import User, Workout, WorkoutItem
from src.settings import BASE_DIR, DEFAULT_WEATHER_CITY, RUSSIAN_CITIES
from src.weather import get_workout_weather

WEB_DIR = os.path.join(BASE_DIR, "web")
VIEWS_DIR = WEB_DIR
ASSETS_DIR = WEB_DIR

init_db()
router = APIRouter()


def read_html(name):
    path = os.path.join(VIEWS_DIR, name)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def esc(value):
    return html.escape(str(value or ""))


def get_current_user(request: Request, db: Session):
    raw_id = request.cookies.get("user_id")
    if not raw_id or not raw_id.isdigit():
        return None
    return db.query(User).filter(User.id == int(raw_id)).first()


def _parse_float(raw, default=0.0):
    text = str(raw or "").strip().replace(",", ".")
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def _parse_int(raw, default=1):
    text = str(raw or "").strip()
    if not text:
        return default
    try:
        return int(text)
    except ValueError:
        return default


def _parse_date(raw):
    text = str(raw or "").strip()
    try:
        return date.fromisoformat(text)
    except ValueError:
        return date.today()


def _make_options(items, current):
    result = []
    for item in items:
        selected = " selected" if item == current else ""
        result.append(f'<option value="{esc(item)}"{selected}>{esc(item)}</option>')
    return "\n".join(result)


@router.get("/", response_class=HTMLResponse)
@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        target = "/dashboard" if user.profile_filled else "/profile/setup"
        return RedirectResponse(url=target, status_code=303)
    page = read_html("signin.html").replace("{error_block}", "")
    return HTMLResponse(content=page)


@router.post("/login")
async def login(request: Request, db: Session = Depends(get_db)):
    text = (await request.body()).decode("utf-8")
    data = parse_qs(text)
    user_login = data.get("login", [""])[0].strip()
    user_password = data.get("password", [""])[0].strip()

    user = db.query(User).filter(User.login == user_login).first()
    if user and verify_password(user_password, user.password_hash):
        target = "/dashboard" if user.profile_filled else "/profile/setup"
        resp = RedirectResponse(url=target, status_code=303)
        resp.set_cookie(key="user_id", value=str(user.id), httponly=True)
        return resp

    error_html = '<p class="error-box">Неправильный логин или пароль</p>'
    page = read_html("signin.html").replace("{error_block}", error_html)
    return HTMLResponse(content=page, status_code=400)


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    if get_current_user(request, db):
        return RedirectResponse(url="/dashboard", status_code=303)
    page = read_html("signup.html").replace("{error_block}", "")
    return HTMLResponse(content=page)


@router.post("/register")
async def register(request: Request, db: Session = Depends(get_db)):
    text = (await request.body()).decode("utf-8")
    data = parse_qs(text)
    user_login = data.get("login", [""])[0].strip()
    user_password = data.get("password", [""])[0].strip()
    user_password2 = data.get("password2", [""])[0].strip()

    if len(user_login) < 2 or len(user_password) < 4:
        err = '<p class="error-box">Логин минимум 2 символа, пароль минимум 4 символа</p>'
        return HTMLResponse(
            content=read_html("signup.html").replace("{error_block}", err),
            status_code=400,
        )
    if user_password != user_password2:
        err = '<p class="error-box">Пароли не совпадают</p>'
        return HTMLResponse(
            content=read_html("signup.html").replace("{error_block}", err),
            status_code=400,
        )
    existing = db.query(User).filter(User.login == user_login).first()
    if existing:
        err = '<p class="error-box">Такой логин уже занят</p>'
        return HTMLResponse(
            content=read_html("signup.html").replace("{error_block}", err),
            status_code=400,
        )

    user = User(
        login=user_login,
        password_hash=hash_password(user_password),
        profile_filled=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    resp = RedirectResponse(url="/profile/setup", status_code=303)
    resp.set_cookie(key="user_id", value=str(user.id), httponly=True)
    return resp


@router.get("/logout")
def logout():
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie(key="user_id")
    return resp


@router.get("/profile/setup", response_class=HTMLResponse)
def profile_setup_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    city_options = _make_options(list(RUSSIAN_CITIES.keys()), user.city or DEFAULT_WEATHER_CITY)
    page = read_html("anketa.html").replace("{user_login}", esc(user.login))
    page = page.replace("{city_options}", city_options)
    return HTMLResponse(content=page)


@router.post("/profile/setup")
async def profile_setup_save(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    text = (await request.body()).decode("utf-8")
    data = parse_qs(text)

    user.name = data.get("name", [""])[0].strip() or user.login
    user.birth_date = data.get("birth_date", [""])[0].strip()
    user.height_cm = _parse_float(data.get("height_cm", ["0"])[0], 0.0)
    user.weight_kg = _parse_float(data.get("weight_kg", ["0"])[0], 0.0)
    user.gender = data.get("gender", [""])[0].strip()
    user.goal = data.get("goal", ["Накачаться"])[0].strip()
    user.had_experience = data.get("had_experience", ["Нет"])[0].strip()
    user.load_level = data.get("load_level", ["Среднее"])[0].strip()
    selected_city = data.get("city", [DEFAULT_WEATHER_CITY])[0].strip()
    user.city = selected_city if selected_city in RUSSIAN_CITIES else DEFAULT_WEATHER_CITY
    user.injuries = data.get("injuries", ["Нет"])[0].strip() or "Нет"
    user.profile_filled = True
    db.commit()

    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    city: str = "",
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    selected_city = city.strip()
    if selected_city in RUSSIAN_CITIES and selected_city != user.city:
        user.city = selected_city
        db.commit()
    active_city = user.city if user.city in RUSSIAN_CITIES else DEFAULT_WEATHER_CITY
    overview = get_user_overview(db, user)
    last_w = overview["last_workout"]
    last_date_text = last_w.workout_date.strftime("%d.%m.%Y") if last_w else "Нет записей"
    last_volume_text = f"{last_w.total_volume():g} кг" if last_w else "0 кг"
    bmi_val = f"{overview['bmi']}" if overview["bmi"] is not None else "Нет"
    weight_val = f"{user.weight_kg:g} кг" if user.weight_kg else "Нет"
    weather = get_workout_weather(active_city)
    if weather["ok"]:
        weather_temp = f"{weather['temp']:+.1f} °C"
        weather_wind = f"Ветер: {weather['wind']:g} км/ч"
    else:
        weather_temp = "Нет данных"
        weather_wind = "Повторите позже"
    city_options = _make_options(list(RUSSIAN_CITIES.keys()), weather["city"])

    page = read_html("home.html")
    page = page.replace("{user_name}", esc(user.name or user.login))
    page = page.replace("{total_workouts}", str(overview["total_workouts"]))
    page = page.replace("{total_hours}", f"{overview['total_hours']:g} ч")
    page = page.replace("{total_volume}", f"{int(overview['total_volume']):,}".replace(",", " ") + " кг")
    page = page.replace("{last_date}", last_date_text)
    page = page.replace("{last_volume}", last_volume_text)
    page = page.replace("{bmi}", bmi_val)
    page = page.replace("{bmi_category}", esc(overview["bmi_category"]))
    page = page.replace("{weight_kg}", weight_val)
    page = page.replace("{goal}", esc(user.goal or "Не указана"))
    page = page.replace("{weather_city}", esc(weather["city"]))
    page = page.replace("{weather_temp}", esc(weather_temp))
    page = page.replace("{weather_wind}", esc(weather_wind))
    page = page.replace("{weather_advice}", esc(weather["advice"]))
    page = page.replace("{city_options}", city_options)
    return HTMLResponse(content=page)


@router.get("/workouts/new", response_class=HTMLResponse)
def workout_new_page(
    request: Request,
    workout_date: str = "",
    added: str = "",
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    selected_date = _parse_date(workout_date) if workout_date else date.today()
    iso_date = selected_date.strftime("%Y-%m-%d")
    exercises = get_user_exercises(db, user.id)
    options = ['<option value="">Выберите из прошлых...</option>']
    for ex in exercises:
        options.append(f'<option value="{esc(ex)}">{esc(ex)}</option>')

    current_workout = (
        db.query(Workout)
        .filter(Workout.user_id == user.id, Workout.workout_date == selected_date)
        .order_by(Workout.id.desc())
        .first()
    )
    duration_val = f"{current_workout.duration_hours:g}" if current_workout else "1.5"
    notes_val = current_workout.notes if current_workout else ""

    if current_workout and current_workout.items:
        rows = []
        for item in current_workout.items:
            w_text = f"{item.weight_kg:g} кг" if item.weight_kg > 0 else "Свой вес"
            vol_text = f"{item.volume():g} кг" if item.volume() > 0 else "Без веса"
            rows.append(
                f"<tr>"
                f"<td><strong>{esc(item.exercise_name)}</strong></td>"
                f"<td>{item.sets_count}</td>"
                f"<td>{item.reps_count}</td>"
                f"<td>{w_text}</td>"
                f"<td>{vol_text}</td>"
                f"<td>"
                f'<form action="/workouts/{current_workout.id}/items/{item.id}/delete" method="post">'
                f'<button type="submit" class="btn btn-danger btn-sm">Удалить</button>'
                f"</form>"
                f"</td>"
                f"</tr>"
            )
        current_html = (
            f'<div class="card">'
            f'  <div class="section-head">'
            f'    <h2>Упражнения за {selected_date.strftime("%d.%m.%Y")}</h2>'
            f'    <a href="/workouts/{current_workout.id}" class="btn btn-outline-secondary btn-sm">Открыть тренировку</a>'
            f"  </div>"
            f'  <div class="table-wrap">'
            f'    <table class="table table-striped table-hover align-middle mb-0">'
            f"      <thead><tr><th>Упражнение</th><th>Подходы</th><th>Повторения</th><th>Вес</th><th>Тоннаж</th><th></th></tr></thead>"
            f'      <tbody>{"".join(rows)}</tbody>'
            f"    </table>"
            f"  </div>"
            f'  <div class="summary-strip">'
            f'    <span>Итого подходов: <strong>{current_workout.total_sets()}</strong></span>'
            f'    <span>Общий тоннаж: <strong>{current_workout.total_volume():g} кг</strong></span>'
            f"  </div>"
            f"</div>"
        )
    else:
        current_html = (
            f'<div class="card empty-card">'
            f'  <p class="muted">На дату {selected_date.strftime("%d.%m.%Y")} упражнения еще не добавлены.</p>'
            f"</div>"
        )

    notice = (
        '<p class="success-box">Упражнение добавлено в тренировку. Можно добавить следующее или перейти к просмотру.</p>'
        if added == "1"
        else ""
    )

    page = read_html("add_workout.html")
    page = page.replace("{user_name}", esc(user.name or user.login))
    page = page.replace("{notice_block}", notice)
    page = page.replace("{workout_date}", iso_date)
    page = page.replace("{duration_hours}", duration_val)
    page = page.replace("{notes}", esc(notes_val))
    page = page.replace("{exercise_options}", "\n".join(options))
    page = page.replace("{current_workout_block}", current_html)
    return HTMLResponse(content=page)


@router.post("/workouts/new")
async def workout_new_save(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    text = (await request.body()).decode("utf-8")
    data = parse_qs(text)

    w_date = _parse_date(data.get("workout_date", [""])[0])
    duration = max(0.1, _parse_float(data.get("duration_hours", ["1.5"])[0], 1.5))
    notes = data.get("notes", [""])[0].strip()

    new_name = data.get("new_exercise", [""])[0].strip()
    old_name = data.get("existing_exercise", [""])[0].strip()
    exercise_name = new_name or old_name
    if not exercise_name:
        return RedirectResponse(
            url=f"/workouts/new?workout_date={w_date.strftime('%Y-%m-%d')}",
            status_code=303,
        )

    sets_count = max(1, _parse_int(data.get("sets_count", ["3"])[0], 3))
    reps_count = max(1, _parse_int(data.get("reps_count", ["10"])[0], 10))
    weight_kg = max(0.0, _parse_float(data.get("weight_kg", ["0"])[0], 0.0))

    raw_workout_id = data.get("workout_id", [""])[0].strip()
    workout_id = int(raw_workout_id) if raw_workout_id.isdigit() else None

    workout = add_exercise_to_workout(
        db=db,
        user_id=user.id,
        workout_date=w_date,
        duration_hours=duration,
        notes=notes,
        exercise_name=exercise_name,
        sets_count=sets_count,
        reps_count=reps_count,
        weight_kg=weight_kg,
        workout_id=workout_id,
    )
    if workout_id is not None:
        return RedirectResponse(url=f"/workouts/{workout.id}", status_code=303)
    return RedirectResponse(
        url=f"/workouts/new?workout_date={w_date.strftime('%Y-%m-%d')}&added=1",
        status_code=303,
    )


@router.get("/workouts", response_class=HTMLResponse)
def workouts_page(
    request: Request,
    exercise: str = "",
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    exercises = get_user_exercises(db, user.id)
    selected_ex = exercise.strip()
    if not selected_ex and exercises:
        selected_ex = exercises[0]

    points = get_exercise_progress(db, user.id, selected_ex) if selected_ex else []
    if points:
        has_weight = any(p["weight_kg"] > 0 for p in points)
        if has_weight:
            best_val = max(p["weight_kg"] for p in points)
            first_val = points[0]["weight_kg"]
            last_val = points[-1]["weight_kg"]
            diff = round(last_val - first_val, 1)
            sign = "+" if diff > 0 else ""
            best_text = f"{best_val:g} кг"
            delta_text = f"{sign}{diff:g} кг"
        else:
            best_val = max(p["reps_count"] for p in points)
            first_val = points[0]["reps_count"]
            last_val = points[-1]["reps_count"]
            diff = last_val - first_val
            sign = "+" if diff > 0 else ""
            best_text = f"{best_val} повт."
            delta_text = f"{sign}{diff} повт."
        sessions_text = str(len(points))
    else:
        best_text = "Нет"
        delta_text = "0"
        sessions_text = "0"

    workouts = get_user_workouts(db, user.id)
    rows = []
    for w in workouts:
        ex_list = ", ".join(item.exercise_name for item in w.items[:4])
        if len(w.items) > 4:
            ex_list += f" (+{len(w.items) - 4})"
        rows.append(
            f"<tr>"
            f'<td><strong>{w.workout_date.strftime("%d.%m.%Y")}</strong></td>'
            f"<td>{esc(ex_list or 'Без упражнений')}</td>"
            f"<td>{w.duration_hours:g} ч</td>"
            f"<td>{w.total_sets()}</td>"
            f"<td>{w.total_volume():g} кг</td>"
            f'<td class="actions-cell">'
            f'<a href="/workouts/{w.id}" class="btn btn-success btn-sm">Открыть</a>'
            f"</td>"
            f"</tr>"
        )
    if not rows:
        rows.append(
            '<tr><td colspan="6" class="muted center-cell">Записанных тренировок пока нет.</td></tr>'
        )

    chart_url = f"/chart/progress?exercise={quote(selected_ex)}" if selected_ex else "/chart/progress"

    page = read_html("history.html")
    page = page.replace("{user_name}", esc(user.name or user.login))
    page = page.replace("{exercise_options}", _make_options(exercises, selected_ex))
    page = page.replace("{selected_exercise}", esc(selected_ex or "Не выбрано"))
    page = page.replace("{chart_url}", chart_url)
    page = page.replace("{best_value}", best_text)
    page = page.replace("{delta_value}", delta_text)
    page = page.replace("{sessions_count}", sessions_text)
    page = page.replace("{rows_html}", "\n".join(rows))
    return HTMLResponse(content=page)


@router.get("/chart/progress")
def progress_chart_image(
    request: Request,
    exercise: str = "",
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return Response(status_code=401)
    ex_name = exercise.strip()
    if not ex_name:
        exercises = get_user_exercises(db, user.id)
        ex_name = exercises[0] if exercises else ""
    points = get_exercise_progress(db, user.id, ex_name) if ex_name else []
    img = draw_progress_chart(points, ex_name)
    return Response(content=img, media_type="image/png")


@router.get("/workouts/{workout_id}", response_class=HTMLResponse)
def workout_detail_page(
    workout_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    workout = (
        db.query(Workout)
        .filter(Workout.id == workout_id, Workout.user_id == user.id)
        .first()
    )
    if not workout:
        return RedirectResponse(url="/workouts", status_code=303)

    rows = []
    for item in workout.items:
        w_text = f"{item.weight_kg:g} кг" if item.weight_kg > 0 else "Свой вес"
        vol_text = f"{item.volume():g} кг" if item.volume() > 0 else "Без веса"
        rows.append(
            f"<tr>"
            f"<td><strong>{esc(item.exercise_name)}</strong></td>"
            f"<td>{item.sets_count}</td>"
            f"<td>{item.reps_count}</td>"
            f"<td>{w_text}</td>"
            f"<td>{vol_text}</td>"
            f"<td>"
            f'<form action="/workouts/{workout.id}/items/{item.id}/delete" method="post">'
            f'<button type="submit" class="btn btn-danger btn-sm">Удалить</button>'
            f"</form>"
            f"</td>"
            f"</tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="6" class="muted center-cell">В этой тренировке нет упражнений.</td></tr>')

    exercises = get_user_exercises(db, user.id)
    options = ['<option value="">Выберите из прошлых...</option>']
    for ex in exercises:
        options.append(f'<option value="{esc(ex)}">{esc(ex)}</option>')

    page = read_html("session.html")
    page = page.replace("{user_name}", esc(user.name or user.login))
    page = page.replace("{workout_id}", str(workout.id))
    page = page.replace("{workout_date}", workout.workout_date.strftime("%d.%m.%Y"))
    page = page.replace("{workout_date_iso}", workout.workout_date.strftime("%Y-%m-%d"))
    page = page.replace("{duration_hours}", f"{workout.duration_hours:g}")
    page = page.replace("{total_sets}", str(workout.total_sets()))
    page = page.replace("{total_volume}", f"{workout.total_volume():g} кг")
    page = page.replace("{notes}", esc(workout.notes or "Без заметок"))
    page = page.replace("{exercise_options}", "\n".join(options))
    page = page.replace("{rows_html}", "\n".join(rows))
    return HTMLResponse(content=page)


@router.post("/workouts/{workout_id}/delete")
def workout_delete(
    workout_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    workout = (
        db.query(Workout)
        .filter(Workout.id == workout_id, Workout.user_id == user.id)
        .first()
    )
    if workout:
        db.delete(workout)
        db.commit()
    return RedirectResponse(url="/workouts", status_code=303)


@router.post("/workouts/{workout_id}/items/{item_id}/delete")
def workout_item_delete(
    workout_id: int,
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    workout = (
        db.query(Workout)
        .filter(Workout.id == workout_id, Workout.user_id == user.id)
        .first()
    )
    if not workout:
        return RedirectResponse(url="/workouts", status_code=303)
    item = (
        db.query(WorkoutItem)
        .filter(WorkoutItem.id == item_id, WorkoutItem.workout_id == workout.id)
        .first()
    )
    if item:
        db.delete(item)
        db.commit()
    return RedirectResponse(url=f"/workouts/{workout.id}", status_code=303)


@router.get("/profile", response_class=HTMLResponse)
def profile_page(
    request: Request,
    saved: str = "",
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    notice = '<p class="success-box">Данные профиля обновлены.</p>' if saved == "1" else ""
    bmi_val = f"{user.bmi()}" if user.bmi() is not None else "Нет"

    page = read_html("account.html")
    page = page.replace("{user_name}", esc(user.name or user.login))
    page = page.replace("{notice_block}", notice)
    page = page.replace("{name}", esc(user.name))
    page = page.replace("{birth_date}", esc(user.birth_date))
    page = page.replace("{height_cm}", f"{user.height_cm:g}" if user.height_cm else "")
    page = page.replace("{weight_kg}", f"{user.weight_kg:g}" if user.weight_kg else "")
    page = page.replace("{gender_options}", _make_options(["Мужской", "Женский"], user.gender))
    page = page.replace(
        "{goal_options}",
        _make_options(["Накачаться", "Набрать массу", "Похудеть", "Поддерживать форму"], user.goal),
    )
    page = page.replace("{exp_options}", _make_options(["Да", "Нет"], user.had_experience))
    page = page.replace("{load_options}", _make_options(["Низкое", "Среднее", "Высокое"], user.load_level))
    page = page.replace(
        "{city_options}",
        _make_options(list(RUSSIAN_CITIES.keys()), user.city if user.city in RUSSIAN_CITIES else DEFAULT_WEATHER_CITY),
    )
    page = page.replace("{injuries}", esc(user.injuries or "Нет"))
    page = page.replace("{bmi}", bmi_val)
    page = page.replace("{bmi_category}", esc(user.bmi_category()))
    return HTMLResponse(content=page)


@router.post("/profile")
async def profile_update(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    text = (await request.body()).decode("utf-8")
    data = parse_qs(text)

    user.name = data.get("name", [""])[0].strip() or user.login
    user.birth_date = data.get("birth_date", [""])[0].strip()
    user.height_cm = _parse_float(data.get("height_cm", ["0"])[0], 0.0)
    user.weight_kg = _parse_float(data.get("weight_kg", ["0"])[0], 0.0)
    user.gender = data.get("gender", [""])[0].strip()
    user.goal = data.get("goal", [""])[0].strip()
    user.had_experience = data.get("had_experience", ["Нет"])[0].strip()
    user.load_level = data.get("load_level", ["Среднее"])[0].strip()
    selected_city = data.get("city", [DEFAULT_WEATHER_CITY])[0].strip()
    user.city = selected_city if selected_city in RUSSIAN_CITIES else DEFAULT_WEATHER_CITY
    user.injuries = data.get("injuries", ["Нет"])[0].strip() or "Нет"
    user.profile_filled = True
    db.commit()

    return RedirectResponse(url="/profile?saved=1", status_code=303)
