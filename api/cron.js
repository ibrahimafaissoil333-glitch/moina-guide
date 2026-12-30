// Envoie les e-mails des rappels arrivés à l'heure (appelé chaque minute par un service de cron externe).
// Sans effet si rien n'est dû : chaque rappel n'est envoyé qu'une fois par jour (table reminder_sent).
const { sql, send } = require('./_lib');
const crypto = require('crypto');
const webpush = require('web-push');
let VAPID_OK = false;
if (process.env.VAPID_PUBLIC_KEY && process.env.VAPID_PRIVATE_KEY) {
  webpush.setVapidDetails(process.env.VAPID_SUBJECT || 'mailto:contact@moina-guide.fr', process.env.VAPID_PUBLIC_KEY, process.env.VAPID_PRIVATE_KEY);
  VAPID_OK = true;
}
async function sendPush(userId, payload) {
  if (!VAPID_OK) return 0;
  const subs = await sql`SELECT endpoint, keys FROM push_subs WHERE user_id = ${userId}`;
  let n = 0;
  for (const s of subs) {
    try {
      await webpush.sendNotification({ endpoint: s.endpoint, keys: s.keys }, JSON.stringify(payload), { TTL: 600, urgency: 'high' });
      n++; await sql`UPDATE push_subs SET last_ok = now() WHERE endpoint = ${s.endpoint}`;
    } catch (e) {
      if (e && (e.statusCode === 404 || e.statusCode === 410)) await sql`DELETE FROM push_subs WHERE endpoint = ${s.endpoint}`;
      else console.error('push', e && e.statusCode, e && e.body);
    }
  }
  return n;
}

const TZ = 'Europe/Paris';
function parisNow() {
  const p = {}; new Intl.DateTimeFormat('fr-FR', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .formatToParts(new Date()).forEach((x) => { p[x.type] = x.value; });
  return { day: p.year + '-' + p.month + '-' + p.day, min: (+p.hour) * 60 + (+p.minute) };
}
const esc = (t) => String(t || '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

async function sendMail(to, subject, html, text) {
  if (process.env.BREVO_API_KEY) {
    const from = process.env.MAIL_FROM_EMAIL || 'rappels@moina-guide.fr';
    const r = await fetch('https://api.brevo.com/v3/smtp/email', {
      method: 'POST', headers: { 'api-key': process.env.BREVO_API_KEY, 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ sender: { name: 'Moina', email: from }, to: [{ email: to }], subject, htmlContent: html, textContent: text })
    });
    return r.ok ? 'sent' : 'error ' + r.status + ' ' + (await r.text()).slice(0, 120);
  }
  const key = process.env.RESEND_API_KEY;
  if (!key) return 'no-key';
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST', headers: { Authorization: 'Bearer ' + key, 'Content-Type': 'application/json' },
    body: JSON.stringify({ from: process.env.MAIL_FROM || 'Moina <rappels@moina-guide.fr>', to: [to], subject, html, text })
  });
  return r.ok ? 'sent' : 'error ' + r.status + ' ' + (await r.text()).slice(0, 120);
}


// Jeton pour arrêter un rappel depuis la notification (sans être connectée dans le service worker).
function ackSig(u, r, d) { return crypto.createHmac('sha256', process.env.SESSION_SECRET || 'x').update(u + '|' + r + '|' + d).digest('hex').slice(0, 32); }
const GAPS = { '30 s': 1, '1 min': 1, '2 min': 2, '5 min': 5 };

function mailParts(r, who, label) {
  const subject = 'Rappel Moina : ' + label + ' à ' + r.time + (+r.before ? ' (dans ' + (+r.before >= 60 ? (+r.before / 60) + ' h' : r.before + ' min') + ')' : '');
  const text = 'Bonjour' + (r.who ? ' ' + r.who : '') + ',\n\nC\'est l\'heure : ' + label + ' (' + r.time + ').\n' + who + ' a programmé ce rappel sur Moina et vous a choisi(e) pour être prévenu(e). Pensez à l\'appeler si besoin.\n\n— Moina · moina-guide.fr';
  const html = '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;background:#F7F4FF;border-radius:20px;color:#24163A">' +
    '<p style="margin:0 0 6px;font-size:13px;color:#4B2FB0;font-weight:bold">MOINA · RAPPEL</p>' +
    '<h1 style="margin:0 0 12px;font-size:24px">' + esc(label) + ' à ' + esc(r.time) + '</h1>' +
    '<p style="font-size:15px;line-height:1.5">Bonjour' + (r.who ? ' ' + esc(r.who) : '') + ',<br>C\'est l\'heure de ce rappel. <b>' + esc(who) + '</b> l\'a programmé sur Moina et vous a choisi(e) pour être prévenu(e).</p>' +
    '<p style="font-size:15px;line-height:1.5">Pensez à l\'appeler si besoin.</p>' +
    '<p style="font-size:12px;color:#8A7F9C;margin-top:20px">Moina · moina-guide.fr</p></div>';
  return { subject, text, html };
}

// Heure d'alerte (en minutes) d'un rappel aujourd'hui, en tenant compte de « Me prévenir … avant ».
function alertMin(r, day) {
  const t = (+r.time.slice(0, 2)) * 60 + (+r.time.slice(3)) - (+r.before || 0);
  if (t >= 0) return (!r.date || r.date === day) ? t : null;
  // l'alerte tombe la veille
  if (!r.date) return t + 1440;
  const prev = new Date(r.date + 'T12:00:00Z'); prev.setUTCDate(prev.getUTCDate() - 1);
  return prev.toISOString().slice(0, 10) === day ? t + 1440 : null;
}

