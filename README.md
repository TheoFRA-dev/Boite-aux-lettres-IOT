# Ma Boîte aux Lettres Connectée

Une boîte aux lettres équipée d'un Raspberry Pi et d'un GrovePi+ détecte l'arrivée du courrier : un capteur à ultrasons repère la lettre qui tombe, et un capteur de lumière le confirme. Une LED, un buzzer et un écran LCD préviennent sur place. Une page web affiche l'état en direct et permet d'agir à distance, le tout via MQTT.

| Sur téléphone | Sur ordinateur |
| :---: | :---: |
| <img src="docs/capture-telephone.jpg" alt="Page sur téléphone : courrier reçu" width="260"> | <img src="docs/capture-ordinateur.jpg" alt="Page sur ordinateur : courrier reçu" width="520"> |

## Sommaire

1. [Comment ça marche](#comment-ça-marche)
2. [Mode d'emploi du site](#mode-demploi-du-site)
3. [Le matériel](#le-matériel)
4. [Installation sur le Raspberry (version locale)](#installation-sur-le-raspberry-version-locale)
5. [Mettre le site en ligne (Railway)](#mettre-le-site-en-ligne-railway)
6. [Le jour de la démo](#le-jour-de-la-démo)
7. [Dépannage](#dépannage)
8. [Réglages](#réglages)
9. [Contenu du dépôt](#contenu-du-dépôt)

---

## Comment ça marche

Le site existe en **deux versions**, qui fonctionnent en même temps :

```
                                   ┌──► Mosquitto du Raspberry ──(ws, port 9001)──► Site LOCAL
 Capteurs ──► boite_aux_lettres.py ┤        (port 1883)                            http://IP_DU_PI:8000
 (GrovePi+)     (Raspberry Pi)     │                                               (même Wi-Fi que le Pi)
                                   └──► Broker public test.mosquitto.org ──(wss)──► Site EN LIGNE
                                            (port 8886, chiffré)                   https://….up.railway.app
                                                                                   (de partout, même en 4G)
                     ◄──────────── commandes du site (« J'ai relevé le courrier »…) ◄────────────
```

- **MQTT** est un système de messages : le programme du Raspberry *publie* l'état de la boîte, et le site s'y *abonne*. Les messages passent par un relais, le **broker**.
- Le programme se connecte **aux deux brokers à la fois** : le Mosquitto installé sur le Raspberry, et le broker public gratuit `test.mosquitto.org`.
- La page choisit toute seule : ouverte en `http://` depuis le Raspberry, elle utilise le broker local. Ouverte en `https://` depuis Railway, elle utilise le broker public.
- Sur le broker public, partagé par tout le monde, les topics commencent par un **préfixe secret** (`bal-f876fa60/`), commun à la page et au programme.

Les messages échangés :

| Topic | Qui publie | Contenu |
| --- | --- | --- |
| `boiteauxlettres/etat` | le Raspberry, toutes les secondes | `{"courrier": true, "distance_cm": 8, "luminosite": 42, "timestamp": "2026-12-04T15:42:03"}` |
| `boiteauxlettres/commande` | le site, à chaque bouton | `{"action": "reset"}`, `{"action": "silence_buzzer"}` ou `{"action": "test"}` |

Sur le broker public, ces deux topics deviennent `bal-f876fa60/boiteauxlettres/etat` et `bal-f876fa60/boiteauxlettres/commande`.

---

## Mode d'emploi du site

### Ouvrir le site
- **Version locale** : `http://IP_DU_PI:8000`, sur un appareil connecté au même Wi-Fi que le Raspberry.
- **Version en ligne** : l'adresse Railway du site (`https://….up.railway.app`), depuis n'importe où.

Le bas de la page rappelle le mode utilisé (local ou en ligne), le broker et les topics.

### Le point de connexion (en haut)
| Point | Signification |
| --- | --- |
| Vert, « Connecté » | Le site reçoit bien les messages du broker. |
| Orange, « Connexion… » | Connexion en cours, ou nouvelle tentative après une coupure. |
| Rouge, « Déconnecté » | Pas de liaison avec le broker. Un bandeau rouge explique pourquoi et quoi faire (voir [Dépannage](#dépannage)). |

### La carte principale
| Ce qui s'affiche | Signification |
| --- | --- |
| « En attente des données… » (boîte grisée et pâle) | Connecté, mais aucun message du Raspberry pour l'instant. |
| « Boîte vide » (boîte grise, drapeau baissé) | Pas de courrier. |
| « Courrier reçu ! » (boîte rouge ouverte, enveloppe, bord rayé « Par avion ») | Courrier détecté. Le tampon de la poste, en haut à droite, indique l'heure d'arrivée. |

À l'arrivée d'un courrier, la carte s'anime une fois : les bandes défilent, l'enveloppe sort de la boîte, puis le tampon s'abat.

« Dernière détection de courrier » donne l'heure de la dernière arrivée, par exemple « Aujourd'hui à 15h42 (il y a 3 min) ». Si le courrier était déjà là à l'ouverture de la page, elle affiche « déjà présent à l'ouverture de la page » : elle ne peut pas connaître son heure d'arrivée.

### Les capteurs
- **Distance** : ce que mesure l'ultrason, en cm. La barre est pleine à 50 cm.
- **Luminosité** : en pourcentage, de 0 (noir) à 100 (pleine lumière).
- Sous chaque jauge s'affiche l'heure de la dernière mesure. Elle change chaque seconde quand tout fonctionne.

### Les boutons
| Bouton | Ce qui se passe sur la boîte | Ce qui se passe sur le site |
| --- | --- | --- |
| **J'ai relevé le courrier** | LED éteinte, buzzer coupé, écran vert « Boite vide ». | La carte repasse à « Boîte vide ». |
| **Couper l'alarme** | Le buzzer arrête ses rappels. La LED reste allumée tant que le courrier n'est pas relevé. | Rien ne change : le courrier est toujours là. |
| **Tester le système** | La LED clignote 3 fois, un bip court, l'écran affiche « Test du systeme », puis tout revient comme avant. | Rien ne change : un test ne fait pas croire à un courrier. |

Les boutons sont grisés tant que le site n'est pas connecté au broker. Quand du courrier attend, « J'ai relevé le courrier » est souligné de bandes rouges et bleues.

> Videz la boîte **avant** d'appuyer sur « J'ai relevé le courrier ». Si la lettre est encore dedans, la boîte passe à « vide » et ne redonnera l'alerte qu'après avoir été vidée, puis avoir reçu une nouvelle lettre.

Après chaque clic, une notification apparaît en bas de l'écran :
- **verte** : la commande est envoyée et le broker l'a confirmée ;
- **orange** : le broker n'a pas encore confirmé, par exemple à cause d'une connexion instable. La commande sera renvoyée toute seule dès que possible, et le bouton reste en attente jusque-là ;
- **rouge** : l'envoi a échoué, la raison est indiquée.

### L'historique des événements
La liste, la plus récente en haut, garde la trace de tout ce qui s'est passé depuis l'ouverture de la page :
- **point rouge** : courrier détecté ;
- **point vert** : courrier relevé, boîte vide ;
- **point gris** : mesures de routine. Les messages identiques qui se suivent sont regroupés sur une ligne, avec leur nombre (par exemple « 12 messages ») ;
- **point bleu** : commandes envoyées ;
- **point foncé** : connexions et déconnexions ;
- **point orange** : messages illisibles ou commandes non confirmées.

L'historique n'est gardé que dans le navigateur : il repart de zéro quand on recharge la page. Le bouton **Vider** l'efface.

---

## Le matériel

Branchements sur le GrovePi+, tels que réglés en haut de `raspberry/boite_aux_lettres.py` :

| Élément | Port GrovePi+ | Rôle |
| --- | --- | --- |
| Capteur à ultrasons | D7 | Détecte la lettre qui tombe : la distance diminue brutalement. |
| Capteur de lumière | A0 | Confirme : la lettre bloque la lumière qui entre par la fente. |
| LED | D4 | Allumée tant que du courrier attend. |
| Buzzer | D6 | Bip à l'arrivée du courrier, puis rappel toutes les 10 s. |
| Écran LCD RGB | un port I2C | « Boite vide » (vert), « Verification... » (orange), « Courrier recu ! » (rouge). |

Un courrier n'est validé que si l'ultrason **puis** la lumière le confirment, dans un délai de 5 secondes. Sinon, c'est une fausse alerte, ignorée.

---

## Installation sur le Raspberry (version locale)

### Ce qu'il vous faut
- Le Raspberry Pi avec le GrovePi+ et sa librairie déjà installés : votre programme de capteurs fonctionne déjà.
- Le Raspberry connecté au Wi-Fi.
- Un ordinateur pour s'y connecter en SSH.
- Un téléphone sur le même Wi-Fi, avec Internet : la page télécharge la librairie mqtt.js et sa police.

Dans les commandes, remplacez `UTILISATEUR` par votre nom d'utilisateur sur le Raspberry, et `IP_DU_PI` par son adresse IP (étape 1).

### Étape 1 — Se connecter au Raspberry et noter son adresse IP

1. Si SSH n'est pas activé, sur le Raspberry : `sudo raspi-config`, puis **Interface Options → SSH → Yes**.
2. Depuis l'ordinateur, dans PowerShell :
   ```bash
   ssh UTILISATEUR@raspberrypi.local
   ```
   Si `raspberrypi.local` ne répond pas, utilisez l'IP affichée par votre box internet.
3. Sur le Raspberry, notez la première adresse affichée, par exemple `192.168.1.42` :
   ```bash
   hostname -I
   ```
4. Réglez le fuseau horaire, sinon les heures affichées sur le site seront décalées :
   ```bash
   sudo timedatectl set-timezone Europe/Brussels
   ```
   (`Europe/Paris` en France). Vérifiez avec `date`.

### Étape 2 — Installer Mosquitto et la librairie MQTT pour Python

```bash
sudo apt update
sudo apt install -y mosquitto mosquitto-clients python3-paho-mqtt
```

Mosquitto démarre tout seul, maintenant et à chaque démarrage du Raspberry.

### Étape 3 — Ouvrir le port WebSocket 9001 dans Mosquitto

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
- `allow_anonymous true` : pas de mot de passe. Depuis la version 2, Mosquitto refuse sinon toute connexion. C'est acceptable pour une démo sur votre réseau local.

> Mosquitto ne prévoit les commentaires qu'en début de ligne (une ligne qui commence par `#`). Un commentaire ajouté en fin de ligne peut être lu comme faisant partie de la valeur, et certaines options refusent alors de démarrer.
> Si un autre fichier de `/etc/mosquitto/conf.d/` contient déjà `listener 1883`, n'ajoutez que les lignes `listener 9001` et `protocol websockets`.

Redémarrez Mosquitto et vérifiez qu'il écoute bien :

```bash
sudo systemctl restart mosquitto
sudo ss -ltnp | grep mosquitto
```

Vous devez voir au moins une ligne contenant `:1883` et une ligne contenant `:9001`. En général, il y en a trois : `0.0.0.0:1883`, `[::]:1883` et `*:9001`. S'il manque `:1883` ou `:9001`, la cause est indiquée par :

```bash
sudo systemctl status mosquitto
sudo tail -n 20 /var/log/mosquitto/mosquitto.log
```

### Étape 4 — Tester Mosquitto tout seul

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

### Étape 5 — Copier le site et les programmes sur le Raspberry

Sur l'**ordinateur**, dans PowerShell, depuis le dossier du dépôt :

```bash
cd C:\Users\Theo\Downloads\Boite-aux-lettres-IOT
ssh UTILISATEUR@IP_DU_PI mkdir -p boite
scp -r web raspberry UTILISATEUR@IP_DU_PI:boite/
```

Sur le Raspberry, vous avez maintenant `~/boite/web/index.html`, `~/boite/raspberry/boite_aux_lettres.py` et `~/boite/raspberry/simulateur.py`.

### Étape 6 — Faire servir la page par le Raspberry et l'ouvrir sur le téléphone

Sur le Raspberry :

```bash
cd ~/boite/web
python3 -m http.server 8000
```

Laissez cette fenêtre ouverte : c'est le petit serveur web (Ctrl + C pour l'arrêter).

Sur le téléphone, connecté au **même Wi-Fi**, ouvrez `http://IP_DU_PI:8000`. Ce qui doit s'afficher :
- sous le titre, **le point vert « Connecté »** (sur un écran d'ordinateur, il est en haut à droite) ;
- grâce au message gardé à l'étape 4 : « Courrier reçu ! », avec la boîte rouge et le bord rayé. La page indique « déjà présent à l'ouverture de la page ».

Ouvrez bien l'adresse en `http://` : une page en `https://` passerait en mode en ligne.

### Étape 7 — Tester la liaison avec le simulateur (sans les capteurs)

Le simulateur imite la boîte, sans GrovePi. Dans une autre connexion SSH :

```bash
cd ~/boite/raspberry
python3 simulateur.py
```

- Toutes les 3 secondes, il publie des mesures : les jauges bougent sur le téléphone.
- Appuyez sur **Entrée** : le courrier est « déposé ». La page passe à « Courrier reçu ! » avec l'animation.
- Touchez **« J'ai relevé le courrier »** sur le téléphone : le terminal affiche `<- commande reçue (broker local) : reset`, et la page revient à « Boîte vide ».

Arrêtez le simulateur avec Ctrl + C. **Ne le lancez jamais en même temps que le vrai programme** : ils publieraient des états contradictoires.

### Étape 8 — Lancer le vrai programme de la boîte

`raspberry/boite_aux_lettres.py` est votre programme de capteurs, relié au site :

```bash
cd ~/boite/raspberry
python3 boite_aux_lettres.py
```

Le terminal doit afficher :

```
[MQTT] Connecte au broker local (localhost:1883)
[MQTT] Connecte au broker en ligne (test.mosquitto.org:8886)
```

Faites tomber une lettre dans la boîte : le terminal affiche `[DETECTION] Ultrason declenche...` puis `COURRIER DETECTE`, la LED s'allume, le buzzer sonne, et le site passe à « Courrier reçu ! ».

**Calibrer les seuils.** Le site affiche la distance et la luminosité en direct. Notez ce qu'il indique boîte vide, puis avec une lettre posée, et réglez en haut du programme :
- `SEUIL_DISTANCE_CM` : une valeur entre les deux distances lues ;
- `SEUIL_LUMIERE` : il est en valeur brute du capteur (0 à 1023), alors que le site affiche des pourcentages. Pour convertir : pourcentage × 10,23. Par exemple, 10 % sur le site correspond à 102.

**Ce qui a changé par rapport à votre programme d'origine** (la double validation, les ports et les seuils sont les mêmes) :
- l'état est publié toutes les secondes, même après la détection, pour que le site reste à jour ;
- la luminosité est envoyée en pourcentage, et l'heure sans microsecondes ;
- « Tester le système » ne fait plus croire à un courrier, et remet LED et écran comme avant ;
- le buzzer fait un rappel toutes les 10 secondes (`RAPPEL_ALARME_S`, 0 pour un seul bip), pour que « Couper l'alarme » serve à quelque chose ;
- après « J'ai relevé le courrier » ou une fausse alerte, la détection attend d'avoir revu la boîte vide pendant 3 mesures de suite (`LECTURES_VIDE_POUR_REARMER`) avant de repartir ;
- les commandes du site sont exécutées par la boucle principale, pour éviter les erreurs I2C du GrovePi quand deux parties du programme y accèdent en même temps ;
- le programme marche avec paho-mqtt 1.x et 2.x, et continue de fonctionner (LED, buzzer, écran) même si un broker ne répond pas.

### Étape 9 (facultative) — Tout lancer automatiquement au démarrage du Raspberry

Mosquitto démarre déjà tout seul. Il reste le serveur web et le programme. Les blocs ci-dessous créent deux services : `$USER` et `$HOME` y sont remplacés automatiquement par votre nom d'utilisateur et votre dossier personnel.

Avant de commencer, arrêtez le serveur web de l'étape 6, le simulateur et le programme s'ils tournent (Ctrl + C dans leur fenêtre). Sinon, le port 8000 resterait occupé et deux programmes se disputeraient la boîte.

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

Le programme de la boîte :

```bash
sudo tee /etc/systemd/system/boite-programme.service > /dev/null <<EOF
[Unit]
Description=Programme de la boite aux lettres
After=mosquitto.service network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$HOME/boite/raspberry
ExecStart=/usr/bin/python3 $HOME/boite/raspberry/boite_aux_lettres.py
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

Vérifiez qu'ils tournent :

```bash
systemctl is-active boite-site boite-programme
```

Les deux lignes doivent afficher `active`. Si l'une affiche `failed`, son détail s'obtient avec `systemctl status --no-pager boite-site` (ou `boite-programme`). Après avoir corrigé la cause, relancez :

```bash
sudo systemctl reset-failed boite-site boite-programme
sudo systemctl restart boite-site boite-programme
```

Pour suivre le programme en direct : `journalctl -u boite-programme -f`.

> Tant que le service tourne, ne lancez pas en plus un programme à la main, ni le simulateur ni une autre copie : ils se disputeraient la boîte. Pour reprendre la main, `sudo systemctl stop boite-programme`, puis `sudo systemctl start boite-programme` pour relancer le service.
> Après une modification du programme : `sudo systemctl restart boite-programme`.

---

## Mettre le site en ligne (Railway)

La version en ligne ne demande **aucun compte en plus** : elle utilise le broker public gratuit `test.mosquitto.org`, et le programme du Raspberry s'y connecte déjà (étape 8).

### 1. Déployer la page sur Railway
1. Sur Railway : **New Project → Deploy from GitHub repo**, puis choisissez `Boite-aux-lettres-IOT`.
2. Dans le service, onglet **Variables → New Variable** :
   ```
   RAILPACK_STATIC_FILE_ROOT = web
   ```
   La page n'est pas à la racine du dépôt mais dans `web/`. Sans cette variable, Railpack ne trouve rien à construire et s'arrête avec « Railpack n'a pas pu déterminer comment construire l'application ».
3. Railway affiche « 1 Changement » : cliquez sur **Déployer** dans le bandeau violet en haut à gauche, ou appuyez sur Maj + Entrée. Le menu « Redeploy » d'un ancien déploiement, lui, ne prend pas la nouvelle variable.
4. Onglet **Settings → Networking → Generate Domain** : Railway donne l'adresse publique du site (`https://….up.railway.app`).

Ensuite, chaque envoi sur GitHub redéploie le site tout seul.

### 2. Vérifier
1. Ouvrez l'adresse Railway sur le téléphone, en 4G par exemple.
2. En bas de la page, vous devez lire « Mode en ligne : broker wss://test.mosquitto.org:8081 ».
3. Le point devient vert, puis la carte affiche l'état de la boîte, à condition que le programme (ou le simulateur) tourne sur le Raspberry et que celui-ci ait Internet.
4. Les boutons agissent sur la boîte exactement comme en local.

### À savoir
- `test.mosquitto.org` est un serveur **de test** gratuit, fourni par la fondation Eclipse, sans garantie de disponibilité. Testez la version en ligne avant la démo, et gardez la version locale en secours.
- Ce broker est public. Le préfixe `bal-f876fa60/` évite les mélanges avec les autres utilisateurs, mais toute personne qui lit le code de la page pourrait l'utiliser. C'est sans conséquence pour une démo ; ne faites pas passer de données sensibles par là.
- Pour changer de préfixe, mettez le **même** dans les trois fichiers : `EN_LIGNE.prefixe` dans `web/index.html`, et le broker « en ligne » de `raspberry/boite_aux_lettres.py` et de `raspberry/simulateur.py`.
- Le programme se connecte au broker public sur le port **8886**, chiffré avec un certificat reconnu partout. N'utilisez pas 8883 : il exige le certificat propre à mosquitto.org, et la connexion échoue.

---

## Le jour de la démo

Avant de filmer :
- [ ] Raspberry allumé, sur le Wi-Fi (ou sur le partage de connexion du téléphone, voir plus bas).
- [ ] `boite_aux_lettres.py` lancé, avec ses deux lignes « Connecte au broker… » (ou le service de l'étape 9 actif).
- [ ] Le site ouvert sur le téléphone, point vert, mesures qui changent chaque seconde.
- [ ] Une répétition : lettre dans la boîte, alerte sur le site et sur la boîte, « Couper l'alarme », boîte vidée, « J'ai relevé le courrier », « Tester le système ».
- [ ] Le plan de secours prêt : si la version en ligne ne répond pas, la version locale `http://IP_DU_PI:8000` fonctionne sans Internet côté broker.

### Filmer ailleurs qu'à la maison : le partage de connexion du téléphone
Le Raspberry peut rejoindre le partage de connexion du téléphone : le téléphone et le Pi sont alors sur le même réseau, et le téléphone garde Internet.

1. **À la maison**, pendant que le Pi est encore joignable en SSH, enregistrez le partage de connexion. Le Pi reste sur le Wi-Fi de la maison, la session SSH n'est pas coupée. Mettez le nom exact du partage et son mot de passe entre guillemets :
   ```bash
   sudo nmcli connection add type wifi ifname wlan0 con-name partage ssid "NOM_DU_PARTAGE" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "MOT_DE_PASSE"
   ```
   Vérifiez avec `nmcli connection show` : la liste doit contenir `partage`. Cette commande vaut pour Raspberry Pi OS « Bookworm » et plus récent, qui gèrent le Wi-Fi avec NetworkManager.
2. Sur iPhone 12 ou plus récent, activez **Réglages → Partage de connexion → Maximiser la compatibilité**. Sinon, les Raspberry qui ne captent que le Wi-Fi 2,4 GHz (Pi 3B, Pi Zero W et Zero 2 W) ne voient pas le partage.
3. **Sur place**, activez le partage puis allumez le Pi : comme le Wi-Fi de la maison est hors de portée, il rejoint le partage tout seul. Connectez l'ordinateur au même partage, puis `ssh UTILISATEUR@raspberrypi.local` et `hostname -I` pour connaître la nouvelle adresse. Sur le téléphone, ouvrez `http://NOUVELLE_IP:8000`, ou simplement la version en ligne.
4. Faites un essai complet de cette configuration avant le jour du tournage. Si SSH ne répond pas, branchez un écran et un clavier sur le Pi pour lire `hostname -I`.

---

## Dépannage

### Sur le site
| Ce que vous voyez | Cause probable | Que faire |
| --- | --- | --- |
| La page locale ne s'ouvre pas | Le serveur web ne tourne pas, ou l'IP est fausse | Relancer `python3 -m http.server 8000` (étape 6) et vérifier l'IP avec `hostname -I`. |
| Point rouge, « Impossible de se connecter au broker » (version locale) | Mosquitto arrêté, port 9001 fermé, ou téléphone sur un autre réseau | `sudo ss -ltnp \| grep mosquitto` doit montrer `:9001` (étape 3). Le téléphone doit être sur le même Wi-Fi : pas en 4G, pas sur un Wi-Fi « invités » isolé. |
| Point rouge, « Impossible de se connecter au broker » (version en ligne) | Le téléphone n'a pas Internet, ou `test.mosquitto.org` est indisponible | Vérifier Internet sur le téléphone. En secours, utiliser la version locale. |
| Point vert, mais « En attente des données… » | Le programme du Raspberry ne publie pas sur ce broker | Le terminal du programme doit afficher « Connecte au broker local » **et** « Connecte au broker en ligne ». En ligne : le Pi doit avoir Internet, et le préfixe doit être identique dans la page et dans le programme. |
| Bandeau « Connexion refusée par le broker » | Il manque `allow_anonymous true` | Revoir l'étape 3, puis recharger la page. |
| Bandeau « Librairie MQTT introuvable » | Le téléphone n'a pas Internet | Activer Internet sur le téléphone : la page télécharge mqtt.js au chargement. |
| Bandeau « Connexion non sécurisée bloquée » | Page en `https://` forcée en mode local | Laisser `MODE = "auto"` en haut du script de la page. |
| Les heures sont décalées d'une heure | Fuseau horaire du Raspberry | `sudo timedatectl set-timezone Europe/Brussels` (étape 1). |

### Sur le Raspberry
| Ce que vous voyez | Cause probable | Que faire |
| --- | --- | --- |
| Le site affiche la commande comme envoyée, mais la boîte ne réagit pas | Le programme ne tourne pas, ou n'est pas abonné | Dans `mosquitto_sub` (étape 4), la commande doit apparaître à chaque clic. Le terminal du programme affiche `[MQTT] Commande recue`. |
| Pas de nouvelle alerte après « J'ai relevé le courrier » alors qu'une lettre est dans la boîte | Normal : la détection attend d'avoir revu la boîte vide | Retirer la lettre : le terminal affiche « detection reactivee » au bout de 3 secondes. |
| « Fausse alerte » à chaque lettre | Le seuil de lumière ne correspond pas à votre boîte | Recalibrer `SEUIL_LUMIERE` (étape 8). |
| `[ERREUR] Lecture ultrason impossible` ou `Ecran LCD injoignable` | Problème de câble ou de port GrovePi | Vérifier les branchements et les numéros de ports en haut du programme. |
| `[MQTT] Connexion au broker en ligne...` sans « Connecte » | Le Raspberry n'a pas Internet | Le programme continue de réessayer seul. La version locale marche quand même. |
| Les deux programmes se coupent la connexion, l'état clignote vrai/faux | Deux programmes tournent en même temps | N'en garder qu'un : `boite_aux_lettres.py` **ou** le simulateur, et pas une seconde copie lancée à la main pendant que le service tourne. |
| L'IP du Raspberry change d'un jour à l'autre | La box attribue les adresses au hasard | Réserver une adresse fixe pour le Raspberry dans les réglages de la box. |

### Sur Railway
| Ce que vous voyez | Cause probable | Que faire |
| --- | --- | --- |
| « Railpack n'a pas pu déterminer comment construire l'application » | La variable `RAILPACK_STATIC_FILE_ROOT` manque | L'ajouter avec la valeur `web`, puis cliquer sur **Déployer** dans le bandeau des changements. |
| Le déploiement réussit mais le site n'a pas d'adresse | Aucun domaine public | **Settings → Networking → Generate Domain**. |

Pour effacer le faux message gardé à l'étape 4 : `mosquitto_pub -h localhost -t boiteauxlettres/etat -r -n`.

---

## Réglages

### Dans la page (`web/index.html`, en haut du `<script>`)
| Réglage | Par défaut | Rôle |
| --- | --- | --- |
| `MODE` | `"auto"` | `"auto"` : local si la page est en `http://`, en ligne si elle est en `https://`. `"local"` ou `"en_ligne"` pour imposer un mode. |
| `LOCAL.broker` | `"auto"` | Broker du mode local. `"auto"` = la machine qui sert la page, port 9001. Sinon, une adresse complète : `"ws://192.168.1.42:9001"`. |
| `EN_LIGNE.broker`, `EN_LIGNE.prefixe` | `"wss://test.mosquitto.org:8081"`, `"bal-f876fa60/"` | Broker public et préfixe du mode en ligne. Le préfixe doit être identique dans le programme du Raspberry. |
| `MQTT_UTILISATEUR`, `MQTT_MOT_DE_PASSE` | vides | Pour un broker protégé par mot de passe. Attention : lisibles par toute personne qui ouvre la page. |
| `DISTANCE_MAX_CM` | `50` | Distance qui remplit entièrement la jauge. |
| `LUMINOSITE_MAX`, `LUMINOSITE_UNITE` | `100`, `"%"` | Échelle et unité de la jauge de luminosité. |
| `HISTORIQUE_MAX` | `50` | Nombre de lignes gardées dans l'historique. |

### Dans le programme (`raspberry/boite_aux_lettres.py`, en haut du fichier)
| Réglage | Par défaut | Rôle |
| --- | --- | --- |
| `PORT_ULTRASON`, `PORT_LUMIERE`, `PORT_LED`, `PORT_BUZZER` | `7`, `0`, `4`, `6` | Ports du GrovePi+ (D7, A0, D4, D6). |
| `SEUIL_DISTANCE_CM` | `15` | En dessous : un objet est tombé (1re validation). |
| `SEUIL_LUMIERE` | `100` | Valeur brute (0 à 1023). En dessous : lumière bloquée (2e validation). |
| `FENETRE_CONFIRMATION` | `5` | Secondes laissées à la lumière pour confirmer. |
| `DUREE_BUZZER` | `1.5` | Durée du premier bip, en secondes. |
| `RAPPEL_ALARME_S` | `10` | Rappel sonore tant que le courrier n'est pas relevé. `0` = un seul bip. |
| `LECTURES_VIDE_POUR_REARMER` | `3` | Mesures « boîte vide » de suite avant de réactiver la détection. |
| `BROKERS` | local + en ligne | Les deux brokers, chacun activable avec `"actif": True` ou `False`. |

---

## Contenu du dépôt

| Fichier | Rôle |
| --- | --- |
| `web/index.html` | La page de supervision, en un seul fichier (HTML, CSS et JavaScript). |
| `raspberry/boite_aux_lettres.py` | Le programme de la boîte : capteurs GrovePi+, LED, buzzer, écran, liaison MQTT avec le site. |
| `raspberry/simulateur.py` | Un faux Raspberry pour tester la liaison sans les capteurs. |
| `docs/` | Captures d'écran. |
