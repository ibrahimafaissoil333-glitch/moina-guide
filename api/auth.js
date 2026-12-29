// Comptes : inscription, connexion, profil.
const { sql, send, readBody, hashPassword, checkPassword, makeToken, currentUser, publicUser, cors } = require('./_lib');
const crypto = require('crypto');

module.exports = async (req, res) => {
  if (cors(req, res)) return;
  const action = (req.query && req.query.action) || '';
  try {
    if (req.method === 'POST' && action === 'signup') {
      const b = await readBody(req);
      const email = String(b.email || '').trim().toLowerCase();
      const pw = String(b.password || '');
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
    if (req.method === 'POST' && action === 'login') {
      const b = await readBody(req);
      const email = String(b.email || '').trim().toLowerCase();
      const r = await sql`SELECT * FROM users WHERE email = ${email}`;
      if (!r.length || !checkPassword(String(b.password || ''), r[0].pass_hash)) return send(res, 401, { error: 'E-mail ou mot de passe incorrect.' });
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
