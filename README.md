# Moina-guide

Application de préparation à la maternité et à l'arrivée de bébé : liste d'affaires avec photos,
planning et rappels qui sonnent, médicaments, historique en PDF, guide, espace administrateur et mode payant.

## Hébergement

- **Vercel** : héberge l'application (`index.html`) et les fonctions serveur (`api/`).
- **Neon** (PostgreSQL, Europe) : comptes, données de chaque personne, réglages de l'application, paiements.
- **GitHub** : chaque envoi sur `main` est publié automatiquement par Vercel.

## Variables d'environnement (Vercel → Settings → Environment Variables)

| Nom | Rôle |
|---|---|
| `DATABASE_URL` | Connexion à la base Neon |
| `SESSION_SECRET` | Clé qui signe les sessions de connexion |
| `ADMIN_CODE` | Code administrateur de départ (à changer depuis l'administration) |
| `RECOVERY_CODE` | Code de secours pour « Code oublié ? » |

## Fonctions serveur

- `api/auth` : inscription, connexion, profil, changement de mot de passe
- `api/state` : sauvegarde des données de chaque compte (liste, photos, rappels, médicaments, historique)
- `api/config` : réglages de l'application (lecture publique, écriture admin)
- `api/admin` : code admin, comptes, encaissements
- `api/payments` : paiement déclaré par un client, à valider par l'admin

## Base de données (Neon)

Tables : `users`, `user_state`, `app_config`, `payments`, `reminder_sent`, `push_subs`, `pw_reset`, `rate_limit`.

## Mot de passe oublié

`POST /api/auth?action=forgot` envoie un e-mail Moina (Brevo) avec un lien valable 1 heure, utilisable une seule fois
(table `pw_reset`, seul le haché du jeton est stocké). Le lien ouvre « Nouveau mot de passe » sur le site.

## Sécurité

Limitation des essais (table `rate_limit`) sur la connexion, l'inscription, le mot de passe oublié et le code admin ;
en-têtes de sécurité dans `vercel.json` ; aucun code secret dans le code source.

## E-mails des rappels

Un rappel peut avoir un e-mail « à prévenir ». `GET /api/cron` (à appeler chaque minute par un service
de cron externe, ex. cron-job.org) envoie les e-mails des rappels arrivés à l'heure (heure de Paris),
une seule fois par jour et par rappel (table `reminder_sent`). Variables : `RESEND_API_KEY` (secrète),
`MAIL_FROM` (facultatif, défaut `Moina <rappels@moina-guide.fr>`, domaine à vérifier dans Resend).

## Notifications de l'application

Web Push (service worker `sw.js`, abonnements dans `push_subs`, clés `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY`).
`/api/cron` (chaque minute) envoie la notification des rappels et médicaments à l'heure (ou « … avant »),
la répète selon les réglages de sonnerie (nombre de fois / intervalle) jusqu'à ce qu'on la touche ou qu'on
arrête la sonnerie (`/api/push?action=ack`). L'e-mail de la personne à prévenir part une seule fois.
E-mail : `BREVO_API_KEY` (+ `MAIL_FROM_EMAIL`) ou `RESEND_API_KEY` (+ `MAIL_FROM`).
Sur iPhone, les notifications demandent que Moina soit ajoutée à l'écran d'accueil.
