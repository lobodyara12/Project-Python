from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    login = Column(String(64), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    name = Column(String(64), default="")
    birth_date = Column(String(32), default="")
    height_cm = Column(Float, default=0.0)
    weight_kg = Column(Float, default=0.0)
    gender = Column(String(32), default="")
    goal = Column(String(64), default="")
    had_experience = Column(String(16), default="Нет")
    load_level = Column(String(32), default="Среднее")
    injuries = Column(String(128), default="Нет")
    city = Column(String(64), default="Москва")
    profile_filled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)

    workouts = relationship(
        "Workout", back_populates="user", cascade="all, delete-orphan"
    )

    def bmi(self):
        if self.height_cm and self.height_cm > 0 and self.weight_kg and self.weight_kg > 0:
            height_m = self.height_cm / 100.0
            return round(self.weight_kg / (height_m * height_m), 1)
        return None

    def bmi_category(self):
        value = self.bmi()
        if value is None:
            return "Не указано"
        if value < 18.5:
            return "Недостаток веса"
        if value < 25.0:
            return "Норма"
        if value < 30.0:
            return "Избыточный вес"
        return "Ожирение"

    def to_dict(self):
        return {
            "id": self.id,
            "login": self.login,
            "name": self.name,
            "birth_date": self.birth_date,
            "height_cm": self.height_cm,
            "weight_kg": self.weight_kg,
            "gender": self.gender,
            "goal": self.goal,
            "had_experience": self.had_experience,
            "load_level": self.load_level,
            "injuries": self.injuries,
            "city": self.city,
            "bmi": self.bmi(),
            "bmi_category": self.bmi_category(),
        }


class Workout(Base):
    __tablename__ = "workouts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    workout_date = Column(Date, nullable=False, default=date.today)
    duration_hours = Column(Float, default=1.0)
    notes = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User", back_populates="workouts")
    items = relationship(
        "WorkoutItem", back_populates="workout", cascade="all, delete-orphan"
    )

    def total_volume(self):
        return round(sum(item.volume() for item in self.items), 1)

    def total_sets(self):
        return sum(item.sets_count for item in self.items)

    def to_dict(self):
        return {
            "id": self.id,
            "workout_date": self.workout_date.strftime("%Y-%m-%d"),
            "duration_hours": self.duration_hours,
            "notes": self.notes,
            "total_volume": self.total_volume(),
            "total_sets": self.total_sets(),
            "items": [item.to_dict() for item in self.items],
        }


class WorkoutItem(Base):
    __tablename__ = "workout_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    workout_id = Column(Integer, ForeignKey("workouts.id"), nullable=False)
    exercise_name = Column(String(128), nullable=False)
    sets_count = Column(Integer, nullable=False, default=1)
    reps_count = Column(Integer, nullable=False, default=1)
    weight_kg = Column(Float, nullable=False, default=0.0)

    workout = relationship("Workout", back_populates="items")

    def volume(self):
        if self.weight_kg and self.weight_kg > 0:
            return round(self.sets_count * self.reps_count * self.weight_kg, 1)
        return 0.0

    def to_dict(self):
        return {
            "id": self.id,
            "exercise_name": self.exercise_name,
            "sets_count": self.sets_count,
            "reps_count": self.reps_count,
            "weight_kg": self.weight_kg,
            "volume": self.volume(),
        }
