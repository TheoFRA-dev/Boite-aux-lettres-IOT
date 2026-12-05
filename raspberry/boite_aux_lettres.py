"""
Projet IoT - Boite aux lettres connectee
-----------------------------------------
Logique :
1. Le capteur ultrason (a l'interieur) detecte qu'un objet/une lettre
   est tombee dans la boite (distance qui diminue brutalement).
2. On ouvre alors une "fenetre de confirmation" de quelques secondes.
3. Si, PENDANT cette fenetre, le capteur de luminosite confirme aussi
   un changement (la lumiere qui entrait par la fente est bloquee par
   le courrier), alors on valide : COURRIER DETECTE.
4. Une fois valide :
   - LED exterieure s'allume
   - Buzzer sonne, puis un rappel toutes les RAPPEL_ALARME_S secondes,
     jusqu'a "Couper l'alarme" ou "J'ai releve le courrier" depuis le site
   - LCD affiche un message
   - L'etat est publie en JSON via MQTT vers la page de supervision (web/index.html)

Liaison avec le site :
- Toutes les secondes, l'etat est publie sur <prefixe>boiteauxlettres/etat :
  {"courrier": true, "distance_cm": 8, "luminosite": 42, "timestamp": "2026-12-04T15:42:03"}
  (luminosite en pourcentage de 0 a 100, comme l'attend le site)
- Les commandes du site arrivent sur <prefixe>boiteauxlettres/commande :
  {"action": "reset"}, {"action": "silence_buzzer"} ou {"action": "test"}
- Le programme se connecte EN MEME TEMPS a tous les brokers "actifs" de la liste
  BROKERS : le Mosquitto du Raspberry (site servi en local) et un broker public
  (site en ligne sur Railway). Les deux versions du site marchent donc en parallele.

Fonctionne avec paho-mqtt 1.x et 2.x.
Lancement : python3 boite_aux_lettres.py      Arret : Ctrl + C
"""

import json
import queue
import time
from datetime import datetime

import grovepi
from grove_rgb_lcd import setRGB, setText
import paho.mqtt.client as mqtt

# ----------------------------------------------------------------------
# CONFIGURATION DES PORTS (a adapter selon ton branchement GrovePi+)
# ----------------------------------------------------------------------
PORT_ULTRASON = 7       # Port digital D7 (capteur de distance)
PORT_LUMIERE = 0        # Port analogique A0
PORT_LED = 4            # Port digital D4 (LED exterieure)
PORT_BUZZER = 6         # Port digital D6
# L'ecran LCD RGB se branche sur un port I2C du GrovePi+

# ----------------------------------------------------------------------
# SEUILS A CALIBRER SELON TA BOITE (fais des tests avant la demo !)
# ----------------------------------------------------------------------
SEUIL_DISTANCE_CM = 15      # en dessous de cette distance -> objet detecte
SEUIL_LUMIERE = 100         # valeur brute du capteur (0 a 1023) : en dessous -> lumiere bloquee
FENETRE_CONFIRMATION = 5    # secondes pendant lesquelles on attend la 2e validation
DUREE_BUZZER = 1.5          # duree du bip en secondes
RAPPEL_ALARME_S = 10        # rappel sonore toutes les X secondes tant que le courrier
                            # n'est pas releve (0 = un seul bip, sans rappel)
LECTURES_VIDE_POUR_REARMER = 3  # apres un reset ou une fausse alerte, la detection ne
                                # repart qu'apres X mesures de suite "boite vide"
INTERVALLE_S = 1            # une mesure (et une publication) par seconde

# ----------------------------------------------------------------------
# CONFIGURATION MQTT
# ----------------------------------------------------------------------
TOPIC_ETAT = "boiteauxlettres/etat"
TOPIC_COMMANDE = "boiteauxlettres/commande"

