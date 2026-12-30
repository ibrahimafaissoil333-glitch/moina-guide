// Abonnements aux notifications de l'application (Web Push) pour l'utilisatrice connectée.
const { sql, send, readBody, currentUser, cors } = require('./_lib');

module.exports = async (req, res) => {
  if (cors && cors(req, res)) return;
  try {
    const action = String((req.query && req.query.action) || new URL(req.url, 'http://x').searchParams.get('action') || '');
    if (action === 'ack' && req.method === 'POST') {
      // Arrête la répétition d'un rappel : depuis la notification (jeton signé) ou depuis l'application (connectée).
      const b = await readBody(req);
      const { ackSig } = require('./cron');
      let uid = '', rid = String(b.r || ''), day = String(b.d || '');
      if (b.s && b.u && ackSig(String(b.u), rid, day) === String(b.s)) uid = String(b.u);
      else { const me = await currentUser(req); if (me) { uid = me.id; if (!day) day = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Paris' }).format(new Date()); } }
      if (!uid || !rid) return send(res, 400, { error: 'Rappel inconnu.' });
      await sql`UPDATE reminder_sent SET acked = true WHERE user_id = ${uid} AND rem_id = ${rid} AND day = ${day}`;
      return send(res, 200, { ok: true });
    }
    const u = await currentUser(req);
    if (!u) return send(res, 401, { error: 'Connectez-vous.' });
    const b = req.method === 'GET' ? {} : await readBody(req);
    const sub = b.sub || {};
    if (req.method === 'POST') {
      if (!/^https:\/\//.test(String(sub.endpoint || '')) || !sub.keys || !sub.keys.p256dh || !sub.keys.auth) return send(res, 400, { error: 'Abonnement invalide.' });
      await sql`INSERT INTO push_subs (endpoint, user_id, keys, device) VALUES (${sub.endpoint}, ${u.id}, ${JSON.stringify({ p256dh: sub.keys.p256dh, auth: sub.keys.auth })}::jsonb, ${String(b.device || '').slice(0, 40)})
        ON CONFLICT (endpoint) DO UPDATE SET user_id = EXCLUDED.user_id, keys = EXCLUDED.keys, device = EXCLUDED.device`;
      return send(res, 200, { ok: true });
    }
    if (req.method === 'DELETE') {
      await sql`DELETE FROM push_subs WHERE endpoint = ${String(sub.endpoint || b.endpoint || '')} AND user_id = ${u.id}`;
      return send(res, 200, { ok: true });
    }
    if (req.method === 'GET') {
      const r = await sql`SELECT count(*)::int AS n FROM push_subs WHERE user_id = ${u.id}`;
      return send(res, 200, { devices: r[0].n });
    }
    return send(res, 405, { error: 'Méthode non autorisée' });
  } catch (e) { console.error('push', e && e.message); return send(res, 500, { error: 'Erreur serveur' }); }
};
