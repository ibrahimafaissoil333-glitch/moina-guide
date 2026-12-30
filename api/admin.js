// Espace administrateur : vérification du code, comptes, encaissements.
const { tooMany, sql, send, readBody, hashPassword, adminCodeOk, publicUser, cors } = require('./_lib');

function nextUntil(current, plan) {
  if (plan === 'unique') return null;
  const now = Date.now();
  const base = current && new Date(current).getTime() > now ? new Date(current) : new Date();
  if (plan === 'an') base.setFullYear(base.getFullYear() + 1); else base.setMonth(base.getMonth() + 1);
  return base.toISOString();
}

module.exports = async (req, res) => {
  if (cors(req, res)) return;
  const action = (req.query && req.query.action) || '';
  try {
    if (action === 'reset' && req.method === 'POST') {
      if (await tooMany(req, 'adm-reset', 5, 60)) return send(res, 429, { error: 'Trop d\'essais. Réessayez dans une heure.' });
      const b = await readBody(req);
      const rk = String(b.recovery || '').trim().toUpperCase().replace(/\s+/g, '');
      const env = String(process.env.RECOVERY_CODE || '').toUpperCase().replace(/\s+/g, '');
      if (!env || rk !== env) return send(res, 403, { error: 'Code de secours incorrect.' });
      const c = String(b.code || '');
      if (c.length < 8) return send(res, 400, { error: '8 caractères minimum.' });
      await sql`INSERT INTO app_config (key, value) VALUES ('admin_code_hash', ${JSON.stringify(hashPassword(c))}::jsonb)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()`;
      return send(res, 200, { ok: true });
    }
    if (!(await adminCodeOk(req))) return send(res, 403, { error: 'Code administrateur incorrect.' });
    if (action === 'check') return send(res, 200, { ok: true });
    if (action === 'code' && req.method === 'POST') {
      const b = await readBody(req);
      const c = String(b.code || '');
      if (c.length < 8) return send(res, 400, { error: '8 caractères minimum.' });
      await sql`INSERT INTO app_config (key, value) VALUES ('admin_code_hash', ${JSON.stringify(hashPassword(c))}::jsonb)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()`;
      return send(res, 200, { ok: true });
    }
    if (action === 'users' && req.method === 'GET') {
      const r = await sql`SELECT * FROM users ORDER BY last_seen DESC LIMIT 2000`;
      return send(res, 200, { users: r.map(publicUser) });
    }
    if (action === 'user' && req.method === 'PATCH') {
      const b = await readBody(req);
      const r = await sql`SELECT * FROM users WHERE id = ${String(b.id || '')}`;
      if (!r.length) return send(res, 404, { error: 'Compte introuvable.' });
      const u = r[0];
      const fn = b.fn !== undefined ? String(b.fn).slice(0, 60) : u.first_name;
      const ln = b.ln !== undefined ? String(b.ln).slice(0, 60) : u.last_name;
      const em = b.em !== undefined ? String(b.em).trim().toLowerCase().slice(0, 200) : u.email;
      const premium = b.premium !== undefined ? !!b.premium : u.premium;
      const until = b.until !== undefined ? (b.until ? new Date(b.until).toISOString() : null) : u.premium_until;
      const blocked = b.blocked !== undefined ? !!b.blocked : u.blocked;
      const out = await sql`UPDATE users SET first_name = ${fn}, last_name = ${ln}, email = ${em}, premium = ${premium},
        premium_until = ${until}, blocked = ${blocked} WHERE id = ${u.id} RETURNING *`;
      return send(res, 200, { user: publicUser(out[0]) });
    }
    if (action === 'user' && req.method === 'DELETE') {
      const id = String((req.query && req.query.id) || '');
      await sql`DELETE FROM users WHERE id = ${id}`;
      return send(res, 200, { ok: true });
    }
    if (action === 'payments' && req.method === 'GET') {
      const r = await sql`SELECT * FROM payments ORDER BY created_at DESC LIMIT 500`;
      return send(res, 200, { payments: r.map((p) => ({ id: p.id, uid: p.user_id, name: p.name, email: p.email, method: p.method, amount: p.amount, ref: p.reference, status: p.status, at: p.created_at })) });
    }
    if (action === 'payment' && req.method === 'PATCH') {
      const b = await readBody(req);
      const st = b.status === 'ok' ? 'ok' : 'refused';
      const p = await sql`UPDATE payments SET status = ${st} WHERE id = ${String(b.id || '')} RETURNING *`;
      if (!p.length) return send(res, 404, { error: 'Paiement introuvable.' });
      let user = null;
      if (st === 'ok' && p[0].user_id) {
        const cfg = await sql`SELECT value FROM app_config WHERE key = 'app'`;
        const plan = cfg.length && cfg[0].value.pay ? cfg[0].value.pay.plan : 'mois';
        const u = await sql`SELECT * FROM users WHERE id = ${p[0].user_id}`;
        if (u.length) {
          const out = await sql`UPDATE users SET premium = true, premium_until = ${nextUntil(u[0].premium_until, plan)} WHERE id = ${u[0].id} RETURNING *`;
          user = publicUser(out[0]);
        }
      }
      return send(res, 200, { ok: true, user });
    }
    return send(res, 404, { error: 'Action inconnue.' });
  } catch (e) { console.error(e); return send(res, 500, { error: 'Erreur du serveur, réessayez.' }); }
};
