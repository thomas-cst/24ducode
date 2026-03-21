import requests
import json

URL = "http://localhost:8080/map.json"  # À adapter avec l'IP du serveur si besoin

# 1. Télécharger le fichier map.json
r = requests.get(URL)
if r.status_code == 200:
    with open("map.json", "wb") as f:
        f.write(r.content)
    print("map.json téléchargé !")
else:
    print(f"Erreur lors du téléchargement : {r.status_code}")
    exit(1)

# 2. Charger et modifier le JSON (exemple : ajouter une clé test)
with open("map.json", "r", encoding="utf-8") as f:
    data = json.load(f)

# Exemple de modification : ajouter une clé
# data["test"] = "modifié par collègue"

# 3. Sauvegarder les modifications
with open("map.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print("map.json modifié et sauvegardé !")

# 4. Réuploader le fichier modifié sur le serveur (PUT ou POST, ici on suppose POST sur un autre endpoint)
# (Le serveur fourni ne gère que GET, donc il faut envoyer le fichier modifié par un autre moyen : mail, partage, ou ajouter un endpoint POST sur le serveur si besoin)
# Exemple d'envoi (à activer si le serveur le permet) :
# r = requests.post("http://localhost:8080/upload", files={"file": open("map.json", "rb")})
# print(r.text)

print("Fichier prêt à être renvoyé (voir instructions pour le partage)")
