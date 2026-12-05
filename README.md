# Ma Boîte aux Lettres Connectée

Une boîte aux lettres équipée d'un Raspberry Pi détecte l'arrivée du courrier (capteur à ultrasons, capteur de lumière, buzzer). Une page web affiche son état en direct et permet d'envoyer des commandes à distance, le tout via MQTT.

| Sur téléphone | Sur ordinateur |
| :---: | :---: |
| <img src="docs/capture-telephone.jpg" alt="Page sur téléphone : courrier reçu" width="260"> | <img src="docs/capture-ordinateur.jpg" alt="Page sur ordinateur : courrier reçu" width="520"> |

## Contenu du dépôt

| Fichier | Rôle |
| --- | --- |
| `web/index.html` | La page de supervision (un seul fichier : HTML, CSS et JavaScript). |
| `raspberry/simulateur.py` | Un faux Raspberry pour tester la liaison avant de brancher les capteurs. |
| `docs/` | Captures d'écran. |

## Comment ça marche

```
 Capteurs ──► Programme Python ──(MQTT, port 1883)──► Mosquitto ──(WebSocket, port 9001)──► Page web
 (Raspberry)    (Raspberry)                           (Raspberry)                          (téléphone)
                      ◄──────────────── commandes : boiteauxlettres/commande ◄────────────────
```

- Le programme du Raspberry publie l'état de la boîte sur le topic `boiteauxlettres/etat` :
  ```json
  {"courrier": true, "distance_cm": 8, "luminosite": 42, "timestamp": "2026-12-04T15:42:03"}
  ```
- La page s'abonne à ce topic et se met à jour à chaque message.
- Les boutons de la page publient sur `boiteauxlettres/commande` :
  `{"action": "reset"}`, `{"action": "silence_buzzer"}` ou `{"action": "test"}`.
- **Mosquitto** est le « broker » : le relais qui fait passer les messages dans les deux sens. Il tourne sur le Raspberry.
- Un navigateur ne sait pas parler MQTT directement : il passe par un **WebSocket**. Mosquitto doit donc ouvrir un second port (9001) en plus du port MQTT habituel (1883).

## Ce qu'il vous faut

- Un Raspberry Pi avec Raspberry Pi OS, connecté au Wi-Fi.
- Un ordinateur pour se connecter au Raspberry en SSH.
- Le téléphone qui filmera la démo, **sur le même Wi-Fi que le Raspberry**, avec accès à Internet (la page télécharge la librairie mqtt.js et sa police au chargement).

Dans les commandes ci-dessous, remplacez :
- `UTILISATEUR` par votre nom d'utilisateur sur le Raspberry (celui choisi à l'installation) ;
- `IP_DU_PI` par l'adresse IP du Raspberry (étape 1).

---

## Étape 1 — Se connecter au Raspberry et noter son adresse IP

1. Si SSH n'est pas encore activé, sur le Raspberry (clavier + écran) : `sudo raspi-config`, puis **Interface Options → SSH → Yes**.
2. Depuis l'ordinateur, ouvrez PowerShell (Windows) ou un terminal (Mac/Linux) :
   ```bash
   ssh UTILISATEUR@raspberrypi.local
   ```
   Si `raspberrypi.local` ne répond pas, utilisez l'IP affichée par votre box internet.
3. Sur le Raspberry, affichez son adresse IP et notez la première :
   ```bash
   hostname -I
   ```
   Exemple : `192.168.1.42`.
