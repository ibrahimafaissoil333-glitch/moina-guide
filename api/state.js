// Données personnelles de chaque compte (liste, photos, rappels, médicaments, historique).
const { sql, send, readBody, currentUser, cors } = require('./_lib');

module.exports = async (req, res) => {
  if (cors(req, res)) return;
  try {
    const me = await currentUser(req);
    if (!me) return send(res, 401, { error: 'Session expirée. Reconnectez-vous.' });
    if (req.method === 'GET') {
      const r = await sql`SELECT data, updated_at FROM user_state WHERE user_id = ${me.id}`;
      return send(res, 200, r.length ? { data: r[0].data, updated: r[0].updated_at } : { data: null });
    }
    if (req.method === 'PUT') {
      const b = await readBody(req);
      const data = b && typeof b.data === 'object' ? b.data : {};
      if (JSON.stringify(data).length > 5e6) return send(res, 413, { error: 'Trop de données (photos trop lourdes).' });
      await sql`INSERT INTO user_state (user_id, data, updated_at) VALUES (${me.id}, ${JSON.stringify(data)}::jsonb, now())
        ON CONFLICT (user_id) DO UPDATE SET data = EXCLUDED.data, updated_at = now()`;
      return send(res, 200, { ok: true });
    }
    return send(res, 405, { error: 'Méthode non prise en charge.' });
  } catch (e) { console.error(e); return send(res, 500, { error: 'Erreur du serveur, réessayez.' }); }
};
