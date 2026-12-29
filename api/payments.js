// Paiement déclaré par un client (carte via Stripe, PayPal ou virement) : à valider par l'admin.
const { sql, send, readBody, currentUser, cors } = require('./_lib');
const crypto = require('crypto');

module.exports = async (req, res) => {
  if (cors(req, res)) return;
  try {
    const me = await currentUser(req);
    if (!me) return send(res, 401, { error: 'Session expirée. Reconnectez-vous.' });
    if (req.method === 'GET') {
      const r = await sql`SELECT * FROM payments WHERE user_id = ${me.id} ORDER BY created_at DESC LIMIT 20`;
      return send(res, 200, { payments: r.map((p) => ({ id: p.id, uid: p.user_id, method: p.method, amount: p.amount, ref: p.reference, status: p.status, at: p.created_at })) });
    }
    if (req.method === 'POST') {
      const b = await readBody(req);
      const method = ['stripe', 'paypal', 'bank'].includes(b.method) ? b.method : null;
      if (!method) return send(res, 400, { error: 'Moyen de paiement inconnu.' });
      const pend = await sql`SELECT id FROM payments WHERE user_id = ${me.id} AND status = 'pending'`;
      if (pend.length) return send(res, 200, { ok: true, id: pend[0].id });
      const cfg = await sql`SELECT value FROM app_config WHERE key = 'app'`;
      const amount = cfg.length && cfg[0].value.pay ? String(cfg[0].value.pay.price) : '';
      const id = 'pay' + crypto.randomBytes(6).toString('hex');
      await sql`INSERT INTO payments (id, user_id, name, email, method, amount, reference)
        VALUES (${id}, ${me.id}, ${(me.first_name + ' ' + me.last_name).trim()}, ${me.email}, ${method}, ${amount}, ${String(b.ref || '').slice(0, 40)})`;
      return send(res, 200, { ok: true, id });
    }
    return send(res, 405, { error: 'Méthode non prise en charge.' });
  } catch (e) { console.error(e); return send(res, 500, { error: 'Erreur du serveur, réessayez.' }); }
};