4. Réglez le fuseau horaire, sinon les heures affichées sur la page seront décalées (souvent d'une heure) :
   ```bash
   sudo timedatectl set-timezone Europe/Brussels
   ```
   (`Europe/Paris` en France). Vérifiez avec `date`.

## Étape 2 — Installer Mosquitto et la librairie MQTT pour Python

```bash
sudo apt update
sudo apt install -y mosquitto mosquitto-clients python3-paho-mqtt
```

Mosquitto démarre tout seul, maintenant et à chaque démarrage du Raspberry.

## Étape 3 — Ouvrir le port WebSocket 9001 dans Mosquitto

Copiez-collez ce bloc en entier : il crée le fichier de configuration `/etc/mosquitto/conf.d/boite.conf`.

```bash
sudo tee /etc/mosquitto/conf.d/boite.conf > /dev/null <<'EOF'
listener 1883
listener 9001
protocol websockets
allow_anonymous true
EOF
```

- `listener 1883` : le port MQTT classique, utilisé par le programme Python.
- `listener 9001` + `protocol websockets` : le port utilisé par la page web.
- `allow_anonymous true` : pas de mot de passe. Depuis la version 2, Mosquitto refuse sinon toute connexion. C'est acceptable pour une démo sur votre réseau local, pas pour un broker ouvert sur Internet.

> N'ajoutez jamais de commentaire en fin de ligne (`allow_anonymous true # ...`) : Mosquitto le lirait comme une valeur et refuserait de démarrer.
> Si un autre fichier de `/etc/mosquitto/conf.d/` contient déjà `listener 1883`, n'ajoutez que les lignes `listener 9001` et `protocol websockets`.

Redémarrez Mosquitto, puis vérifiez qu'il écoute bien sur les deux ports :

```bash
sudo systemctl restart mosquitto
sudo ss -ltnp | grep mosquitto
```

Vous devez voir deux lignes, l'une avec `:1883` et l'autre avec `:9001`. Sinon, la cause est indiquée par :

```bash
sudo systemctl status mosquitto
sudo tail -n 20 /var/log/mosquitto/mosquitto.log
```

## Étape 4 — Tester Mosquitto tout seul

Ouvrez **deux** connexions SSH vers le Raspberry.

Dans la première, écoutez tous les messages de la boîte aux lettres :

```bash
mosquitto_sub -h localhost -t 'boiteauxlettres/#' -v
```

Dans la seconde, publiez un faux état :

```bash
mosquitto_pub -h localhost -t boiteauxlettres/etat -r -m '{"courrier": true, "distance_cm": 8, "luminosite": 42, "timestamp": "2026-12-04T15:42:03"}'
```

Le message doit apparaître dans la première fenêtre. L'option `-r` (« retain ») demande au broker de garder ce message : la page l'affichera dès son ouverture à l'étape 6. Laissez `mosquitto_sub` ouvert, il servira encore.

## Étape 5 — Copier le site et le simulateur sur le Raspberry

Sur l'**ordinateur**, dans PowerShell, placez-vous dans le dossier du dépôt, puis copiez les deux dossiers :

```bash
cd C:\Users\Theo\Downloads\Boite-aux-lettres-IOT
ssh UTILISATEUR@IP_DU_PI mkdir -p boite
scp -r web raspberry UTILISATEUR@IP_DU_PI:boite/
```

Sur le Raspberry, vous avez maintenant `~/boite/web/index.html` et `~/boite/raspberry/simulateur.py`.

## Étape 6 — Faire servir la page par le Raspberry et l'ouvrir sur le téléphone

Sur le Raspberry :

```bash
cd ~/boite/web
python3 -m http.server 8000
```

Laissez cette fenêtre ouverte : c'est le petit serveur web (Ctrl + C pour l'arrêter).

Sur le téléphone, connecté au **même Wi-Fi**, ouvrez :

```
http://IP_DU_PI:8000
```

Ce qui doit s'afficher :
- en haut à droite, **le point vert « Connecté »** ;
- grâce au message gardé à l'étape 4 : « Courrier reçu ! », avec la boîte rouge et le bord rayé « Par avion ».

Vous n'avez aucune adresse à régler dans la page. Avec `BROKER_URL = "auto"` (le réglage par défaut), elle se connecte au broker de la machine qui l'a servie, ici `ws://IP_DU_PI:9001`.

> Ouvrez bien l'adresse en `http://` et non en `https://`. Une page en https n'a pas le droit de se connecter à un broker en `ws://` (voir « Héberger le site en ligne » plus bas).

## Étape 7 — Tester toute la chaîne avec le simulateur

Dans une autre connexion SSH :

```bash
cd ~/boite/raspberry
python3 simulateur.py
```

- Toutes les 3 secondes, le simulateur publie des mesures : les jauges bougent sur le téléphone.
- Appuyez sur **Entrée** dans le terminal : le courrier est « déposé ». Sur la page, la carte devient une enveloppe « Par avion », le tampon de la poste s'abat, et l'historique note « Nouveau courrier détecté ! ».
- Sur le téléphone, touchez **« J'ai relevé le courrier »**. Le terminal affiche `<- commande reçue : reset`, et la page revient à « Boîte vide ».
- Essayez aussi **« Couper l'alarme »** et **« Tester le système »**.

