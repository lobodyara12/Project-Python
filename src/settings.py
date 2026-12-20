import os

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
DB_PATH = os.path.join(BASE_DIR, "training_log.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

DATASETS_DIR = os.path.join(BASE_DIR, "datasets")
USERS_CSV_PATH = os.path.join(DATASETS_DIR, "Users_data.csv")
DOP_CSV_PATH = os.path.join(DATASETS_DIR, "Dop_data.csv")
TRAIN_CSV_PATH = os.path.join(DATASETS_DIR, "Train_data.csv")

WEATHER_API_URL = "https://api.open-meteo.com/v1/forecast"
DEFAULT_WEATHER_CITY = "Москва"
RUSSIAN_CITIES = {
    "Москва": (55.7558, 37.6173),
    "Санкт-Петербург": (59.9343, 30.3351),
    "Севастополь": (44.6167, 33.5254),
    "Симферополь": (44.9521, 34.1024),
    "Казань": (55.7961, 49.1064),
    "Новосибирск": (55.0084, 82.9357),
    "Екатеринбург": (56.8389, 60.6057),
    "Краснодар": (45.0355, 38.9753),
    "Ростов-на-Дону": (47.2357, 39.7015),
    "Нижний Новгород": (56.2965, 43.9361),
    "Самара": (53.1959, 50.1002),
    "Воронеж": (51.6720, 39.1843),
    "Сочи": (43.5855, 39.7231),
    "Владивосток": (43.1155, 131.8855),
}
