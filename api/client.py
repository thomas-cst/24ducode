import requests
from config import BASE_URL, API_KEY


class GameClient:
    def __init__(self):
        self.base_url = BASE_URL
        self.headers = {
            "Content-Type": "application/json",
            "api-key": API_KEY
        }

    # Methode pour faire une requete GET
    def _get(self, endpoint):
        r = requests.get(f"{self.base_url}{endpoint}", headers=self.headers)
        r.raise_for_status()
        return r.json()

    def _post(self, endpoint, body=None):
        r = requests.post(f"{self.base_url}{endpoint}", headers=self.headers, json=body)
        r.raise_for_status()
        return r.json()

    def build_ship(self)
        return self._post("/build-ship")

    def move(self, direction):
        return self._post("/ship/move", {"direction": direction})