Si tout ceci fonctionne, la liaison Raspberry ↔ site est prête. Arrêtez le simulateur avec Ctrl + C.

## Étape 8 — Brancher votre vrai programme

Votre programme doit faire deux choses : publier l'état et écouter les commandes. Le fichier `raspberry/simulateur.py` est un exemple complet et commenté. Il marche avec les deux versions de paho-mqtt que l'on trouve sur Raspberry Pi OS (1.x et 2.x) : reprenez ses fonctions `creer_client`, `on_connect` et `on_message`.

**Publier l'état**, à chaque changement et régulièrement (toutes les 2 à 5 secondes) pour que les jauges restent en direct :

```python
import json
from datetime import datetime

def publier_etat(client, courrier, distance_cm, luminosite):
    etat = {
        "courrier": courrier,              # True ou False
        "distance_cm": distance_cm,        # nombre, en centimètres
        "luminosite": luminosite,          # nombre de 0 à 100 (voir LUMINOSITE_MAX)
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    }
    # retain=True : la page affiche le dernier état dès son ouverture
    client.publish("boiteauxlettres/etat", json.dumps(etat), qos=1, retain=True)
```

**Écouter les commandes** : abonnez-vous à `boiteauxlettres/commande` dans `on_connect`, puis réagissez dans `on_message` :

```python
def on_message(client, userdata, msg):
    action = json.loads(msg.payload.decode("utf-8")).get("action")
    if action == "reset":
        ...  # le courrier a été relevé : remettre l'état à « vide », puis republier l'état
    elif action == "silence_buzzer":
        ...  # couper le buzzer
    elif action == "test":
        ...  # bip court + LED, pour montrer que tout répond
```

Points d'attention :
- Les noms de topics et de champs doivent être **exactement** ceux ci-dessus, majuscules comprises.
- Si votre capteur de lumière renvoie autre chose que 0 à 100 (par exemple 0 à 1023), convertissez la valeur dans le programme, ou changez `LUMINOSITE_MAX` et `LUMINOSITE_UNITE` en haut du script de `index.html`.
- Après un `reset`, republiez tout de suite l'état, pour que la page se mette à jour sans attendre.

## Étape 9 (facultative) — Tout lancer automatiquement au démarrage du Raspberry

Mosquitto démarre déjà tout seul. Il reste le petit serveur web et votre programme. Les blocs ci-dessous créent deux services. `$USER` et `$HOME` sont remplacés automatiquement par votre nom d'utilisateur et votre dossier personnel.

Le serveur web :

```bash
sudo tee /etc/systemd/system/boite-site.service > /dev/null <<EOF
[Unit]
Description=Site de la boite aux lettres (port 8000)
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$HOME/boite/web
ExecStart=/usr/bin/python3 -m http.server 8000
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
```

Le programme. Remplacez `simulateur.py` par le nom de votre programme quand il sera prêt :

```bash
sudo tee /etc/systemd/system/boite-programme.service > /dev/null <<EOF
[Unit]
Description=Programme de la boite aux lettres
After=mosquitto.service network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$HOME/boite/raspberry
ExecStart=/usr/bin/python3 $HOME/boite/raspberry/simulateur.py
Environment=PYTHONUNBUFFERED=1
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
```

