import requests
import json

URL = "http://localhost:8080/map.json"  # À adapter avec l'IP du serveur si besoin

# 1. Charger la map depuis le serveur
r = requests.get(URL)
if r.status_code == 200:
    data = r.json()
    print(f"Map téléchargée depuis le serveur ({len(data)} cases)")
else:
    print(f"Erreur lors du téléchargement : {r.status_code}")
    exit(1)

# 2. Exemple de modification : ajouter une clé (décommenter si besoin)
# data["0,0"]["test"] = "modifié par collègue"

# 3. Sauvegarder les modifications sur le serveur
resp = requests.post(URL, data=json.dumps(data, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"})
if resp.status_code == 200:
    print("Map modifiée et sauvegardée sur le serveur !")
else:
    print(f"Erreur lors de la sauvegarde : {resp.status_code}")
