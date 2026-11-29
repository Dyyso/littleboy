# LittleBoy – pronostics foot & tennis à partir des cotes Betclic

## Comment ça marche
1. **Extension Edge LittleBoy** : sur betclic.ci, elle lit les matchs et les cotes, puis les envoie à ton
   dépôt GitHub.
2. **Moteur** (GitHub Actions, gratuit) : à chaque envoi et chaque matin à 6 h (heure d'Abidjan), il analyse
   les matchs (classement, forme, confrontations, écarts de buts, classement ATP/WTA…), compose les coupons
   **Safe / Semi-safe / Hard**, le **Long safe** de la semaine et les **Gros coups** du week-end.
   Le soir et la nuit, il récupère les résultats et met à jour les taux de réussite.
3. **Appli mobile** : `https://<ton-nom>.github.io/littleboy/`, à ajouter sur l'écran d'accueil de l'iPhone.

## Installation (une seule fois, ~15 min)

### A. Compte et dépôt GitHub
1. Crée un compte gratuit sur github.com.
2. Bouton **+** → **New repository** → nom : `littleboy` → **Public** → *Create repository*.
3. Sur la page du dépôt : **uploading an existing file** → glisse **tout le contenu** du dossier `littleboy`
   (dossiers `engine`, `docs`, `data`, `.github`, `tests` et les fichiers) → **Commit changes**.
4. **Settings → Actions → General** → *Workflow permissions* : **Read and write permissions** → Save.
5. **Settings → Pages** → *Source* : **Deploy from a branch** → Branch **main**, dossier **/docs** → Save.
6. Onglet **Actions** → **LittleBoy** → **Run workflow** (premier lancement).

### B. Jeton pour l'extension
1. GitHub → photo de profil → **Settings → Developer settings → Personal access tokens → Fine-grained tokens
   → Generate new token**.
2. Nom : LittleBoy · Expiration : 1 an · *Repository access* : **Only select repositories** → `littleboy`.
3. *Permissions → Repository permissions → Contents* : **Read and write** → **Generate token** → copie-le.

### C. Extension Edge
1. Décompresse `littleboy-extension.zip` dans un dossier qui restera.
2. `edge://extensions` → Mode développeur → **Charger l'extension décompressée** → dossier `extension`.
3. Clique sur l'icône LittleBoy → **Réglages** : ton nom GitHub, `littleboy`, le jeton, coche
   *Envoi automatique* → **Enregistrer**.

### D. iPhone
Ouvre `https://<ton-nom>.github.io/littleboy/` dans Safari → Partager → **Sur l'écran d'accueil**.

## Chaque jour (2 minutes)
1. Ouvre betclic.ci dans Edge, va sur Football (puis Tennis).
2. Clique sur l'icône LittleBoy → **Collecter les matchs de cette page** : un onglet discret ouvre chaque match
   des championnats suivis pour lire tous les paris (VN, handicaps/écarts, au moins un set…).
3. Les données partent toutes seules ; les coupons sont à jour sur ton téléphone 2 à 4 minutes après.

## Championnats suivis
Premier League, Championship, Liga, Serie A, Bundesliga, Ligue 1, Eredivisie, Liga Portugal, Süper Lig,
Saudi Pro League, J1 League, K League 1, Super League chinoise. Tennis : tableaux ATP et WTA.

## Calage (première utilisation)
Betclic peut organiser ses données différemment de ce que LittleBoy attend. Si l'extension affiche 0 match
« avec tous les paris » après une collecte : ouvre une page de match, attends 5 s, puis
LittleBoy → Réglages → **Exporter une capture** et envoie le fichier `littleboy-capture.json` à Claude.

## Important
Aucun pronostic n'est garanti. L'onglet **Réussite** montre honnêtement les résultats de chaque catégorie :
juge sur plusieurs semaines avant d'augmenter les mises, et ne mise que ce que tu peux perdre.
