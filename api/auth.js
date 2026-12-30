// Comptes : inscription, connexion, profil.
const { sendMail, tooMany, clearTries, sql, send, readBody, hashPassword, checkPassword, makeToken, currentUser, publicUser, cors } = require('./_lib');
const crypto = require('crypto');

const OK_REDIRECT = /^https:\/\/((www\.)?moina-guide\.fr|[a-z0-9-]+\.vercel\.app)\/?$/;

module.exports = async (req, res) => {
  if (cors(req, res)) return;
  const action = (req.query && req.query.action) || '';
  try {
    if (req.method === 'POST' && ['signup', 'forgot', 'recover', 'login'].includes(action)) {
      if (await tooMany(req, 'auth-' + action, action === 'login' ? 15 : 8, 15)) return send(res, 429, { error: 'Trop d\'essais. Réessayez dans 15 minutes.' });
    }
    if (req.method === 'POST' && action === 'signup') {
      const b = await readBody(req);
      const email = String(b.email || '').trim().toLowerCase();
      const pw = String(b.password || '');
      if (email.length > 200 || pw.length > 200) return send(res, 400, { error: 'Données trop longues.' });
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return send(res, 400, { error: 'Adresse e-mail invalide.' });
      if (pw.length < 8) return send(res, 400, { error: 'Le mot de passe doit faire 8 caractères minimum.' });
      const ex = await sql`SELECT id FROM users WHERE email = ${email}`;
      if (ex.length) return send(res, 409, { error: 'Un compte existe déjà avec cette adresse. Connectez-vous.' });
      const id = 'u' + crypto.randomBytes(8).toString('hex');
      const r = await sql`INSERT INTO users (id, email, first_name, last_name, pass_hash, device)
        VALUES (${id}, ${email}, ${String(b.fn || '').slice(0, 60)}, ${String(b.ln || '').slice(0, 60)}, ${hashPassword(pw)}, ${String(b.device || '').slice(0, 30)})
        RETURNING *`;
      return send(res, 200, { token: makeToken(id), user: publicUser(r[0]) });
    }
    if (req.method === 'POST' && action === 'forgot') {
      // « Mot de passe oublié » : Moina envoie elle-même un lien (valable 1 heure, utilisable une seule fois).
      // La réponse est toujours la même, pour ne pas révéler si une adresse a un compte.
      const b = await readBody(req);
      const email = String(b.email || '').trim().toLowerCase();
      if (email.length <= 200 && /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        const u = await sql`SELECT id, first_name, blocked FROM users WHERE email = ${email}`;
        if (u.length && !u[0].blocked) {
          const raw = crypto.randomBytes(32).toString('hex');
          const h = crypto.createHash('sha256').update(raw).digest('hex');
          await sql`DELETE FROM pw_reset WHERE user_id = ${u[0].id} OR expires < now()`;
          await sql`INSERT INTO pw_reset (token_hash, user_id, expires) VALUES (${h}, ${u[0].id}, now() + interval '1 hour')`;
          const base = OK_REDIRECT.test(String(b.redirect || '')) ? String(b.redirect).replace(/\/?$/, '/') : 'https://moina-guide.fr/';
          const link = base + '#type=recovery&access_token=mr_' + raw;
          const name = String(u[0].first_name || '').replace(/[<>&"]/g, '');
          const html = '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;color:#24163A">'
            + '<h2 style="margin:0 0 12px">Réinitialiser votre mot de passe</h2>'
            + '<p>Bonjour' + (name ? ' ' + name : '') + ',</p>'
            + '<p>Vous avez demandé à changer votre mot de passe Moina. Appuyez sur le bouton ci-dessous pour en choisir un nouveau.</p>'
            + '<p style="text-align:center;margin:28px 0"><a href="' + link + '" style="background:#6B4BD8;color:#fff;text-decoration:none;padding:14px 26px;border-radius:24px;font-weight:bold;display:inline-block">Choisir un nouveau mot de passe</a></p>'
            + '<p style="font-size:13px;color:#6B6078">Ce lien est valable 1 heure et ne sert qu\'une fois. Si vous n\'avez rien demandé, ignorez simplement cet e-mail : votre mot de passe ne change pas.</p>'
            + '<p style="font-size:13px;color:#6B6078">— L\'équipe Moina · moina-guide.fr</p></div>';
          const text = 'Bonjour' + (name ? ' ' + name : '') + ',\n\nPour choisir un nouveau mot de passe Moina, ouvrez ce lien (valable 1 heure) :\n' + link + '\n\nSi vous n\'avez rien demandé, ignorez cet e-mail.\n\n— L\'équipe Moina';
          try { const st = await sendMail(email, 'Moina : réinitialiser votre mot de passe', html, text); if (st !== 'sent') console.error('reset mail', st); } catch (e) { console.error('reset mail', e && e.message); }
        }
      }
      return send(res, 200, { ok: true });
    }
    if (req.method === 'POST' && action === 'recover') {
      // Lien de l'e-mail « Mot de passe oublié » : la personne choisit un nouveau mot de passe.
      const b = await readBody(req);
      const at = String(b.access_token || ''), pw = String(b.password || '');
      if (pw.length < 8) return send(res, 400, { error: 'Le mot de passe doit faire 8 caractères minimum.' });
      if (/^mr_[0-9a-f]{64}$/.test(at)) {
        const h = crypto.createHash('sha256').update(at.slice(3)).digest('hex');
        const t = await sql`DELETE FROM pw_reset WHERE token_hash = ${h} RETURNING user_id, expires`;
        if (!t.length || new Date(t[0].expires) < new Date()) return send(res, 401, { error: 'Ce lien a expiré ou a déjà servi. Redemandez un e-mail « Mot de passe oublié ».' });
        const r0 = await sql`SELECT * FROM users WHERE id = ${t[0].user_id}`;
        if (!r0.length) return send(res, 401, { error: 'Lien invalide. Redemandez un e-mail.' });
        if (r0[0].blocked) return send(res, 403, { error: 'Ce compte est suspendu. Contactez Moina.' });
        const u = await sql`UPDATE users SET pass_hash = ${hashPassword(pw)}, last_seen = now(), device = ${String(b.device || r0[0].device || '').slice(0, 30)} WHERE id = ${r0[0].id} RETURNING *`;
        return send(res, 200, { token: makeToken(u[0].id), user: publicUser(u[0]) });
      }
      return send(res, 401, { error: 'Ce lien a expiré ou a déjà servi. Redemandez un e-mail « Mot de passe oublié ».' });
    }
    if (req.method === 'POST' && action === 'login') {
      const b = await readBody(req);
      const email = String(b.email || '').trim().toLowerCase();
      const r = await sql`SELECT * FROM users WHERE email = ${email}`;
      if (!r.length || !checkPassword(String(b.password || ''), r[0].pass_hash)) return send(res, 401, { error: 'E-mail ou mot de passe incorrect.' });
      await clearTries(req, 'auth-login');
      if (r[0].blocked) return send(res, 403, { error: 'Ce compte est suspendu. Contactez Moina.' });
      const u = await sql`UPDATE users SET last_seen = now(), device = ${String(b.device || r[0].device).slice(0, 30)} WHERE id = ${r[0].id} RETURNING *`;
      return send(res, 200, { token: makeToken(r[0].id), user: publicUser(u[0]) });
    }
    const me = await currentUser(req);
    if (!me) return send(res, 401, { error: 'Session expirée. Reconnectez-vous.' });
    if (req.method === 'GET') {
      const u = await sql`UPDATE users SET last_seen = now() WHERE id = ${me.id} RETURNING *`;
      return send(res, 200, { user: publicUser(u[0]) });
    }
    if (req.method === 'PATCH') {
      const b = await readBody(req);
      const fn = b.fn !== undefined ? String(b.fn).slice(0, 60) : me.first_name;
      const ln = b.ln !== undefined ? String(b.ln).slice(0, 60) : me.last_name;
      const seen = b.seenNotice !== undefined ? String(b.seenNotice).slice(0, 40) : me.seen_notice;
      let hash = me.pass_hash;
      if (b.newPassword !== undefined) {
        if (await tooMany(req, 'auth-pw', 8, 15)) return send(res, 429, { error: 'Trop d\'essais. Réessayez dans 15 minutes.' });
        if (!checkPassword(String(b.password || ''), me.pass_hash)) return send(res, 401, { error: 'Mot de passe actuel incorrect.' });
        if (String(b.newPassword).length < 8) return send(res, 400, { error: '8 caractères minimum.' });
        hash = hashPassword(String(b.newPassword));
      }
      const u = await sql`UPDATE users SET first_name = ${fn}, last_name = ${ln}, seen_notice = ${seen}, pass_hash = ${hash} WHERE id = ${me.id} RETURNING *`;
      return send(res, 200, { user: publicUser(u[0]) });
    }
    return send(res, 405, { error: 'Méthode non prise en charge.' });
  } catch (e) {
    console.error(e);
    return send(res, 500, { error: 'Erreur du serveur, réessayez.' });
  }
};
