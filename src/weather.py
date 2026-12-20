import requests

from src.settings import DEFAULT_WEATHER_CITY, RUSSIAN_CITIES, WEATHER_API_URL


def get_workout_weather(city: str = DEFAULT_WEATHER_CITY):
    if city not in RUSSIAN_CITIES:
        city = DEFAULT_WEATHER_CITY
    lat, lon = RUSSIAN_CITIES[city]

    try:
        response = requests.get(
            WEATHER_API_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "current_weather": "true",
            },
            timeout=5,
        )
        response.raise_for_status()
        current = response.json().get("current_weather")
        if not current:
            return {"ok": False, "city": city, "temp": None, "wind": None, "advice": "Погода недоступна"}

        temp = float(current["temperature"])
        wind = float(current["windspeed"])
        if temp < 0:
            advice = "Холодно для улицы, лучше в зал"
        elif temp < 10:
            advice = "Прохладно, лучше одеться теплее или в зал"
        elif temp <= 26:
            advice = "Хорошая погода для пробежки и улицы"
        else:
            advice = "Жарко, бери больше воды"

        return {
            "ok": True,
            "city": city,
            "temp": temp,
            "wind": wind,
            "advice": advice,
        }
    except requests.RequestException:
        return {
            "ok": False,
            "city": city,
            "temp": None,
            "wind": None,
            "advice": "Нет связи с сервисом погоды",
        }
