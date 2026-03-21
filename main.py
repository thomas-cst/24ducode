from api.client import GameClient

# On crée l'instance du client
client = GameClient()

# à exucuter une fois 
#result = client.build_ship()
#print(result)

# On appelle les méthodes via l'objet 'client'
details = client.get_player_details()

print("=== Infos Joueur ===")
print(f"Nom: {details['name']}")
print(f"Argent: {details['money']}")
print(f"Quotient: {details['quotient']}")
print(f"Île: {details['home']['name']}")

print("\nRessources du joueur:")
for r in details.get("resources", []):
    print(f"  {r['type']}: {r['quantity']}")

print("\n=== État des stocks généraux ===")
res = client.get_resources()
for r in res:
    print(f"  {r['type']}: {r['quantity']}")