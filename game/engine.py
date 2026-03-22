import sys
import time

from api.client import GameClient
from game.map import GameMap
from game.navigator import Navigator
from market.seller import SmartSeller
from market.buyer import SmartBuyer
from broker.listener import BrokerListener

class GameEngine:
    def __init__(self):
        self.client = GameClient()
        self.navigator = Navigator(self.client)
        self.home_pos = None
        self.home_name = ''
        self.game_map = GameMap()
        self.discovered_islands = set()  # noms des îles validées
        self.broker = BrokerListener(verbose=False)  # true pour toute la data du broker
        self.seller = SmartSeller(self.client, team_name="CPT", broker=self.broker)
        self.buyer  = SmartBuyer(self.client,  team_name="CPT", broker=self.broker)

    def run(self):
        # Affichage des infos joueur
        details = self.client.get_player_details()
        self.broker.start()
        time.sleep(30) 


        # Boucle de retry sur le seed du cache marché
        while True:
            try:
                initial_offers = self.client.get_offers()
                self.broker.seed_cache(initial_offers)
                print("✅ Seed cache marché réussi.")
                break
            except Exception as e:
                print(f"⚠️  Impossible d'initialiser le cache marché : {e}")
                print("   Nouvelle tentative dans 15s...")
                for sec in range(15, 0, -1):
                    bar_len = 20
                    ratio = (15 - sec + 1) / 15
                    filled = int(bar_len * ratio)
                    bar = '█' * filled + '░' * (bar_len - filled)
                    sys.stdout.write(f"\r  [{bar}] {sec}s avant retry ")
                    sys.stdout.flush()
                    time.sleep(1)
                sys.stdout.write("\r" + " " * 80 + "\r")
                sys.stdout.flush()

        # On extrait le nom de l'île de départ
        self.home_name = details.get('home', {}).get('name', '')
        self.home_pos = None  # sera déterminé dynamiquement

        # Charger les îles découvertes depuis l'API
        self.discovered_islands = set()
        if self.home_name:
            self.discovered_islands.add(self.home_name)
        for di in details.get('discoveredIslands', []):
            island = di.get('island', {})
            state = di.get('islandState', '')
            name = island.get('name', '')
            if name and state == 'KNOWN':
                self.discovered_islands.add(name)

        print("=== Infos Joueur ===")
        print(f"Nom: {details['name']}")
        print(f"Argent: {details['money']}")
        print(f"Quotient: {details['quotient']}")
        print(f"Île: {details['home']['name']}")
        print(f"Îles connues (KNOWN): {', '.join(self.discovered_islands)}")
        print(f"=== Joueur: {details['name']} | Argent: {details['money']} ===\n")

        # Payer automatiquement les amendes en attente
        self.pay_all_taxes()

        # Détecter la position de la base à partir des données sauvegardées
        self._detect_home_pos()

        # L'île de départ est toujours "découverte"
        if self.home_name:
            self.discovered_islands.add(self.home_name)

        # Si on a des cells sauvegardées, les afficher
        self.game_map.display(self.discovered_islands)

        print("\n=== État des stocks généraux ===")
        res = self.client.get_resources()
        for r in res:
            print(f"  {r['type']}: {r['quantity']}")

        last_pos = None # Mémoire du bateau
        while True:
            # Demande de direction via Navigator
            direction = self.navigator.get_manual_move()
            if direction == "UPGRADE_STORAGE":
                try:
                    # On tente l'upgrade direct
                    res = self.client.upgrade_storage().json()
                    print(f" Entrepôt amélioré : {res.get('name')}")
                except Exception:
                    try:
                        next_lvl = self.client.get_storage_next_level()
                        cost = next_lvl.get('costResources', {})
                        print(f" Ressources insuffisantes.")
                        print(f"👉 Requis : FER {cost.get('FERONIUM')}, BOIS {cost.get('BOISIUM')}, CHAR {cost.get('CHARBONIUM')}")
                    except Exception as e:
                        print(f" Erreur lors de la récupération du prix : {e}")
                continue
            if direction == "PAY":
                self.pay_all_taxes()
                continue

            # --- ACTIONS DU MARCHE ---
            if direction == "MARKET_VIEW":
                self.seller.show_market()
                continue
                
            if direction == "MARKET_SELL":
                print("\n💰 METTRE EN VENTE")
                try:
                    res = self.client.get_resources()
                    print("Ressources disponibles :")
                    for r in res:
                        print(f"  {r['type']}: {r['quantity']}")
                    mat = input("Type de ressource à vendre : ").strip().upper()
                    qty = int(input("Quantité à vendre : "))
                    price = int(input("Prix unitaire (en OR) : "))
                    self.client.create_offer(mat, qty, price)
                    print("✅ Votre offre est en ligne !")
                except Exception as e:
                    print(f"❌ Erreur lors de la mise en vente : {e}")
                continue

            if direction == "SMART_SELL":
                print("\n🤖 VENTE INTELLIGENTE")
                try:
                    res = self.client.get_resources()
                    print("Ressources disponibles :")
                    for r in res:
                        print(f"  {r['type']}: {r['quantity']}")
                    mat = input("Type de ressource à vendre : ").strip().upper()
                    qty = int(input(f"Quantité de {mat} à vendre : "))

                    # Aperçu du marché
                    self.seller.show_market(mat)
                    cheapest = self.seller.get_cheapest_price(mat)

                    if cheapest is not None and cheapest > 0:
                        print(f"📊 Prix le plus bas : {int(cheapest)} OR/u → on vendra à {max(1, int(cheapest)-1)}")
                        initial_price = None  # calculé automatiquement
                    else:
                        # Marché vide ou seule notre offre → on demande le prix
                        raison = "seule notre offre sur le marché" if cheapest == -1 else "marché vide"
                        print(f"📊 {raison}")
                        initial_price = int(input("💰 Prix unitaire souhaité (OR) : "))
                        initial_price = max(1, initial_price)

                    # Choix du mode d'envoi
                    mode = input("Envoyer en 1 fois ou en lots ? (1 = tout d'un coup, 4 = 4 lots) : ").strip()
                    try:
                        num_lots = max(1, int(mode))
                    except ValueError:
                        num_lots = NUM_LOTS

                    self.seller.sell(mat, qty, num_lots=num_lots, initial_price=initial_price)
                except Exception as e:
                    print(f"❌ Erreur : {e}")
                continue

            if direction == "CANCEL_SELL":
                self.seller.cancel()
                continue

            if direction == "SMART_BUY":
                print("\n🛒 ACHAT INTELLIGENT")
                try:
                    rtype = input("Ressource à acheter (BOISIUM/FERONIUM/CHARBONIUM) : ").strip().upper()
                    if rtype not in ("BOISIUM", "FERONIUM", "CHARBONIUM"):
                        print("Ressource invalide.")
                        continue
                    qty = int(input("Quantité totale à acheter : "))
                    max_price = int(input("Prix max par unité (OR) : "))
                    self.seller.show_market(rtype)
                    confirm = input(f"Lancer l'achat de {qty} {rtype} à max {max_price} OR/u ? (o/n) : ").strip().lower()
                    if confirm in ("o", "oui", "y", "yes"):
                        self.buyer.buy(rtype, qty, max_price)
                    else:
                        print("Achat annulé.")
                except (ValueError, KeyboardInterrupt):
                    print("Entrée invalide.")
                continue

            if direction == "CANCEL_BUY":
                self.buyer.cancel()
                continue

            if direction == "BROKER_TOGGLE":
                if not self.broker._running:
                    self.broker.start()
                else:
                    self.broker.verbose = not self.broker.verbose
                    state = "ON 🔊" if self.broker.verbose else "OFF 🔇"
                    print(f"📡 Broker logs : {state}")
                continue

            if direction == "SHOW_RESOURCES":
                print("\n=== 📦 Ressources ===")
                try:
                    res = self.client.get_resources()
                    for r in res:
                        print(f"  {r['type']}: {r['quantity']}")
                except Exception as e:
                    print(f"❌ Erreur : {e}")
                continue

            if direction == "SHOW_GOLD":
                try:
                    details = self.client.get_player_details()
                    print(f"\n💰 Argent : {details['money']} OR")
                except Exception as e:
                    print(f"❌ Erreur : {e}")
                continue

            if direction == "SHOW_MAP":
                self.game_map.reload()
                self.game_map.display(self.discovered_islands)
                continue
                
            if direction == "MARKET_BUY":
                print("\n🛍️ ACHETER UNE RESSOURCE")
                self.seller.show_market()
                offer_id = input("ID de l'offre (8 premiers caractères suffisent) : ").strip()
                # Résoudre l'ID partiel
                if len(offer_id) < 36:
                    try:
                        offers = self.client.get_offers()
                        for o in offers:
                            if o["id"].startswith(offer_id):
                                offer_id = o["id"]
                                break
                    except Exception:
                        pass
                try:
                    qty = int(input("Quantité à acheter : "))
                    self.client.buy_offer(offer_id, qty)
                    print("✅ Achat réussi ! Les ressources sont dans votre entrepôt.")
                except Exception as e:
                    print(f"❌ Erreur lors de l'achat : {e}")
                continue

            if direction == "SMART_BUY":
                print("\n🛒 ACHAT INTELLIGENT (BOT)")
                try:
                    rtype = input("Ressource à acheter (BOISIUM/FERONIUM/CHARBONIUM) : ").strip().upper()
                    qty = int(input("Quantité totale à acheter : "))
                    max_price = int(input("Prix max par unité (OR) : "))
                    confirm = input(f"Lancer l'achat de {qty} {rtype} à max {max_price} OR/u avec le bot ? (o/n) : ").strip().lower()
                    if confirm in ("o", "oui", "y", "yes"):
                        self.buyer.buy(rtype, qty, max_price)
                    else:
                        print("Achat annulé.")
                except Exception as e:
                    print(f"❌ Erreur lors de l'achat intelligent : {e}")
                continue

            if direction == "UPGRADE_SHIP":
                try:
                    next_lvl = self.client.get_ship_next_level()
                    
                    # 💡 Astuce de sioux : on fouille dans 'level' OU directement à la racine
                    level_info = next_lvl.get("level", next_lvl) 
                    target_level_id = level_info.get("id")
                    target_level_name = level_info.get("name", "Bateau Inconnu")
                    cost = next_lvl.get("costResources", {})
                    
                    print(f"\n🚢 Prochain navire : {target_level_name} (Niveau {target_level_id})")
                    print(f"💰 Coût : FER {cost.get('FERONIUM', 0)}, BOIS {cost.get('BOISIUM', 0)}, CHAR {cost.get('CHARBONIUM', 0)}")
                    
                    # Sécurité maximale : on bloque si on n'a toujours pas l'ID
                    if target_level_id is None:
                        print("🐛 Format inattendu du serveur ! Voici les données brutes :", next_lvl)
                        continue

                    choix = input("👉 Voulez-vous construire ce bateau ? (o/n) : ").lower()
                    if choix == 'o':
                        self.client.upgrade_ship(target_level_id)
                        print("✅ Bateau amélioré avec succès ! (Plus d'énergie, plus de vision !)")
                    else:
                        print("❌ Amélioration annulée.")
                except Exception as e:
                    print(f"❌ Impossible d'améliorer le bateau : {e}")
                
                continue

            # --- BOT PILOTE AUTOMATIQUE ---
            # --- BOT PILOTE AUTOMATIQUE (INTELLIGENT) ---
            if isinstance(direction, str) and direction.startswith("BOT "):
                parts = direction.split()
                if len(parts) == 3:
                    dir_bot = parts[1].upper() # N, S, E ou W
                    try:
                        steps = int(parts[2])
                        print(f"\n🤖 PILOTE AUTO ACTIVÉ : Cap vers {dir_bot} pour {steps} cases...")
                        
                        # 1. Vérifier qu'on connaît notre position
                        if not self.game_map.ship_position:
                            print("⚠️ Position inconnue. Faites un pas manuel (Z,Q,S,D) pour initialiser le GPS !")
                            continue
                            
                        cx, cy = self.game_map.ship_position
                        
                        # 2. Fixer la cible finale mathématiquement
                        tx, ty = cx, cy
                        if dir_bot == "N": ty -= steps
                        elif dir_bot == "S": ty += steps
                        elif dir_bot == "E": tx += steps
                        elif dir_bot == "W": tx -= steps
                        else:
                            print("❌ Direction invalide. Utilisez N, S, E ou W.")
                            continue

                        print(f"🎯 Cible fixée en : ({tx}, {ty})")

                        # 3. Lancer la navigation intelligente
                        for i in range(steps):
                            cx, cy = self.game_map.ship_position
                            
                            # Si on a atteint la cible plus tôt que prévu (peu probable mais sécurisé)
                            if cx == tx and cy == ty:
                                print("✅ Cible atteinte avec succès !")
                                break
                                
                            print(f"\n👉 Étape {i+1}/{steps} en direction de ({tx}, {ty})...")
                            
                            # Le Cerveau calcule le meilleur pas pour esquiver les îles vers la cible
                            dir_ia = self._get_next_step_to(cx, cy, tx, ty)
                            
                            res = self.client.move(dir_ia)
                            self.game_map.update(res)
                            cur_pos = res["position"]
                            energy = res["energy"]
                            
                            self.game_map.display(self.discovered_islands)
                            
                            # SÉCURITÉ : Vraie distance de retour avec BFS + Marge de 5 pas
                            ix, iy, safe_dist = self._get_nearest_target(cur_pos['x'], cur_pos['y'], target_type="ISLAND")
                            if ix is None: safe_dist = 100
                            
                            print(f"📍 Pos: ({cur_pos['x']}, {cur_pos['y']}) | ⚡ Énergie: {energy} | 🏝️ Retour: {safe_dist} pas")
                            
                            if energy <= (safe_dist + 5 + 1):
                                print("⚠️ ALERTE ROUGE : Énergie critique atteinte (Marge de 5 pas) !")
                                print("🛑 Le bot s'arrête immédiatement pour vous laisser rentrer.")
                                break
                                
                            if i < steps - 1:
                                self._cooldown_timer()
                                
                        print("✅ Fin de la séquence automatique.")
                    except Exception as e:
                        print(f"❌ Erreur du bot : {e}")
                else:
                    print("❌ Commande invalide. Utilisez : bot [N/S/E/W] [nombre]")
                continue

            # --- INTELLIGENCE ARTIFICIELLE OPTIMISÉE ---
            # --- INTELLIGENCE ARTIFICIELLE OPTIMISÉE (BFS) ---
            if direction == "AUTO_EXPLORE":
                print("\n🤖 [IA SMART] Activation du drone d'exploration... (Ctrl+C pour stopper)")
                try:
                    res = self.client.move("E") 
                    
                    while True:
                        self.game_map.update(res)
                        cur_pos = res["position"]
                        energy = res["energy"]
                        
                        self.game_map.display(self.discovered_islands)
                        
                        cx, cy = cur_pos['x'], cur_pos['y']
                        
                        # 1. Calculer la VRAIE distance à l'île la plus proche (en contournant les murs)
                        ix, iy, safe_dist = self._get_nearest_target(cx, cy, target_type="ISLAND")
                        
                        if ix is None:
                            print("⚠️ Aucune île connue accessible ! Navigation à l'aveugle.")
                            safe_dist = 100
                            best_island = (0, 0)
                        else:
                            best_island = (ix, iy)
                            
                        print(f"📍 Pos: ({cx}, {cy}) | ⚡ Énergie: {energy}/60 | 🏝️ Retour: {safe_dist} pas")
                        
                        # 2. Le Cerveau choisit son mode avec votre marge de 5 PAS
                        # On a besoin de safe_dist pour le retour, +5 de marge, +1 car le retour prendra un pas de plus au prochain mouvement
                        if energy <= (safe_dist + 5 + 1): 
                            print(f"⚠️ MODE SURVIE : Retour automatique vers l'île en {best_island}")
                            tx, ty = best_island
                        else:
                            # 3. MODE CHASSE : On cherche la vraie case noire la plus proche !
                            nx, ny, _ = self._get_nearest_target(cx, cy, target_type="UNKNOWN")
                            if nx is not None:
                                tx, ty = nx, ny
                                print(f"🔎 MODE EXPLORATION : Cap sur la zone vierge en ({tx}, {ty})")
                            else:
                                print("🗺️ Plus de brouillard accessible dans la zone !")
                                tx, ty = cx + 5, cy # Mouvement de secours
                        
                        # 4. Calcul du chemin avec Pathfinding
                        dir_ia = self._get_next_step_to(cx, cy, tx, ty)
                        
                        self._cooldown_timer()
                        res = self.client.move(dir_ia)
                        
                except KeyboardInterrupt:
                    print("\n🛑 L'IA a été désactivée. Reprise du contrôle manuel.")
                except Exception as e:
                    print(f"\n❌ Erreur de l'IA : {e}")
                continue

            if not direction: 
                break

            try:
                # Envoi du mouvement 
                res = self.client.move(direction)
                self.game_map.update(res)
                cur_pos = res["position"]
                energy = res["energy"]

                # Mettre à jour la position de la base si pas encore connue
                self._detect_home_pos()

                # Afficher la carte après chaque déplacement
                self.game_map.display(self.discovered_islands)

                # CALCUL DE LA SÉCURITÉ (distance de Chebyshev = nb de mouvements avec diagonales)
                if self.home_pos:
                    dx = abs(cur_pos['x'] - self.home_pos[0])
                    dy = abs(cur_pos['y'] - self.home_pos[1])
                    dist_home = max(dx, dy)
                else:
                    dist_home = None

                # Distance à l'île découverte la plus proche (pour recharger)
                dist_recharge = self._dist_nearest_island(cur_pos['x'], cur_pos['y'])

                info = f"Énergie : {energy}"
                if dist_home is not None:
                    info += f" | Base : {dist_home} mvts"
                if dist_recharge is not None:
                    info += f" | Île recharge : {dist_recharge} mvts"
                print(info)

                safe_dist = dist_recharge if dist_recharge is not None else dist_home
                if safe_dist is not None:
                    if energy <= safe_dist:
                        print("⚠️  ALERTE : ÉNERGIE CRITIQUE ! Rentrez immédiatement !")
                    elif energy <= (safe_dist + 3):
                        print("⚠️  ATTENTION : Énergie faible, pensez à recharger.")

                # DÉTECTION D'ÎLES 
                discovered = res.get("discoveredCells", [])
                for cell in discovered:
                    if cell["type"] == "SAND":
                        island = cell.get("island", {})
                        iname = island.get("name", "?") if island else "?"
                        print(f"🏝️  ÎLE DÉTECTÉE en ({cell['x']}, {cell['y']}) : {iname}")

                # Si on vient d'accoster sur une île KNOWN, vérifier si de nouvelles îles sont validées
                if cur_pos.get("type") == "SAND":
                    self._refresh_discovered_islands()

                # Timer visuel 5 secondes
                self._cooldown_timer()

            except Exception as e:
                print(f"Erreur de mouvement : {e}")

    def _detect_home_pos(self):
        """Détecte la position de la base à partir des cases SAND dont l'île correspond à home."""
        if self.home_pos:
            return
        for (x, y), cell in self.game_map.all_cells.items():
            island = cell.get('island', {})
            if island and island.get('name') == self.home_name:
                self.home_pos = (x, y)
                print(f"🏠 Base détectée : {self.home_name} en ({x}, {y})")
                return

    def _get_island_positions(self):
        """Retourne UNIQUEMENT les plages (SAND) pour ne pas viser la forêt."""
        positions = []
        for (x, y), cell in self.game_map.all_cells.items():
            #On ne garde que le sable
            if cell.get("type") == "SAND": 
                island = cell.get('island', {})
                if island and island.get('name') in self.discovered_islands:
                    positions.append((x, y))
        return positions

    def _dist_nearest_island(self, cx, cy):
        """Distance de Chebyshev vers l'île découverte la plus proche."""
        positions = self._get_island_positions()
        if not positions:
            return None
        return min(max(abs(cx - ix), abs(cy - iy)) for ix, iy in positions)

    def _refresh_discovered_islands(self):
        """Re-vérifie auprès de l'API si de nouvelles îles sont passées KNOWN."""
        details = self.client.get_player_details()
        for di in details.get('discoveredIslands', []):
            island = di.get('island', {})
            state = di.get('islandState', '')
            name = island.get('name', '')
            if name and state == 'KNOWN' and name not in self.discovered_islands:
                self.discovered_islands.add(name)
                print(f"✅ Nouvelle île validée : {name} — elle recharge maintenant !")
                self.game_map.display(self.discovered_islands)

    def _cooldown_timer(self):
        """Affiche un compte à rebours visuel de 5 secondes."""
        bar_len = 20
        for i in range(50):
            elapsed = (i + 1) / 10
            ratio = min(elapsed / 5.0, 1.0)
            filled = int(bar_len * ratio)
            bar = "█" * filled + "░" * (bar_len - filled)
            remaining = max(0, 5.0 - elapsed)
            color = "\033[31m" if remaining > 3 else "\033[33m" if remaining > 1 else "\033[32m"
            sys.stdout.write(f"\r{color}⏳ [{bar}] {remaining:.1f}s\033[0m")
            sys.stdout.flush()
            time.sleep(0.1)
        sys.stdout.write(f"\r\033[32m✅ [{'█' * bar_len}] Prêt !    \033[0m\n")
        sys.stdout.flush()

    def pay_all_taxes(self):
        """Récupère et paye toutes les taxes dues."""
        taxes = self.client.get_taxes(status="DUE")
        if not taxes:
            print("Aucune taxe à payer.")
            return
        paid = False
        for tax in taxes:
            print(f"Paiement de la taxe {tax['id']} (montant: {tax.get('amount', '?')})...")
            try:
                self.client.pay_tax(tax['id'])
                print(f"  ✓ Taxe {tax['id']} payée !")
                paid = True
            except Exception as e:
                print(f"  ✗ Erreur : {e}")
        if paid:
            print("Bateau remorqué vers la base.")
    
    def _is_navigable(self, x, y):
        """Vérifie si une case est praticable (Mer, Sable, ou Brouillard)."""
        if (x, y) not in self.game_map.all_cells:
            return True # Le brouillard est navigable (c'est notre but !)
        cell_type = self.game_map.all_cells[(x, y)].get("type", "")
        return cell_type in ["SEA", "OCEAN", "SAND", "PORT"]

    def _get_nearest_target(self, start_x, start_y, target_type="UNKNOWN"):
        """BFS avec un peu d'aléatoire pour ne pas toujours privilégier le Nord."""
        from collections import deque
        import random # 👈 ON AJOUTE CECI
        
        queue = deque([(start_x, start_y, 0)])
        visited = {(start_x, start_y)}
        
        while queue:
            cx, cy, dist = queue.popleft()
            
            if target_type == "UNKNOWN" and (cx, cy) not in self.game_map.all_cells:
                return cx, cy, dist
            if target_type == "ISLAND" and (cx, cy) in self._get_island_positions():
                return cx, cy, dist
                
            if dist > 60:
                continue

            # 👈 LA CORRECTION EST ICI
            directions = [(0, -1), (0, 1), (1, 0), (-1, 0)]
            # Si on cherche du brouillard, on mélange les priorités (N, S, E, W) !
            if target_type == "UNKNOWN":
                random.shuffle(directions)

            for dx, dy in directions:
                nx, ny = cx + dx, cy + dy
                if (nx, ny) not in visited:
                    if self._is_navigable(nx, ny):
                        visited.add((nx, ny))
                        queue.append((nx, ny, dist + 1))
                        
        return None, None, 999

    def _get_next_step_to(self, start_x, start_y, target_x, target_y):
        """
        Calcule SEULEMENT LE PROCHAIN PAS pour aller vers (target_x, target_y) avec BFS.
        """
        from collections import deque
        queue = deque([((start_x, start_y), [])]) # File de tuples: (position, chemin_pris)
        visited = {(start_x, start_y)}
        directions = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
        
        while queue:
            (cx, cy), path = queue.popleft()
            
            if cx == target_x and cy == target_y:
                return path[0] if path else "E" # On retourne la première direction du chemin
                
            for dir_name, (dx, dy) in directions.items():
                nx, ny = cx + dx, cy + dy
                if (nx, ny) not in visited and self._is_navigable(nx, ny):
                    visited.add((nx, ny))
                    queue.append(((nx, ny), path + [dir_name]))
                    
        return "E" 