BROKERS = [
    # Mosquitto installe sur le Raspberry : utilise par le site servi en local
    # (http://IP_DU_PI:8000). Topics sans prefixe.
    {"nom": "local", "actif": True,
     "hote": "localhost", "port": 1883, "tls": False, "prefixe": ""},

    # Broker public gratuit : utilise par le site en ligne (Railway).
    # Port 8886 = MQTT chiffre avec un certificat reconnu partout.
    # (Ne pas prendre 8883 : il exige le certificat propre a mosquitto.org.)
    # Le prefixe rend les topics uniques sur ce broker partage par tout le monde :
    # il doit etre IDENTIQUE a EN_LIGNE.prefixe dans web/index.html.
    {"nom": "en ligne", "actif": True,
     "hote": "test.mosquitto.org", "port": 8886, "tls": True, "prefixe": "bal-f876fa60/"},
]

# ----------------------------------------------------------------------
# ETAT GLOBAL (notre petite machine a etats)
# ----------------------------------------------------------------------
etat = {
    "ultrason_detecte": False,       # 1ere validation en attente
    "heure_premiere_detection": None,
    "courrier_confirme": False,      # double validation obtenue
    "buzzer_force_silence": False,   # commande distante de silence
    "heure_alarme": 0,               # dernier bip de l'alarme
    # La detection se declenche sur une distance qui DIMINUE : apres un reset ou une
    # fausse alerte, on attend d'avoir revu la boite vide avant de la reactiver.
    # Sinon, une lettre encore presente redeclencherait l'alarme dans la seconde.
    "detection_armee": True,
    "lectures_vides": 0,
}

# Les commandes recues par MQTT arrivent dans un autre fil d'execution que la
# boucle principale. Le GrovePi n'aime pas etre pilote par deux fils en meme
# temps (erreurs I2C) : on les met dans cette file, et c'est la boucle
# principale qui les execute.
commandes = queue.Queue()


# ----------------------------------------------------------------------
# CALLBACKS MQTT (userdata = le broker concerne, voir creer_client)
# ----------------------------------------------------------------------
def on_connect(client, broker, flags, code, properties=None):
    # Signature compatible paho-mqtt 1.x (4 parametres) et 2.x (5 parametres)
    if code == 0:
        broker["connecte"] = True
        print(f"[MQTT] Connecte au broker {broker['nom']} ({broker['hote']}:{broker['port']})")
        client.subscribe(broker["prefixe"] + TOPIC_COMMANDE, qos=1)
    else:
        print(f"[MQTT] Connexion refusee par le broker {broker['nom']} (code {code})")


def on_disconnect(client, broker, *args):
    if broker.get("connecte"):
        print(f"[MQTT] Deconnecte du broker {broker['nom']}, nouvelle tentative automatique...")
    broker["connecte"] = False


def on_message(client, broker, msg):
    """Reception d'une commande a distance (format JSON)."""
    try:
        action = json.loads(msg.payload.decode("utf-8")).get("action")
    except (ValueError, AttributeError):
        print(f"[MQTT] Commande illisible ignoree : {msg.payload!r}")
        return
    print(f"[MQTT] Commande recue (broker {broker['nom']}) : {action}")
    commandes.put(action)


def creer_client(broker):
    """Prepare la connexion a un broker. Elle s'etablit (et se retablit) toute seule."""
    prefixe = broker["prefixe"].strip("/")
    identifiant = (prefixe + "-" if prefixe else "") + "boite-aux-lettres-pi"
    if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt 2.x
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identifiant)
    else:                                    # paho-mqtt 1.x
        client = mqtt.Client(client_id=identifiant)
    broker["connecte"] = False
    client.user_data_set(broker)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    if broker.get("utilisateur"):
        client.username_pw_set(broker["utilisateur"], broker.get("mot_de_passe", ""))
    if broker["tls"]:
        client.tls_set()
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    # connect_async + loop_start : si le broker ne repond pas (pas d'Internet,
    # Mosquitto arrete...), la boite continue de marcher et la connexion est
    # retentee en arriere-plan.
    client.connect_async(broker["hote"], broker["port"], keepalive=30)
    client.loop_start()
    print(f"[MQTT] Connexion au broker {broker['nom']} ({broker['hote']}:{broker['port']})...")
    return client