module.exports = async (req, res) => {
  try {
    // Protection : au plus un passage toutes les 20 secondes, même si quelqu'un appelle l'adresse en boucle.
    const gate = await sql`INSERT INTO rate_limit (k, n, since) VALUES ('cron', 1, now())
      ON CONFLICT (k) DO UPDATE SET since = now(), n = rate_limit.n + 1 WHERE rate_limit.since < now() - interval '20 seconds' RETURNING k`;
    if (!gate.length) return send(res, 200, { ok: true, skipped: true });
    const now = parisNow(), WINDOW = 5;
    const rows = await sql`SELECT u.id, u.first_name, s.data->'proto'->'reminders' AS rems, s.data->'proto'->'settings' AS st, s.data->'meds' AS meds FROM user_state s JOIN users u ON u.id = s.user_id WHERE NOT u.blocked`;
    const out = [];
    for (const row of rows) {
      const set = row.st || {}, gap = GAPS[set.gap] || 1, repeat = Math.ceil(180 / gap); // sonne jusqu'à l'arrêt (sécurité : 3 h max si personne ne répond)
      const items = [];
      for (const r of (Array.isArray(row.rems) ? row.rems : [])) {
        if (!r || !r.on || !/^\d{2}:\d{2}$/.test(r.time || '')) continue;
        const t = alertMin(r, now.day); if (t === null) continue;
        items.push({ id: String(r.id), t, label: r.label || 'Rappel', r, kind: 'rem' });
        // avec une avance (« 15 min avant », « 5 h avant »…), ça sonne aussi à l'heure exacte (sans renvoyer l'e-mail)
        if (+r.before) {
          const r0 = Object.assign({}, r, { before: 0, mail: '' }), t0 = alertMin(r0, now.day);
          if (t0 !== null) items.push({ id: String(r.id) + '-h', t: t0, label: r.label || 'Rappel', r: r0, kind: 'rem' });
        }
      }
      const md = row.meds || {}, taken = (md.medLog || {})[now.day] || {};
      for (const m of (Array.isArray(md.meds) ? md.meds : [])) {
        if (!m || !m.on) continue;
        for (const tm of (m.times || [])) {
          if (!/^\d{2}:\d{2}$/.test(tm) || taken[m.id + '|' + tm]) continue;
          items.push({ id: 'med-' + m.id + '-' + tm, t: (+tm.slice(0, 2)) * 60 + (+tm.slice(3)), label: 'Médicament : ' + (m.name || '') + (m.dose ? ' — ' + m.dose : ''), r: { time: tm }, kind: 'med' });
        }
      }
      for (const it of items) {
        const late = now.min - it.t;
        if (late < 0 || late > WINDOW + repeat * gap) continue;
        const sig = ackSig(row.id, it.id, now.day);
        const bef = +it.r.before || 0, when = bef ? ('À ' + it.r.time + ' (dans ' + (bef >= 60 ? (bef / 60) + ' h' : bef + ' min') + ')') : ('C\'est l\'heure : ' + it.r.time);
        const payload = { title: '⏰ ' + it.label, body: when + (it.r.who ? ' · ' + it.r.who + ' est prévenu(e)' : '') + ' — touchez pour arrêter', tag: 'rem-' + it.id, ack: { u: row.id, r: it.id, d: now.day, s: sig } };
        const ex = await sql`SELECT count, acked, last_at FROM reminder_sent WHERE user_id = ${row.id} AND rem_id = ${it.id} AND day = ${now.day}`;
        if (ex.length) ex[0].ago = Math.round((Date.now() - new Date(ex[0].last_at).getTime()) / 1000);
        if (!ex.length) {
          if (late > WINDOW) continue;
          const ins = await sql`INSERT INTO reminder_sent (user_id, rem_id, day, count, last_at) VALUES (${row.id}, ${it.id}, ${now.day}, 1, now()) ON CONFLICT DO NOTHING RETURNING rem_id`;
          if (!ins.length) continue;
          const pushed = await sendPush(row.id, payload);
          let st = 'no-mail';
          if (it.kind === 'rem' && it.r.mail) { const mp = mailParts(it.r, row.first_name || 'Une maman', it.label); st = await sendMail(it.r.mail, mp.subject, mp.html, mp.text); }
          await sql`UPDATE reminder_sent SET status = ${'push:' + pushed + ' mail:' + st} WHERE user_id = ${row.id} AND rem_id = ${it.id} AND day = ${now.day}`;
          out.push({ id: it.id, push: pushed, mail: st });
        } else if (!ex[0].acked && ex[0].count < repeat && ex[0].ago >= gap * 60 - 15) {
          // rappel pas encore arrêté : on renvoie la notification (jamais l'e-mail)
          await sql`UPDATE reminder_sent SET count = count + 1, last_at = now() WHERE user_id = ${row.id} AND rem_id = ${it.id} AND day = ${now.day}`;
          const pushed = await sendPush(row.id, payload);
          out.push({ id: it.id, repeat: ex[0].count + 1, push: pushed });
        }
      }
    }
    return send(res, 200, { ok: true, at: now, actions: out.length, details: out });
  } catch (e) {
    console.error('cron', e && e.message);
    return send(res, 500, { error: 'cron' });
  }
};
module.exports.ackSig = ackSig;
