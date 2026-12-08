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
| Schéma | en place — 5 tables, 1 vue |
| Collecte information réglementée | en place, éprouvée |
| Collecte cours et nombre d'actions | en place, 94 % de couverture |
| Déduplication des changements d'ISIN | en place |
| Extraction des titres manquants (PDF) | en place, heuristique perfectible |
| Classement et filtrage par périmètre | en place, motifs à enrichir |
| Rapport HTML + texte | en place |
| Automatisation (systemd) | en place — collecte 19 h 40, rapport 6 h 40 |
| Envoi par courriel (n8n + Gmail) | à faire |
| Clé de déploiement, passage en dépôt privé | à faire |
| Nombre d'actions → dilution (PDF des droits de vote) | à faire |
| Opérations des dirigeants | source non identifiée |
| Commentaire qualitatif par modèle de langage | V2 |

## Ce que les règles ne savent pas faire

Le classement par expressions régulières plafonne. « LightOn étend l'IA aux
documents » et « Hoffmann Green renforce ses ressources financières » sont
des informations claires pour un lecteur et invisibles pour un motif, parce
que chaque émetteur formule autrement.

Enrichir les motifs converge, mais lentement, et chaque ajout risque un faux
positif — « acquisition ou cession des actions de l'émetteur » classé en
croissance, par exemple. C'est précisément la frontière où un modèle de
langage gagne sa place : lire un titre et dire de quoi il parle. Il
interviendra sur les intitulés seulement, jamais sur les chiffres, qui
resteront du SQL déterministe.

## Périmètre

Quatre constantes en tête de `src/rapport.py` définissent le produit :
capitalisation de 2 à 500 M€, au moins 10 000 € échangés par jour en
moyenne sur vingt séances, et le CAC 40 exclu. Le filtre est appliqué avant
la sélection, jamais après : un titre qu'on ne peut pas acheter n'est pas
une occasion, quelle que soit son actualité.
