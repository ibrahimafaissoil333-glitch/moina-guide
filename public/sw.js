/* Moina : reçoit les notifications des rappels, même quand l'application est fermée. */
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });
self.addEventListener('push', function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = { title: 'Moina', body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'Moina', {
    body: d.body || '', icon: '/icons/icon-192.png?v=2', badge: '/icons/favicon-32.png?v=2',
    tag: d.tag || 'moina', renotify: true, requireInteraction: true, vibrate: [300, 150, 300, 150, 300],
    data: { url: d.url || '/', ack: d.ack || null }
  }));
});
self.addEventListener('notificationclick', function (e) {
  e.notification.close();
  var data = e.notification.data || {}, url = data.url || '/';
  // effacer aussi les répétitions du même rappel
  if (data.ack) e.waitUntil(self.registration.getNotifications().then(function (list) {
    list.forEach(function (n) { if (n.data && n.data.ack && n.data.ack.r === data.ack.r) n.close(); });
  }));
  var stop = data.ack ? fetch('/api/push?action=ack', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data.ack) }).catch(function () {}) : Promise.resolve();
  e.waitUntil(stop);
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (list) {
    for (var i = 0; i < list.length; i++) { if ('focus' in list[i]) return list[i].focus(); }
    return self.clients.openWindow ? self.clients.openWindow(url) : null;
  }));
});
self.addEventListener('notificationclose', function (e) {
  var data = e.notification.data || {};
  if (data.ack) e.waitUntil(fetch('/api/push?action=ack', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data.ack) }).catch(function () {}));
});
