from api.client import GameClient
from game.engine import GameEngine

# On crée l'instance du client
#client = GameClient()

# à exucuter une fois 
#result = client.build_ship()
#print(result)

#client.run()

if __name__ == "__main__":
    engine = GameEngine()
    engine.run()