Activez-les et démarrez-les :

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now boite-site boite-programme
```

Pour voir ce que fait le programme : `journalctl -u boite-programme -f`.

---

## Dépannage

| Ce que vous voyez | Cause probable | Que faire |
| --- | --- | --- |
| La page ne s'ouvre pas du tout | Le serveur web ne tourne pas, ou l'IP est fausse | Relancer `python3 -m http.server 8000` (étape 6) et vérifier l'IP avec `hostname -I`. |
| Point rouge, bandeau « Impossible de se connecter au broker » | Mosquitto arrêté, port 9001 fermé, ou téléphone sur un autre réseau | `sudo ss -ltnp \| grep mosquitto` doit montrer `:9001` (étape 3). Le téléphone doit être sur le même Wi-Fi : pas en 4G, pas sur un Wi-Fi « invités » isolé. |
| Bandeau « Connexion refusée par le broker » | Il manque `allow_anonymous true`, ou les identifiants sont faux | Revoir l'étape 3, puis recharger la page. |
| Bandeau « Librairie MQTT introuvable » | Le téléphone n'a pas Internet | Activer Internet sur le téléphone : la page télécharge mqtt.js au chargement. |
| Bandeau « Connexion non sécurisée bloquée » | La page est ouverte en `https://` | Ouvrir `http://IP_DU_PI:8000`, ou passer à un broker en `wss://`. |
| Point vert, mais « En attente des données… » | Le programme du Pi ne publie pas, ou pas sur le bon topic | Regarder la fenêtre `mosquitto_sub` de l'étape 4 : un message doit arriver sur `boiteauxlettres/etat`. |
| Les boutons répondent « Commande envoyée » mais le Pi ne réagit pas | Le programme n'écoute pas `boiteauxlettres/commande` | Dans `mosquitto_sub`, la commande doit apparaître à chaque clic. Si oui, vérifier l'abonnement dans `on_connect`. |
| Les heures sont décalées d'une heure | Fuseau horaire du Raspberry | `sudo timedatectl set-timezone Europe/Brussels` (étape 1). |
| L'IP du Raspberry change d'un jour à l'autre | La box attribue les adresses au hasard | Réserver une adresse fixe pour le Raspberry dans les réglages de la box. |

Pour effacer le faux message gardé à l'étape 4 : `mosquitto_pub -h localhost -t boiteauxlettres/etat -r -n`.

## Astuce pour le tournage

Pour filmer ailleurs qu'à la maison, activez le **partage de connexion** du téléphone et connectez-y le Raspberry. Le téléphone et le Pi sont alors sur le même réseau, et le téléphone garde Internet. L'adresse IP du Pi change : refaites `hostname -I`. Testez cette configuration avant le jour du tournage.

## Réglages de la page

Tout se trouve en haut du `<script>` de `web/index.html`, section « 1. CONFIGURATION » :

| Réglage | Par défaut | Rôle |
| --- | --- | --- |
| `BROKER_URL` | `"auto"` | Adresse du broker. `"auto"` = la machine qui sert la page, port 9001. Sinon, une adresse complète : `"ws://192.168.1.42:9001"`. |
| `TOPIC_ETAT`, `TOPIC_COMMANDE` | `boiteauxlettres/etat`, `boiteauxlettres/commande` | Doivent être identiques à ceux du programme Python. |
| `MQTT_UTILISATEUR`, `MQTT_MOT_DE_PASSE` | vides | Pour un broker protégé. Attention : lisibles par toute personne qui ouvre la page. |
| `DISTANCE_MAX_CM` | `50` | Distance qui remplit entièrement la jauge. |
| `LUMINOSITE_MAX`, `LUMINOSITE_UNITE` | `100`, `"%"` | Échelle et unité de la jauge de luminosité. |
| `HISTORIQUE_MAX` | `50` | Nombre de lignes gardées dans l'historique (en mémoire seulement). |

## Héberger le site en ligne (Railway, GitHub Pages…)

C'est possible, mais un site en ligne est servi en `https://`. Le navigateur exige alors un broker **chiffré** (`wss://`), ce que n'est pas le Mosquitto de votre réseau local. Il faut donc un broker dans le cloud, par exemple HiveMQ Cloud ou EMQX Cloud, qui ont des offres gratuites :

1. Créez le broker et un utilisateur dédié, limité aux topics `boiteauxlettres/#`.
2. Dans `index.html`, mettez son adresse WebSocket sécurisée dans `BROKER_URL` (par exemple `"wss://VOTRE-BROKER:8884/mqtt"`), et l'utilisateur dans `MQTT_UTILISATEUR` / `MQTT_MOT_DE_PASSE`.
3. Dans le programme Python, connectez-vous à ce broker en MQTT chiffré : `client.username_pw_set(utilisateur, mot_de_passe)`, `client.tls_set()`, puis `client.connect("VOTRE-BROKER", 8883)`.
4. Publiez `web/index.html` sur l'hébergeur de votre choix.

Pour une démo, la version locale des étapes 1 à 7 reste la plus simple et la plus fiable.
