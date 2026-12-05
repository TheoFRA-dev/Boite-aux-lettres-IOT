#!/usr/bin/env python3
"""
Simulateur de boîte aux lettres connectée (à lancer sur le Raspberry Pi).

Il sert à tester la liaison Raspberry Pi <-> site web AVANT de brancher les vrais capteurs :
  - il publie toutes les 3 secondes un état (JSON) sur le topic boiteauxlettres/etat ;
  - appuyez sur Entrée pour simuler l'arrivée (ou le retrait) du courrier ;
  - il affiche les commandes envoyées depuis le site (topic boiteauxlettres/commande).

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
# Configuration
# ---------------------------------------------------------------------------
BROKER = "localhost"   # Mosquitto tourne sur le Raspberry lui-même
PORT = 1883            # port MQTT classique (le site, lui, passe par le port WebSocket 9001)
TOPIC_ETAT = "boiteauxlettres/etat"
TOPIC_COMMANDE = "boiteauxlettres/commande"
INTERVALLE_S = 3       # une publication toutes les 3 secondes

courrier = False       # état simulé de la boîte


def mesures():
    """Fabrique un état au format attendu par le site."""
    distance = 8 if courrier else 30  # une lettre posée réduit la distance mesurée
    return {
        "courrier": courrier,
        "distance_cm": round(distance + random.uniform(-1.5, 1.5), 1),
        "luminosite": random.randint(35, 60),
        "timestamp": datetime.now().isoformat(timespec="seconds"),  # ex : 2026-12-04T15:42:03
    }


def publier_etat(client):
    message = json.dumps(mesures())
    # retain=True : le broker garde le dernier état et l'envoie dès qu'on ouvre le site
    client.publish(TOPIC_ETAT, message, qos=1, retain=True)
    print("-> état publié :", message)


def on_connect(client, userdata, flags, code, properties=None):
    # Fonctionne avec paho-mqtt 1.x (4 paramètres) et 2.x (5 paramètres)
    if code == 0:
        print(f"Connecté au broker {BROKER}:{PORT}")
        client.subscribe(TOPIC_COMMANDE, qos=1)
    else:
        print("Connexion refusée par le broker, code :", code)


def on_message(client, userdata, msg):
    global courrier
    try:
        action = json.loads(msg.payload.decode("utf-8")).get("action")
    except (ValueError, AttributeError):
        print("<- commande illisible :", msg.payload)
        return

    print("<- commande reçue :", action)
    if action == "reset":
        courrier = False            # le courrier a été relevé
        print("   boîte remise à « vide »")
        publier_etat(client)
    elif action == "silence_buzzer":
        print("   (ici : couper le buzzer)")
    elif action == "test":
        print("   (ici : faire un bip et allumer la LED)")
    else:
        print("   action inconnue, ignorée")


def creer_client():
    identifiant = "boite-aux-lettres-pi"
    if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt 2.x
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identifiant)
    return mqtt.Client(client_id=identifiant)  # paho-mqtt 1.x


def ecouter_clavier(client):
    """Chaque appui sur Entrée inverse l'état du courrier."""
    global courrier
    while True:
        try:
            input()
        except EOFError:
            return  # pas de clavier (lancé comme service) : on ignore
        courrier = not courrier
        print("*** courrier", "DÉPOSÉ ***" if courrier else "RETIRÉ ***")
        publier_etat(client)


def main():
    client = creer_client()
    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(BROKER, PORT, keepalive=60)
    except OSError as erreur:
        print(f"Impossible de joindre le broker {BROKER}:{PORT} ({erreur}).")
        print("Mosquitto est-il démarré ?  ->  sudo systemctl status mosquitto")
        sys.exit(1)

    client.loop_start()  # gère le réseau (et les reconnexions) en arrière-plan
    threading.Thread(target=ecouter_clavier, args=(client,), daemon=True).start()
    print("Appuyez sur Entrée pour déposer / retirer du courrier. Ctrl + C pour quitter.")

    try:
        while True:
            publier_etat(client)
            time.sleep(INTERVALLE_S)
    except KeyboardInterrupt:
        print("\nArrêt du simulateur.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
