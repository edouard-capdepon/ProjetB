# Flux n8n

Deux flux à importer dans le LXC 108. Dans n8n : **Workflows → Import from
File**, ou ouvrir un canevas vierge et coller le contenu du fichier (Ctrl+V).

## 1. `alerte-echec.json` — à importer en premier

Un `Error Trigger` et un envoi Gmail. Il ne se déclenche jamais tout seul ;
il sert de filet aux autres flux.

Remplace l'adresse de destination, choisis les identifiants Gmail, **active
le flux**.

## 2. `rapport-quotidien.json`

Minuteur mardi–samedi 7 h → requête HTTP → Gmail.

Pas le lundi : la collecte ne tourne pas le dimanche soir.

À régler après l'import :

- **Gmail** : remplacer l'adresse, choisir les identifiants.
- **Settings → Error Workflow** : pointer « Smallcaps — alerte d'échec ».
- Activer le flux.

### Le point à ne pas défaire

Le nœud HTTP doit **laisser « Never Error » décoché**. Le service répond
`503` quand la collecte n'a pas tourné depuis plus de 36 heures. Cet échec
est volontaire : il vaut mieux ne rien recevoir et être prévenu, que
recevoir un rapport périmé qui se présente comme frais.

Le format de réponse doit rester **Text**. La page est du HTML, pas du JSON ;
elle arrive dans `{{ $json.data }}`.
