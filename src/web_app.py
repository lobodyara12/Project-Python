import os

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from src.db import get_db, init_db
from src.logic import get_exercise_progress
from src.pages import ASSETS_DIR, router as pages_router
from src.schema import User, Workout
from src.settings import BASE_DIR, DEFAULT_WEATHER_CITY
from src.weather import get_workout_weather

init_db()

app = FastAPI(
    title="Веб-сервис для отслеживания тренировок и показателей",
    version="1.0.0",
)

app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")
app.include_router(pages_router)


@app.get("/api/users/{user_id}")
def api_get_user(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    return user.to_dict()


@app.get("/api/workouts")
def api_list_workouts(
    user_id: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
):
    workouts = (
        db.query(Workout)
        .filter(Workout.user_id == user_id)
        .order_by(Workout.workout_date.desc(), Workout.id.desc())
        .all()
    )
    return {"count": len(workouts), "items": [w.to_dict() for w in workouts]}


@app.get("/api/workouts/{workout_id}")
def api_get_workout(workout_id: int, db: Session = Depends(get_db)):
    workout = db.query(Workout).filter(Workout.id == workout_id).first()
    if not workout:
        raise HTTPException(status_code=404, detail="Тренировка не найдена")
    return workout.to_dict()


@app.get("/api/progress")
def api_progress(
    exercise: str,
    user_id: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
):
    points = get_exercise_progress(db, user_id, exercise.strip())
    return {"exercise": exercise.strip(), "points": points}


@app.get("/api/weather")
def api_weather(city: str = DEFAULT_WEATHER_CITY):
    return get_workout_weather(city)
