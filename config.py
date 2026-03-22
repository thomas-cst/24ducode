from dotenv import load_dotenv
import os

load_dotenv()

BASE_URL      = os.getenv("BASE_URL")
API_KEY       = os.getenv("API_KEY")
MAP_SYNC_URL = os.getenv("MAP_SYNC_URL", "http://172.31.0.67:8080/map.json")

BROKER_HOST  = os.getenv("BROKER_HOST")
BROKER_PORT  = int(os.getenv("BROKER_PORT", 5671))
BROKER_USER  = os.getenv("BROKER_USER")
BROKER_PASS  = os.getenv("BROKER_PASS")
BROKER_QUEUE = os.getenv("BROKER_QUEUE")
TEAM_NAME    = os.getenv("TEAM_NAME", "CPT")