# ----------------------------------------------------------------------
# FONCTIONS CAPTEURS
# ----------------------------------------------------------------------
def lire_distance():
    """Lit la distance en cm via le capteur ultrason."""
    try:
        return grovepi.ultrasonicRead(PORT_ULTRASON)
    except IOError:
        print("[ERREUR] Lecture ultrason impossible")
        return None


def lire_lumiere():
    """Lit la valeur analogique de luminosite (0 a 1023)."""
    try:
        return grovepi.analogRead(PORT_LUMIERE)
    except IOError:
        print("[ERREUR] Lecture luminosite impossible")
        return None


# ----------------------------------------------------------------------
# ACTIONS DE SORTIE
# ----------------------------------------------------------------------
def ecrire(port, valeur):
    """Allume (1) ou eteint (0) une sortie, sans planter en cas d'erreur I2C."""
    try:
        grovepi.digitalWrite(port, valeur)
    except IOError:
        print(f"[ERREUR] Ecriture impossible sur le port D{port}")


def afficher(texte, rouge, vert, bleu):
    try:
        setRGB(rouge, vert, bleu)
        setText(texte)
    except IOError:
        print("[ERREUR] Ecran LCD injoignable")


def afficher_etat():
    """Met LED et ecran en accord avec l'etat de la boite."""
    if etat["courrier_confirme"]:
        ecrire(PORT_LED, 1)
        afficher("Courrier recu !", 255, 0, 0)
    else:
        ecrire(PORT_LED, 0)
        afficher("Boite vide", 0, 255, 0)


def bip(duree=DUREE_BUZZER):
    ecrire(PORT_BUZZER, 1)
    time.sleep(duree)
    ecrire(PORT_BUZZER, 0)


def publier_etat(clients, distance, lumiere, qos=0):
    """Envoie l'etat au site, sur tous les brokers connectes."""
    message = json.dumps({
        "courrier": etat["courrier_confirme"],
        "distance_cm": distance,
        "luminosite": round(lumiere * 100 / 1023),            # en % (0 a 100)
        "timestamp": datetime.now().replace(microsecond=0).isoformat(),  # 2026-12-04T15:42:03
    })
    for client, broker in clients:
        if broker["connecte"]:
            # retain=True : le broker garde le dernier etat et l'envoie
            # immediatement a une page qui vient de s'ouvrir
            client.publish(broker["prefixe"] + TOPIC_ETAT, message, qos=qos, retain=True)


def signaler_courrier(clients, distance, lumiere):
    """Double validation obtenue : LED + LCD + site, puis buzzer."""
    print("COURRIER DETECTE (double validation OK)")
    etat["courrier_confirme"] = True
    etat["ultrason_detecte"] = False
    afficher_etat()
    publier_etat(clients, distance, lumiere, qos=1)  # le site est prevenu tout de suite
    if not etat["buzzer_force_silence"]:
        bip()
    etat["heure_alarme"] = time.time()


def rappel_alarme():
    """Tant que le courrier n'est pas releve, un petit bip regulier."""
    if RAPPEL_ALARME_S <= 0 or etat["buzzer_force_silence"]:
        return
    if time.time() - etat["heure_alarme"] >= RAPPEL_ALARME_S:
        bip(0.3)
        etat["heure_alarme"] = time.time()


def tester_systeme():
    """Commande "test" : LED qui clignote + bip + message, SANS changer l'etat."""
    print("[TEST] Test du systeme demande depuis le site")
    afficher("Test du systeme", 0, 0, 255)
    for _ in range(3):
        ecrire(PORT_LED, 1)
        time.sleep(0.2)
        ecrire(PORT_LED, 0)
        time.sleep(0.2)
    bip(0.3)
    afficher_etat()  # remet LED et ecran comme avant le test


def desarmer_detection():
    etat["detection_armee"] = False
    etat["lectures_vides"] = 0


