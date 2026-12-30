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

Tables : `users`, `user_state`, `app_config`, `payments`.

## Anciens comptes Supabase

Variables optionnelles `SUPABASE_URL` et `SUPABASE_ANON_KEY` (clé publique). Quand une personne se connecte
avec un e-mail inconnu ici, son mot de passe est vérifié une fois auprès de l'ancien projet Supabase ;
si c'est bon, le compte est recréé dans Neon avec le même e-mail et le même mot de passe, et ses données (table `user_data` : cases cochées, produits ajoutés, photos, rappels) sont converties au nouveau format.
Une fois tous les anciens comptes reconnectés, on peut supprimer le projet Supabase et ces deux variables.

## Mot de passe oublié (anciens comptes)

« Mot de passe oublié » demande à l'ancien projet Supabase d'envoyer son e-mail, avec un lien qui revient sur le
nouveau site (`#access_token=…&type=recovery`). Le nouveau site affiche alors « Nouveau mot de passe » : la personne
le choisit sans l'ancien, son compte Neon est créé ou mis à jour, et ses données sont reprises.
Dans Supabase → Authentication → URL Configuration, ajouter dans « Redirect URLs » : `https://moina-guide.fr/**`
et `https://moina-guide.vercel.app/**`.
Pour les comptes créés directement sur le nouveau site, il faudra un service d'envoi d'e-mails (ex. Resend).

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
