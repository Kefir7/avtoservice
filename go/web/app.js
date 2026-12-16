const orders = new Map();
const body = document.querySelector('tbody');
const search = document.querySelector('input');
const connection = document.querySelector('#connection');
const filters = document.querySelectorAll('button');
const empty = document.querySelector('#empty');
let filter = 'все';

function render() {
  const query = search.value.trim().toLowerCase();
  const fragment = document.createDocumentFragment();
  const sorted = [...orders.values()].sort((a,b) => b.order_id - a.order_id);
  for (const o of sorted) {
    if (filter !== 'все' && filter !== o.status) continue;
    const services = o.services.map(s => s.name + ' × ' + s.quantity).join('\n');
    const values = ['№ ' + o.order_id, o.order_date.split('-').reverse().join('.'),
      o.car, services || '—', o.mechanic, o.status, o.reported_at ? 'Да' : '—'];
    if (!values.join(' ').toLowerCase().includes(query)) continue;
    const row = document.createElement('tr');
    values.forEach((value, index) => {
      const cell = row.insertCell();
      if (index === 5) {
        const badge = document.createElement('span');
        badge.dataset.state = value;
        badge.textContent = value[0].toUpperCase() + value.slice(1);
        cell.append(badge);
      } else cell.textContent = value;
    });
    fragment.append(row);
  }
  body.replaceChildren(fragment);
  document.querySelector('#total').textContent = body.rows.length;
  empty.hidden = body.rows.length > 0;
  empty.textContent = orders.size ? 'По вашему запросу заказов нет' : 'Заказов пока нет';
}

function apply(rows, replace) {
  if (replace) orders.clear();
  for (const row of rows) orders.set(row.order_id, row);
  render();
}
search.oninput = render;
for (const button of filters) button.onclick = () => {
  filter = button.textContent.toLowerCase();
  for (const item of filters) item.setAttribute('aria-pressed', String(item === button));
  render();
};

function connect() {
  const url = new URL('/ws', location.href);
  url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const socket = new WebSocket(url);
  socket.onmessage = event => {
    const msg = JSON.parse(event.data);
    generation++;
    if (msg.type !== 'status') apply(msg.rows, msg.type === 'snapshot');
    connection.textContent = msg.online ? '● В реальном времени' : 'Нет связи с брокером';
    connection.classList.toggle('live', msg.online);
  };
  socket.onclose = () => {
    connection.classList.remove('live');
    connection.textContent = 'Переподключение…';
    setTimeout(connect, 2000);
  };
}
connect();

// Keep the last good view while the broker or the WebSocket is unavailable.
let generation = 0;
setInterval(async () => {
  if (connection.classList.contains('live')) return;
  const before = generation;
  try {
    const response = await fetch('/api/orders', {signal: AbortSignal.timeout(5000)});
    if (!response.ok) throw Error();
    const rows = await response.json();
    if (before === generation) {
      apply(rows, true);
      connection.textContent = 'Обновление каждые 10 с';
    }
  } catch {
    if (before === generation) connection.textContent = 'Нет связи · данные могут устареть';
  }
}, 10000);
