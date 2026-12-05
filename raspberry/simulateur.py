#!/usr/bin/env python3
"""
Simulateur de boîte aux lettres connectée (à lancer sur le Raspberry Pi, ou sur un PC).

Il sert à tester la liaison Raspberry Pi <-> site web SANS les capteurs :
  - il publie toutes les 3 secondes un état (JSON) au même format que le vrai programme ;
  - appuyez sur Entrée pour simuler l'arrivée (ou le retrait) du courrier ;
  - il affiche les commandes envoyées depuis le site.
Comme le vrai programme (boite_aux_lettres.py), il se connecte en même temps au
Mosquitto du Raspberry (site local) et au broker public (site en ligne).

Ne le lancez jamais en même temps que boite_aux_lettres.py : les deux publieraient
des états contradictoires.

Installation (une seule fois) :  sudo apt install -y python3-paho-mqtt
Lancement :                      python3 simulateur.py
Arrêt :                          Ctrl + C
"""

import json
import random
import sys
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt

# ---------------------------------------------------------------------------
# Configuration : mêmes brokers et même préfixe que boite_aux_lettres.py
# ---------------------------------------------------------------------------
TOPIC_ETAT = "boiteauxlettres/etat"
TOPIC_COMMANDE = "boiteauxlettres/commande"
BROKERS = [
    {"nom": "local", "actif": True,
     "hote": "localhost", "port": 1883, "tls": False, "prefixe": ""},
    {"nom": "en ligne", "actif": True,
     "hote": "test.mosquitto.org", "port": 8886, "tls": True, "prefixe": "bal-f876fa60/"},
]
INTERVALLE_S = 3       # une publication toutes les 3 secondes

courrier = False       # état simulé de la boîte


def mesures():
    """Fabrique un état au format attendu par le site."""
    distance = 8 if courrier else 30  # une lettre posée réduit la distance mesurée
    return {
        "courrier": courrier,
        "distance_cm": round(distance + random.uniform(-1.5, 1.5), 1),
        "luminosite": random.randint(35, 60),
        "timestamp": datetime.now().replace(microsecond=0).isoformat(),  # ex : 2026-12-04T15:42:03
    }


def publier_etat(clients):
    message = json.dumps(mesures())
    for client, broker in clients:
        if broker["connecte"]:
            # retain=True : le broker garde le dernier état et l'envoie dès qu'on ouvre le site
            client.publish(broker["prefixe"] + TOPIC_ETAT, message, qos=1, retain=True)
    print("-> état publié :", message)


def on_connect(client, broker, flags, code, properties=None):
    # Fonctionne avec paho-mqtt 1.x (4 paramètres) et 2.x (5 paramètres)
    if code == 0:
        broker["connecte"] = True
        print(f"Connecté au broker {broker['nom']} ({broker['hote']}:{broker['port']})")
        client.subscribe(broker["prefixe"] + TOPIC_COMMANDE, qos=1)
    else:
        print(f"Connexion refusée par le broker {broker['nom']}, code :", code)


def on_disconnect(client, broker, *args):
    if broker.get("connecte"):
        print(f"Déconnecté du broker {broker['nom']}, nouvelle tentative automatique...")
    broker["connecte"] = False


def on_message(client, broker, msg):
    global courrier
    try:
        action = json.loads(msg.payload.decode("utf-8")).get("action")
    except (ValueError, AttributeError):
        print("<- commande illisible :", msg.payload)
        return

    print(f"<- commande reçue (broker {broker['nom']}) :", action)
    if action == "reset":
        courrier = False            # le courrier a été relevé
        print("   boîte remise à « vide »")
        publier_etat(CLIENTS)
    elif action == "silence_buzzer":
        print("   (ici : couper le buzzer)")
    elif action == "test":
        print("   (ici : faire un bip et allumer la LED)")
    else:
        print("   action inconnue, ignorée")


def creer_client(broker):
    prefixe = broker["prefixe"].strip("/")
    # Identifiant distinct de celui du vrai programme, pour ne jamais le déconnecter
    identifiant = (prefixe + "-" if prefixe else "") + "boite-simulateur"
    if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt 2.x
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identifiant)
    else:                                    # paho-mqtt 1.x
        client = mqtt.Client(client_id=identifiant)
    broker["connecte"] = False
    client.user_data_set(broker)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    if broker["tls"]:
        client.tls_set()
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.connect_async(broker["hote"], broker["port"], keepalive=30)
    client.loop_start()  # connexion et reconnexions gérées en arrière-plan
    print(f"Connexion au broker {broker['nom']} ({broker['hote']}:{broker['port']})...")
    return client


def ecouter_clavier():
    """Chaque appui sur Entrée inverse l'état du courrier."""
    global courrier
    while True:
        try:
            input()
        except EOFError:
            return  # pas de clavier (lancé comme service) : on ignore
        courrier = not courrier
        print("*** courrier", "DÉPOSÉ ***" if courrier else "RETIRÉ ***")
        publier_etat(CLIENTS)


CLIENTS = []


def main():
    CLIENTS.extend((creer_client(broker), broker) for broker in BROKERS if broker["actif"])
    if not CLIENTS:
        print("Aucun broker actif dans BROKERS.")
        sys.exit(1)

    threading.Thread(target=ecouter_clavier, daemon=True).start()
    print("Appuyez sur Entrée pour déposer / retirer du courrier. Ctrl + C pour quitter.")

    try:
        while True:
            publier_etat(CLIENTS)
            time.sleep(INTERVALLE_S)
    except KeyboardInterrupt:
        print("\nArrêt du simulateur.")
    finally:
        for client, _ in CLIENTS:
            client.loop_stop()
            client.disconnect()


if __name__ == "__main__":
    main()
