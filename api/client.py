import requests
from config import BASE_URL, API_KEY

class GameClient:
    def __init__(self):
        self.base_url = BASE_URL
        self.headers = {
            "codinggame-id": API_KEY
        }

    def _get(self, endpoint):
        if not endpoint.startswith("/"):
            endpoint = "/" + endpoint
        r = requests.get(f"{self.base_url}{endpoint}", headers=self.headers)
        r.raise_for_status()
        return r.json()

    # def _post(self, endpoint, body=None):
    #     r = requests.post(f"{self.base_url}{endpoint}", headers=self.headers, json=body)
    #     r.raise_for_status()
    #     return r.json()
    
    def _post(self, endpoint, body=None):
        # On nettoie l'endpoint pour éviter le double slash //
        url = f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        r = requests.post(url, headers=self.headers, json=body)
        r.raise_for_status()
        return r.json()

    def get_player_details(self): 
        return self._get("/players/details")

    def get_resources(self): 
        return self._get("/resources")

    def build_ship(self):
        return self._post("/ship/build")

    def move(self, direction):
        return self._post("/ship/move", {"direction": direction})