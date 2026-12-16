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

async function load() {
  const response = await fetch('/api/orders');
  if (!response.ok) throw Error();
  apply(await response.json(), true);
  connection.textContent = 'Заказы загружены';
}
load().catch(() => { connection.textContent = 'Ошибка загрузки'; });
