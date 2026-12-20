from src.schema import Workout, WorkoutItem


def get_user_exercises(db, user_id):
    rows = (
        db.query(WorkoutItem.exercise_name)
        .join(Workout, WorkoutItem.workout_id == Workout.id)
        .filter(Workout.user_id == user_id)
        .distinct()
        .order_by(WorkoutItem.exercise_name.asc())
        .all()
    )
    return [row[0] for row in rows]


def get_user_workouts(db, user_id):
    return (
        db.query(Workout)
        .filter(Workout.user_id == user_id)
        .order_by(Workout.workout_date.desc(), Workout.id.desc())
        .all()
    )


def get_user_overview(db, user):
    workouts = get_user_workouts(db, user.id)
    total_workouts = len(workouts)
    total_hours = round(sum(w.duration_hours or 0.0 for w in workouts), 1)
    total_volume = round(sum(w.total_volume() for w in workouts), 1)
    total_items = sum(len(w.items) for w in workouts)
    last_workout = workouts[0] if workouts else None
    return {
        "total_workouts": total_workouts,
        "total_hours": total_hours,
        "total_volume": total_volume,
        "total_items": total_items,
        "last_workout": last_workout,
        "bmi": user.bmi(),
        "bmi_category": user.bmi_category(),
    }


def get_exercise_progress(db, user_id, exercise_name):
    rows = (
        db.query(Workout, WorkoutItem)
        .join(WorkoutItem, WorkoutItem.workout_id == Workout.id)
        .filter(
            Workout.user_id == user_id,
            WorkoutItem.exercise_name == exercise_name,
        )
        .order_by(Workout.workout_date.asc(), WorkoutItem.id.asc())
        .all()
    )
    best_by_date = {}
    for workout, item in rows:
        key = workout.workout_date
        current = best_by_date.get(key)
        if current is None or (item.weight_kg, item.reps_count) > (
            current["weight_kg"],
            current["reps_count"],
        ):
            best_by_date[key] = {
                "date": key.strftime("%Y-%m-%d"),
                "date_label": key.strftime("%d.%m"),
                "weight_kg": item.weight_kg,
                "reps_count": item.reps_count,
                "sets_count": item.sets_count,
                "volume": item.volume(),
            }
    return list(best_by_date.values())


def add_exercise_to_workout(
    db,
    user_id,
    workout_date,
    duration_hours,
    notes,
    exercise_name,
    sets_count,
    reps_count,
    weight_kg,
    workout_id=None,
):
    workout = None
    if workout_id is not None:
        workout = (
            db.query(Workout)
            .filter(Workout.id == workout_id, Workout.user_id == user_id)
            .first()
        )
    if workout is None:
        workout = (
            db.query(Workout)
            .filter(Workout.user_id == user_id, Workout.workout_date == workout_date)
            .order_by(Workout.id.desc())
            .first()
        )
    if workout is None:
        workout = Workout(
            user_id=user_id,
            workout_date=workout_date,
            duration_hours=duration_hours,
            notes=notes,
        )
        db.add(workout)
        db.flush()
    else:
        if duration_hours > 0:
            workout.duration_hours = duration_hours
        if notes:
            workout.notes = notes

    item = WorkoutItem(
        workout_id=workout.id,
        exercise_name=exercise_name,
        sets_count=sets_count,
        reps_count=reps_count,
        weight_kg=weight_kg,
    )
    db.add(item)
    db.commit()
    db.refresh(workout)
    return workout
