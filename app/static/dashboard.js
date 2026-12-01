const fields = {
  air: ['Suhu udara', '°C'], water: ['Suhu air', '°C'], humidity: ['Kelembapan', '%'],
  salinity: ['Salinitas', 'g/L'], depth: ['Ketinggian air', 'cm'],
};
const node = id => document.getElementById(id);
const date = time => new Date(time).toLocaleString('id-ID', {timeZone: 'Asia/Jakarta'});
const append = (parent, tag, value) => {
  const item = document.createElement(tag);
  item.textContent = value;
  parent.append(item);
  return item;
};
async function load(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path);
  return [await response.json(), response.headers];
}
function draw(rows) {
  const canvas = node('chart');
  const ctx = canvas.getContext('2d');
  const width = canvas.width = canvas.clientWidth;
  const height = canvas.height = canvas.clientHeight;
  const field = node('field').value;
  const values = rows.map(row => row[field]);
  const min = Math.floor(Math.min(...values)), max = Math.ceil(Math.max(...values));
  const left = 36, bottom = height - 26;
  ctx.font = '12px system-ui';
  for (let tick = 0; tick <= 4; tick++) {
    const y = bottom - tick * (bottom - 12) / 4;
    ctx.fillStyle = '#4d6365';
    ctx.fillText((min + tick * (max - min) / 4).toFixed(1), 0, y + 4);
    ctx.fillStyle = '#e2eae7';
    ctx.fillRect(left, y, width - left, 1);
  }
  ctx.beginPath();
  values.forEach((value, i) => {
    const x = left + i * (width - left - 4) / (values.length - 1);
    const y = bottom - (value - min) * (bottom - 12) / (max - min || 1);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = '#20776b';
  ctx.lineWidth = 2;
  ctx.stroke();
  ctx.fillStyle = '#4d6365';
  ctx.fillText(date(rows[0].timestamp), left, height - 5);
  const end = date(rows.at(-1).timestamp);
  if (width > 300) ctx.fillText(end, width - ctx.measureText(end).width, height - 5);
}
try {
  const [[current, headers], [rows], [prediction]] = await Promise.all([
    load('/api/sensors'), load('/api/history'), load('/api/prediction'),
  ]);
  node('timestamp').textContent = date(current.timestamp) + ' WIB';
  node('status').textContent = 'Kondisi tambak: ' + current.status + ' · Data simulasi';
  const measures = {...fields, evaporation_mm_day: ['Evaporasi', 'mm/hari'], salt_kg_day: ['Produksi garam', 'kg/hari']};
  for (const [key, [label, unit]] of Object.entries(measures)) {
    const card = append(node('sensors'), 'article', label);
    card.className = 'card';
    append(card, 'span', (current[key] ?? prediction[key]) + ' ' + unit);
  }
  append(node('columns'), 'th', 'Waktu (WIB)');
  for (const [key, [label, unit]] of Object.entries(fields)) {
    append(node('columns'), 'th', label + ' (' + unit + ')');
    append(node('field'), 'option', label).value = key;
  }
  for (const record of rows.slice(-12).reverse()) {
    const row = append(node('history'), 'tr', '');
    append(row, 'td', date(record.timestamp));
    for (const key of Object.keys(fields)) append(row, 'td', record[key]);
  }
  node('server').textContent = 'Backend sensor: ' + headers.get('X-Backend-Instance')
    + ' · Load balancer: ' + (headers.get('X-LB-Algorithm') ?? 'akses langsung');
  node('field').addEventListener('change', () => draw(rows));
  addEventListener('resize', () => draw(rows));
  draw(rows);
} catch (error) {
  node('status').textContent = 'Data monitoring gagal dimuat. Muat ulang untuk mencoba kembali.';
}
