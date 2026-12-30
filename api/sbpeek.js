// TEMPORAIRE : compte ce qu'il y a dans l'ancienne table Supabase user_data (aucune donnée personnelle renvoyée).
module.exports = async (req, res) => {
  const url = (process.env.SUPABASE_URL || '').replace(/\/$/, ''), key = process.env.SUPABASE_ANON_KEY || '';
  res.setHeader('Content-Type', 'application/json'); res.setHeader('Cache-Control', 'no-store');
  try {
    const r = await fetch(url + '/rest/v1/user_data?select=*', { headers: { apikey: key, Authorization: 'Bearer ' + key } });
    const t = await r.text(); let rows = null; try { rows = JSON.parse(t); } catch (e) {}
    if (!Array.isArray(rows)) return res.end(JSON.stringify({ status: r.status, error: String(t).slice(0, 200) }));
    const n = (o) => Object.values(o || {}).reduce((a, v) => a + (Array.isArray(v) ? v.length : 0), 0);
    res.end(JSON.stringify({ status: r.status, rows: rows.map((x, i) => ({ i, cochees: Object.values(x.checklist || {}).filter(Boolean).length, ajoutes: n(x.custom_items), produits: n(x.sub_items), photos: Object.values(x.sub_items || {}).flat().filter((s) => s && s.photoUrl).length, rappels: (x.reminders || []).length, a_prenom: !!x.prenom, maj: x.updated_at || null })) }));
  } catch (e) { res.end(JSON.stringify({ error: String(e && e.message) })); }
};
