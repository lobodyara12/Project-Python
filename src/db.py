import hashlib
import os
import secrets
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.schema import Base, User, Workout, WorkoutItem
from src.settings import (
    DATABASE_URL,
    DEFAULT_WEATHER_CITY,
    DOP_CSV_PATH,
    TRAIN_CSV_PATH,
    USERS_CSV_PATH,
)

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

WEEKDAY_OFFSET = {
    "Пн": 0,
    "Вт": 1,
    "Ср": 2,
    "Чт": 3,
    "Пт": 4,
    "Сб": 5,
    "Вс": 6,
}


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return f"{salt}:{digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    if ":" not in stored_hash:
        return False
    salt, saved_digest = stored_hash.split(":", 1)
    check_digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return secrets.compare_digest(check_digest, saved_digest)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _load_root_user(db):
    root_user = User(
        login="root",
        password_hash=hash_password("root"),
        name="Гигачад",
        birth_date="2005-05-12",
        height_cm=180.0,
        weight_kg=76.5,
        gender="Мужской",
        goal="Набрать массу",
        had_experience="Да",
        load_level="Высокое",
        injuries="Нет",
        city=DEFAULT_WEATHER_CITY,
        profile_filled=True,
    )
    db.add(root_user)
    db.flush()

    today = date.today()
    history = [
        (
            today - timedelta(days=28),
            1.5,
            "Старт цикла",
            [
                ("Жим лежа", 4, 8, 65.0),
                ("Присед", 4, 8, 80.0),
                ("Подтягивания", 3, 8, 0.0),
            ],
        ),
        (
            today - timedelta(days=21),
            1.5,
            "Рабочая неделя",
            [
                ("Жим лежа", 4, 8, 67.5),
                ("Присед", 4, 8, 85.0),
                ("Становая тяга", 3, 6, 95.0),
            ],
        ),
        (
            today - timedelta(days=14),
            1.5,
            "Хороший темп",
            [
                ("Жим лежа", 4, 8, 70.0),
                ("Присед", 4, 8, 90.0),
                ("Подтягивания", 4, 10, 0.0),
            ],
        ),
        (
            today - timedelta(days=7),
            2.0,
            "Прибавил рабочий вес",
            [
                ("Жим лежа", 4, 6, 75.0),
                ("Присед", 4, 8, 95.0),
                ("Становая тяга", 3, 6, 105.0),
            ],
        ),
        (
            today - timedelta(days=2),
            1.5,
            "Новый рекорд в жиме",
            [
                ("Жим лежа", 4, 6, 80.0),
                ("Присед", 4, 6, 100.0),
                ("Подтягивания", 4, 12, 0.0),
            ],
        ),
    ]
    for w_date, duration, note, exercises in history:
        workout = Workout(
            user_id=root_user.id,
            workout_date=w_date,
            duration_hours=duration,
            notes=note,
        )
        db.add(workout)
        db.flush()
        for ex_name, sets_cnt, reps_cnt, weight in exercises:
            db.add(
                WorkoutItem(
                    workout_id=workout.id,
                    exercise_name=ex_name,
                    sets_count=sets_cnt,
                    reps_count=reps_cnt,
                    weight_kg=weight,
                )
            )


def _load_csv_users(db):
    if not (
        os.path.exists(USERS_CSV_PATH)
        and os.path.exists(DOP_CSV_PATH)
        and os.path.exists(TRAIN_CSV_PATH)
    ):
        return

    users_df = pd.read_csv(USERS_CSV_PATH)
    dop_df = pd.read_csv(DOP_CSV_PATH)
    train_df = pd.read_csv(TRAIN_CSV_PATH)

    users_df.columns = [c.strip() for c in users_df.columns]
    dop_df.columns = [c.strip() for c in dop_df.columns]
    train_df.columns = [c.strip() for c in train_df.columns]

    dop_map = {int(row["Номер"]): row for _, row in dop_df.iterrows()}
    created_users = {}

    for _, row in users_df.iterrows():
        num = int(row["Номер"])
        dop = dop_map.get(num, {})
        raw_birth = str(row["Дата рождения"]).strip()
        parts = raw_birth.split(".")
        iso_birth = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else raw_birth

        login_name = f"user{num}"
        user = User(
            login=login_name,
            password_hash=hash_password(login_name),
            name=str(row["Имя"]).strip(),
            birth_date=iso_birth,
            height_cm=float(row["Рост"]),
            weight_kg=float(row["Вес"]),
            gender=str(row["Пол"]).strip(),
            goal=str(dop.get("Основная цель", "")).strip(),
            had_experience=str(dop.get("Занимались спортом раньше?", "Нет")).strip(),
            load_level=str(dop.get("Количество нагрузки", "Среднее")).strip(),
            injuries=str(dop.get("Травмы", "Нет")).strip(),
            profile_filled=True,
        )
        db.add(user)
        db.flush()
        created_users[num] = user

    base_monday = date.today() - timedelta(days=date.today().weekday() + 7)
    for _, row in train_df.iterrows():
        num = int(row["Номер"])
        user = created_users.get(num)
        if not user:
            continue
        day_name = str(row["День недели"]).strip()
        offset = WEEKDAY_OFFSET.get(day_name, 0)
        workout = Workout(
            user_id=user.id,
            workout_date=base_monday + timedelta(days=offset),
            duration_hours=float(row["Длительность занятия(в часах)"]),
            notes="Загружено из CSV",
        )
        db.add(workout)
        db.flush()
        db.add(
            WorkoutItem(
                workout_id=workout.id,
                exercise_name=str(row["Упражение"]).strip(),
                sets_count=int(row["Количество сетов"]),
                reps_count=int(row["Кол-во повторений"]),
                weight_kg=float(row["Вес"]),
            )
        )


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            _load_root_user(db)
            _load_csv_users(db)
            db.commit()
    finally:
        db.close()
