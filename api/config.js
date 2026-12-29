// Réglages de l'application (contenu, vidéo, message, paiement) : lecture publique, écriture admin.
const { sql, send, readBody, adminCodeOk, cors } = require('./_lib');

const PRIVATE_KEYS = ['code', 'recovery', 'adminEmail', 'log', 'payments'];
function strip(v) { const o = Object.assign({}, v || {}); PRIVATE_KEYS.forEach((k) => delete o[k]); return o; }

module.exports = async (req, res) => {
  if (cors(req, res)) return;
  try {
    if (req.method === 'GET') {
      const r = await sql`SELECT value, updated_at FROM app_config WHERE key = 'app'`;
      return send(res, 200, { config: r.length ? strip(r[0].value) : null, updated: r.length ? r[0].updated_at : null });
    }
    if (req.method === 'PUT') {
      if (!(await adminCodeOk(req))) return send(res, 403, { error: 'Code administrateur incorrect.' });
      const b = await readBody(req);
      const cfg = strip(b.config);
      if (JSON.stringify(cfg).length > 8e6) return send(res, 413, { error: 'Contenu trop lourd (vidéo ou photos).' });
      await sql`INSERT INTO app_config (key, value, updated_at) VALUES ('app', ${JSON.stringify(cfg)}::jsonb, now())
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()`;
      return send(res, 200, { ok: true });
    }
    return send(res, 405, { error: 'Méthode non prise en charge.' });
  } catch (e) { console.error(e); return send(res, 500, { error: 'Erreur du serveur, réessayez.' }); }
};
