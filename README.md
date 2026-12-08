# smallcaps — veille sur les petites valeurs françaises

Collecte quotidienne, stockage historisé et rapport par courriel sur les
sociétés cotées à Paris. Tourne dans le LXC 120 d'un Proxmox personnel.

## Ce que fait ce projet, et ce qu'il ne fait pas

Il **observe** : il collecte l'information réglementée officielle, les cours
et les volumes, il en dérive des ratios et il signale ce qui bouge.

Il ne **conseille pas**. Aucune sortie de ce dépôt n'est une recommandation
d'investissement. Les décisions, les ordres et leurs conséquences
appartiennent à son propriétaire.

## Principes

1. **Aucune valeur sans sa source ni sa date d'arrêté.** `NULL` est une
   information affichée, jamais un trou à combler par une estimation.
2. **Le classement est déterministe.** Les filtres et les scores sont du SQL,
   pas du texte généré. Un modèle de langage n'intervient que sur le
   commentaire qualitatif, et plus tard.
3. **Le produit, c'est le filtre.** Le flux brut compte environ 516 dépôts
   par semaine dont 192 sans valeur de lecture. Tout envoyer, c'est ne rien
   envoyer.

## Sources

| Couche | Source | Coût |
|---|---|---|
| Information réglementée | API `info-financiere.gouv.fr` (mécanisme officiel français, directive Transparence) | gratuit, sans clé, 10 000 appels/IP/jour |
| Cours et volumes | `yfinance`, suffixe `.PA` | gratuit, officieux |
| Comptes balisés | Paquets ESEF/XBRL — marché réglementé uniquement | gratuit |

Euronext Growth et Access sont hors du champ ESEF : pour ces valeurs, les
fondamentaux resteront vides jusqu'à ce qu'une extraction documentaire soit
en place. Ce n'est pas un oubli, c'est affiché comme tel.

## Mise en route

```sh
sudo -u postgres createdb smallcaps
psql -d smallcaps -f sql/schema.sql
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/collecte_amf.py
```

La connexion se fait par socket local avec authentification peer : il n'y a
aucun mot de passe dans ce dépôt, et il ne doit jamais y en avoir.

## État

| Composant | État |
|---|---|
| Schéma | en place |
| Collecte information réglementée | en place, éprouvée — titre, codes de sous-type, LEI, drapeau CAC 40 |
| Collecte cours | à écrire |
| Nombre d'actions / dilution | table créée, non alimentée — les chiffres sont dans les PDF, pas dans l'API |
| Opérations des dirigeants | source non identifiée |
| Scoring | à écrire |
| Rapport et envoi | à écrire, via n8n (LXC 108) |
