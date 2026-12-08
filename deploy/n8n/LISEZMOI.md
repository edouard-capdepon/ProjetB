# Flux n8n

Deux flux à importer dans le LXC 108. Dans n8n : **Workflows → Import from
File**, ou ouvrir un canevas vierge et coller le contenu du fichier (Ctrl+V).

## 1. `alerte-echec.json` — à importer en premier

Un `Error Trigger` et un envoi Gmail. Il ne se déclenche jamais tout seul ;
il sert de filet aux autres flux.

Remplace les deux adresses (expéditeur et destinataire), choisis les
identifiants SMTP, **active le flux**.

## 2. `rapport-quotidien.json`

Minuteur mardi–samedi 7 h → requête HTTP → Gmail.

Pas le lundi : la collecte ne tourne pas le dimanche soir.

À régler après l'import :

- **Send Email** : remplacer les deux adresses, choisir les identifiants SMTP.
- **Settings → Error Workflow** : pointer « Smallcaps — alerte d'échec ».
- Activer le flux.

### Le point à ne pas défaire

Le nœud HTTP doit **laisser « Never Error » décoché**. Le service répond
`503` quand la collecte n'a pas tourné depuis plus de 36 heures. Cet échec
est volontaire : il vaut mieux ne rien recevoir et être prévenu, que
recevoir un rapport périmé qui se présente comme frais.

Le format de réponse doit rester **Text**. La page est du HTML, pas du JSON ;
elle arrive dans `{{ $json.data }}`.

## Les identifiants SMTP Gmail

Credential de type **SMTP** dans n8n :

| Champ | Valeur |
|---|---|
| Host | `smtp.gmail.com` |
| Port | `465` |
| SSL/TLS | activé |
| User | ton adresse Gmail complète |
| Password | un **mot de passe d'application**, pas celui du compte |

Le mot de passe d'application se crée dans les réglages de sécurité du compte
Google. **Il n'apparaît que si la validation en deux étapes est activée** ;
sans elle, l'option est simplement absente et on cherche longtemps.

Si le port 465 est bloqué par le réseau, essayer `587` avec SSL/TLS désactivé
et STARTTLS activé.

Le nœud `emailSend` parle SMTP directement. L'alternative, le nœud Gmail,
passe par l'API Google en OAuth2 et exige un projet Google Cloud, un écran de
consentement et un identifiant client — une demi-heure de paperasse pour
s'envoyer un courriel à soi-même.

## Adresse publique

Le service est publié par le tunnel Cloudflare sur
`https://projetb.fauneaudin.com`. Les liens des courriels pointent dessus,
puisqu'une adresse en `192.168.1.x` est injoignable depuis un téléphone.

Le flux n8n, lui, continue d'appeler `http://192.168.1.40:8080/jour` en
direct : inutile de faire sortir puis revenir une requête qui reste dans
le même réseau, et ça épargne la latence du tunnel.
