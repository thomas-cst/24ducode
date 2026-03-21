from api.client import GameClient
from game.engine import GameEngine

# On crée l'instance du client
#client = GameClient()
client = GameClient()
engine = GameEngine()

# à exucuter une fois 
#result = client.build_ship()
#print(result)

#client.run()
engine.run()
