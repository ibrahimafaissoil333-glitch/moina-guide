// Outils partagés : base Neon, mots de passe, jetons de session, réponses JSON.
const { neon } = require('@neondatabase/serverless');
const crypto = require('crypto');

const sql = neon(process.env.DATABASE_URL);
const SECRET = process.env.SESSION_SECRET || '';

function send(res, status, body) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.end(JSON.stringify(body));
}

async function readBody(req) {
  if (req.body && typeof req.body === 'object') return req.body;
  if (typeof req.body === 'string') { try { return JSON.parse(req.body); } catch (e) { return {}; } }
  return await new Promise((resolve) => {
    let d = ''; req.on('data', (c) => { d += c; if (d.length > 6e6) req.destroy(); });
    req.on('end', () => { try { resolve(d ? JSON.parse(d) : {}); } catch (e) { resolve({}); } });
  });
}

function hashPassword(pw) {
  const salt = crypto.randomBytes(16).toString('hex');
  const h = crypto.scryptSync(pw, salt, 64).toString('hex');
  return 'scrypt$' + salt + '$' + h;
}
function checkPassword(pw, stored) {
  const p = String(stored || '').split('$');
  if (p.length !== 3) return false;
  const h = crypto.scryptSync(pw, p[1], 64);
  const s = Buffer.from(p[2], 'hex');
  return s.length === h.length && crypto.timingSafeEqual(s, h);
}

function b64(s) { return Buffer.from(s).toString('base64url'); }
function sign(data) { return crypto.createHmac('sha256', SECRET).update(data).digest('base64url'); }
function makeToken(uid) {
  const data = b64(JSON.stringify({ u: uid, e: Date.now() + 60 * 864e5 }));
  return data + '.' + sign(data);
}
function readToken(req) {
  const a = req.headers['authorization'] || '';
  const t = a.startsWith('Bearer ') ? a.slice(7) : '';
  const [data, sig] = t.split('.');
  if (!data || !sig || !SECRET) return null;
  const good = sign(data);
  if (good.length !== sig.length || !crypto.timingSafeEqual(Buffer.from(good), Buffer.from(sig))) return null;
  try { const o = JSON.parse(Buffer.from(data, 'base64url').toString()); return o.e > Date.now() ? o.u : null; } catch (e) { return null; }
}

async function currentUser(req) {
  const uid = readToken(req);
  if (!uid) return null;
  const r = await sql`SELECT * FROM users WHERE id = ${uid}`;
  if (!r.length || r[0].blocked) return null;
  return r[0];
}

function publicUser(u) {
  return {
    id: u.id, fn: u.first_name, ln: u.last_name, em: u.email,
    created: u.created_at, last: u.last_seen,
    premium: u.premium, until: u.premium_until, blocked: u.blocked,
    device: u.device, seenNotice: u.seen_notice
  };
}

// Code administrateur : stocké (haché) dans app_config, sinon ADMIN_CODE.
async function adminCodeOk(req) {
  const code = String(req.headers['x-admin-code'] || '');
  if (!code) return false;
  const r = await sql`SELECT value FROM app_config WHERE key = 'admin_code_hash'`;
  if (r.length && r[0].value) return checkPassword(code, r[0].value);
  const env = process.env.ADMIN_CODE || '';
  return !!env && code.length === env.length && crypto.timingSafeEqual(Buffer.from(code), Buffer.from(env));
}

const ALLOWED_ORIGINS = ['https://moina-guide.fr', 'https://www.moina-guide.fr'];
function cors(req, res) {
  const o = req.headers.origin || '';
  if (ALLOWED_ORIGINS.includes(o) || /\.vercel\.app$/.test(o)) {
    res.setHeader('Access-Control-Allow-Origin', o);
    res.setHeader('Vary', 'Origin');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Admin-Code');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS');
  }
  if (req.method === 'OPTIONS') { res.statusCode = 204; res.end(); return true; }
  return false;
}

module.exports = { sql, send, readBody, hashPassword, checkPassword, makeToken, currentUser, publicUser, adminCodeOk, cors };
