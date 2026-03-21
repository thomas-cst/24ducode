from dotenv import load_dotenv
import os

load_dotenv()

BASE_URL = os.getenv("BASE_URL")
API_KEY = os.getenv("API_KEY")
MAP_SYNC_URL = "http://172.31.0.67:8080/map.json"