def surveiller_rearmement(distance):
    """Reactive la detection apres plusieurs mesures de suite "boite vide"."""
    if etat["detection_armee"]:
        return
    if distance >= SEUIL_DISTANCE_CM:
        etat["lectures_vides"] += 1
        if etat["lectures_vides"] >= LECTURES_VIDE_POUR_REARMER:
            etat["detection_armee"] = True
            print("[DETECTION] Boite vide confirmee : detection reactivee")
    else:
        etat["lectures_vides"] = 0


def traiter_commandes():
    """Execute les commandes recues du site depuis le dernier passage."""
    while True:
        try:
            action = commandes.get_nowait()
        except queue.Empty:
            return

        if action == "silence_buzzer":
            ecrire(PORT_BUZZER, 0)
            etat["buzzer_force_silence"] = True
            print("[ETAT] Alarme coupee")

        elif action == "reset":
            # L'utilisateur a releve son courrier -> on reinitialise
            etat["ultrason_detecte"] = False
            etat["courrier_confirme"] = False
            etat["buzzer_force_silence"] = False
            desarmer_detection()
            ecrire(PORT_BUZZER, 0)
            afficher_etat()
            print("[ETAT] Reinitialisation effectuee")

        elif action == "test":
            tester_systeme()

        else:
            print(f"[MQTT] Action inconnue ignoree : {action}")


# ----------------------------------------------------------------------
# BOUCLE PRINCIPALE : machine a etats de double validation
# ----------------------------------------------------------------------
def boucle_principale(clients):
    afficher_etat()

    while True:
        traiter_commandes()

        distance = lire_distance()
        lumiere = lire_lumiere()

        if distance is None or lumiere is None:
            time.sleep(1)
            continue

        if etat["courrier_confirme"]:
            # Deja confirme : on attend "J'ai releve le courrier" (reset)
            rappel_alarme()
        else:
            surveiller_rearmement(distance)

            # --- ETAPE 1 : premiere validation (ultrason) ---
            if (etat["detection_armee"] and not etat["ultrason_detecte"]
                    and distance < SEUIL_DISTANCE_CM):
                etat["ultrason_detecte"] = True
                etat["heure_premiere_detection"] = time.time()
                print(f"[DETECTION] Ultrason declenche (distance={distance}cm). "
                      f"En attente de confirmation lumiere...")
                afficher("Verification...", 255, 165, 0)  # orange = en cours de verification

            # --- ETAPE 2 : si premiere validation active, on verifie la lumiere ---
            if etat["ultrason_detecte"]:
                temps_ecoule = time.time() - etat["heure_premiere_detection"]

                if lumiere < SEUIL_LUMIERE:
                    # Double validation obtenue !
                    signaler_courrier(clients, distance, lumiere)

                elif temps_ecoule > FENETRE_CONFIRMATION:
                    # Fausse alerte : rien confirme dans le temps imparti
                    print("[DETECTION] Fausse alerte, pas de confirmation lumiere.")
                    etat["ultrason_detecte"] = False
                    desarmer_detection()  # pas de nouvel essai tant que l'objet est la
                    afficher_etat()

        # Etat publie a chaque tour, meme quand rien ne change : le site garde
        # ses jauges a jour, et une page ouverte en cours de route est servie.
        publier_etat(clients, distance, lumiere)

        time.sleep(INTERVALLE_S)


def main():
    grovepi.pinMode(PORT_LED, "OUTPUT")
    grovepi.pinMode(PORT_BUZZER, "OUTPUT")

    clients = [(creer_client(broker), broker) for broker in BROKERS if broker["actif"]]

    try:
        boucle_principale(clients)
    except KeyboardInterrupt:
        print("Arret du programme.")
    finally:
        ecrire(PORT_LED, 0)
        ecrire(PORT_BUZZER, 0)
        for client, _ in clients:
            client.loop_stop()
            client.disconnect()


if __name__ == "__main__":
    main()
