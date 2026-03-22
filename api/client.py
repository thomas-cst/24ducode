import requests
from config import BASE_URL, API_KEY

class GameClient:
    def __init__(self):
        self.base_url = BASE_URL
        self.headers = {
            "codinggame-id": API_KEY
        }

    def _get(self, endpoint, params=None):
        if not endpoint.startswith("/"):
            endpoint = "/" + endpoint
        url = f"{self.base_url}{endpoint}"
        for attempt in range(3):
            r = requests.get(url, headers=self.headers, params=params)
            if r.status_code == 429:
                wait = int(r.headers.get("Retry-After", 62))
                print(f"[RATE LIMIT] GET {endpoint} — attente {wait}s...")
                import time as _t; _t.sleep(wait)
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()
        return r.json()

    def _post(self, endpoint, body=None):
        # On nettoie l'endpoint pour éviter le double slash //
        url = f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        r = requests.post(url, headers=self.headers, json=body)
        if not r.ok:
            try:
                error_body = r.json()
            except Exception:
                error_body = r.text
            print(f"[API ERROR {r.status_code}] {endpoint} → {error_body}")
            r.raise_for_status()
        # 201 Created ou 200 OK : retourner le JSON si présent, sinon dict vide
        try:
            return r.json()
        except Exception:
            return {"status": r.status_code}

    def get_player_details(self): 
        return self._get("/players/details")

    def get_resources(self): 
        return self._get("/resources")

    def build_ship(self):
        return self._post("/ship/build")

    def _put(self, endpoint, body=None):
        url = f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        r = requests.put(url, headers=self.headers, json=body)
        if not r.ok:
            try:
                error_body = r.json()
            except Exception:
                error_body = r.text
            print(f"[API ERROR {r.status_code}] {endpoint} → {error_body}")
            r.raise_for_status()
        return r

    def move(self, direction):
        return self._post("/ship/move", {"direction": direction})

    def get_taxes(self, status=None):
        params = {}
        if status:
            params["status"] = status
        return self._get("/taxes", params=params)

    def pay_tax(self, tax_id):
        return self._put(f"/taxes/{tax_id}")
    
    def get_storage_next_level(self):
        """Récupère les infos (coût et capacité) du prochain niveau d'entrepôt."""
        return self._get("/storage/next-level")

    def upgrade_storage(self):
        """Améliore l'entrepôt au niveau supérieur."""
        return self._put("/storage/upgrade").json()

    # --- METHODES MARKETPLACE ---
    def get_offers(self):
        """Récupère toutes les offres du marché."""
        return self._get("/marketplace/offers")

    def create_offer(self, resource_type, quantity, price):
        """Mettre en vente une ressource."""
        body = {
            "resourceType": resource_type,
            "quantityIn": quantity,
            "pricePerResource": price
        }
        return self._post("/marketplace/offers", body)

    def buy_offer(self, offer_id, quantity):
        """Acheter une ressource à un autre joueur."""
        body = {
            "offerId": offer_id,
            "quantity": quantity
        }
        return self._post("/marketplace/purchases", body)

    def delete_offer(self, offer_id):
        """Supprimer une offre."""
        url = f"{self.base_url.rstrip('/')}/marketplace/offers/{offer_id}"
        r = requests.delete(url, headers=self.headers)
        if not r.ok:
            try:
                error_body = r.json()
            except Exception:
                error_body = r.text
            print(f"[API ERROR {r.status_code}] delete offer → {error_body}")
            r.raise_for_status()
        return r

    def update_offer(self, offer_id, resource_type, quantity, price):
        """Mettre à jour une offre existante (quantité et/ou prix)."""
        body = {
            "resourceType": resource_type,
            "quantityIn": quantity,
            "pricePerResource": price
        }
        url = f"{self.base_url.rstrip('/')}/marketplace/offers/{offer_id}"
        r = requests.patch(url, headers=self.headers, json=body)
        if not r.ok:
            try:
                error_body = r.json()
            except Exception:
                error_body = r.text
            print(f"[API ERROR {r.status_code}] update offer → {error_body}")
            r.raise_for_status()
        return r.json()
    # --- METHODES AMELIORATION BATEAU ---
    def get_ship_next_level(self):
        """Récupère les infos (coût et stats) du prochain niveau de bateau."""
        return self._get("/ship/next-level")

    def upgrade_ship(self, level_id):
        """Améliore le bateau vers le niveau indiqué."""
        body = {
            "level": level_id
        }
        return self._put("/ship/upgrade", body=body)
