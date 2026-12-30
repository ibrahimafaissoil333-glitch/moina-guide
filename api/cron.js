// Envoie les e-mails des rappels arrivés à l'heure (appelé chaque minute par un service de cron externe).
// Sans effet si rien n'est dû : chaque rappel n'est envoyé qu'une fois par jour (table reminder_sent).
const { sql, send } = require('./_lib');

const TZ = 'Europe/Paris';
function parisNow() {
  const p = {}; new Intl.DateTimeFormat('fr-FR', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .formatToParts(new Date()).forEach((x) => { p[x.type] = x.value; });
  return { day: p.year + '-' + p.month + '-' + p.day, min: (+p.hour) * 60 + (+p.minute) };
}
const esc = (t) => String(t || '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

async function sendMail(to, subject, html, text) {
  const key = process.env.RESEND_API_KEY;
  if (!key) return 'no-key';
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST', headers: { Authorization: 'Bearer ' + key, 'Content-Type': 'application/json' },
    body: JSON.stringify({ from: process.env.MAIL_FROM || 'Moina <rappels@moina-guide.fr>', to: [to], subject, html, text })
  });
  return r.ok ? 'sent' : 'error ' + r.status + ' ' + (await r.text()).slice(0, 120);
}

module.exports = async (req, res) => {
  try {
    const now = parisNow(), WINDOW = 5; // rattrape un appel manqué de quelques minutes
    const rows = await sql`SELECT u.id, u.first_name, s.data->'proto'->'reminders' AS rems FROM user_state s JOIN users u ON u.id = s.user_id WHERE NOT u.blocked`;
    const out = [];
    for (const row of rows) {
      for (const r of (Array.isArray(row.rems) ? row.rems : [])) {
        if (!r || !r.on || !r.mail || !/^\d{2}:\d{2}$/.test(r.time || '')) continue;
        if (r.date && r.date !== now.day) continue;
        const t = (+r.time.slice(0, 2)) * 60 + (+r.time.slice(3));
        if (t > now.min || now.min - t > WINDOW) continue;
        const ins = await sql`INSERT INTO reminder_sent (user_id, rem_id, day) VALUES (${row.id}, ${String(r.id)}, ${now.day}) ON CONFLICT DO NOTHING RETURNING rem_id`;
        if (!ins.length) continue;
        const who = row.first_name || 'Une maman', label = r.label || 'Rappel';
        const subject = 'Rappel Moina : ' + label + ' à ' + r.time;
        const text = 'Bonjour' + (r.who ? ' ' + r.who : '') + ',\n\nC\'est l\'heure : ' + label + ' (' + r.time + ').\n' + who + ' a programmé ce rappel sur Moina et vous a choisi(e) pour être prévenu(e). Pensez à l\'appeler si besoin.\n\n— Moina · moina-guide.fr';
        const html = '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;background:#F7F4FF;border-radius:20px;color:#24163A">' +
          '<p style="margin:0 0 6px;font-size:13px;color:#4B2FB0;font-weight:bold">MOINA · RAPPEL</p>' +
          '<h1 style="margin:0 0 12px;font-size:24px">' + esc(label) + ' à ' + esc(r.time) + '</h1>' +
          '<p style="font-size:15px;line-height:1.5">Bonjour' + (r.who ? ' ' + esc(r.who) : '') + ',<br>C\'est l\'heure de ce rappel. <b>' + esc(who) + '</b> l\'a programmé sur Moina et vous a choisi(e) pour être prévenu(e).</p>' +
          '<p style="font-size:15px;line-height:1.5">Pensez à l\'appeler si besoin.</p>' +
          '<p style="font-size:12px;color:#8A7F9C;margin-top:20px">Moina · moina-guide.fr</p></div>';
        const st = await sendMail(r.mail, subject, html, text);
        await sql`UPDATE reminder_sent SET status = ${st} WHERE user_id = ${row.id} AND rem_id = ${String(r.id)} AND day = ${now.day}`;
        if (st === 'no-key') await sql`DELETE FROM reminder_sent WHERE user_id = ${row.id} AND rem_id = ${String(r.id)} AND day = ${now.day}`;
        out.push(st);
      }
    }
    return send(res, 200, { ok: true, at: now, envoyes: out.length, details: out });
  } catch (e) {
    console.error('cron', e && e.message);
    return send(res, 500, { error: 'cron' });
  }
};
