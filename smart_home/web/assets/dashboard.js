const byId = id => document.getElementById(id);
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));

let toastTimer;
let knownEventIds = null;

function findTopic(topics, suffix) {
  const key = Object.keys(topics).find(name => name.endsWith(suffix));
  return key ? topics[key] : null;
}

function toast(message) {
  const element = byId('toast');
  element.textContent = message;
  element.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove('show'), 2200);
}

function updateClock() {
  const now = new Date();
  byId('clockText').textContent = now.toLocaleString('vi-VN', {
    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false
  });
}

async function enableNotifications() {
  if (!('Notification' in window)) {
    toast('Trình duyệt không hỗ trợ thông báo');
    return;
  }
  const permission = await Notification.requestPermission();
  toast(permission === 'granted' ? 'Đã bật thông báo máy tính' : 'Thông báo chưa được cấp quyền');
}

function showAlert(event, preview = false) {
  const message = String(event.message || event.event || 'Có cảnh báo mới');
  const type = String(event.topic || '').split('/').pop();
  const titles = {
    fire: 'Phát hiện khói',
    intrusion: 'Cảnh báo chuyển động',
    power_loss: 'Mất điện lưới',
    power_restored: 'Điện lưới đã khôi phục'
  };
  const popup = document.createElement('article');
  popup.className = 'alert-popup';
  popup.setAttribute('role', 'alert');
  const icon = document.createElement('span');
  icon.className = 'alert-popup-icon';
  icon.textContent = type === 'fire' ? '!' : '•';
  const copy = document.createElement('div');
  const title = document.createElement('strong');
  title.textContent = titles[type] || 'Cảnh báo mới';
  const detail = document.createElement('p');
  detail.textContent = message;
  const time = document.createElement('small');
  time.textContent = event.time || new Date().toLocaleTimeString('vi-VN');
  copy.append(title, detail, time);
  const close = document.createElement('button');
  close.type = 'button';
  close.textContent = '×';
  close.setAttribute('aria-label', 'Đóng thông báo');
  close.addEventListener('click', () => popup.remove());
  popup.append(icon, copy, close);
  const stack = byId('popupStack');
  stack.prepend(popup);
  while (stack.children.length > 3) stack.lastElementChild.remove();
  if (type !== 'fire') setTimeout(() => popup.remove(), 15000);
  if (!preview && 'Notification' in window && Notification.permission === 'granted') {
    try {
      new Notification('Home Circuit · Cảnh báo', {
        body: message, tag: String(event.event_id || event.time || message)
      });
    } catch { /* The in-page popup remains available. */ }
  }
}

function previewAlert() {
  showAlert({
    topic: 'home/alerts/fire',
    message: 'Bản xem trước · Cảm biến khói phát hiện tín hiệu trong phòng khách.',
    time: new Date().toLocaleTimeString('vi-VN')
  }, true);
}

async function sendAction(action, fields = {}) {
  try {
    const response = await fetch('/api/action', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({action, ...fields})
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Không gửi được lệnh');
    toast('Đã gửi lệnh');
  } catch (error) {
    toast(error.message || 'Dashboard mất kết nối');
  }
}

function setMetric(action, inputId) {
  const input = byId(inputId);
  if (!input.reportValidity() || input.value === '') return;
  sendAction(action, {value: Number(input.value)});
}

function toggleSecurity() {
  const armed = byId('securitySwitch').getAttribute('aria-checked') === 'true';
  sendAction('anti_theft', {armed: !armed});
}

function setDevice(id, text, active = false) {
  const element = byId(id);
  element.textContent = text;
  element.classList.toggle('active', active);
}

function setMapDevice(id, text, active = false, alerting = false) {
  const element = byId(id);
  if (!element) return;
  element.querySelector('small').textContent = text;
  element.classList.toggle('active', active);
  element.classList.toggle('alerting', alerting);
  const marker = document.querySelector('[data-marker="' + id + '"]');
  if (marker) {
    marker.classList.toggle('active', active);
    marker.classList.toggle('alerting', alerting);
  }
}

function openPlan() {
  const dialog = byId('planDialog');
  const layout = document.querySelector('.blueprint-layout');
  const placeholder = document.createElement('div');
  layout.before(placeholder);
  dialog.append(layout);
  dialog.addEventListener('close', () => placeholder.replaceWith(layout), { once: true });
  dialog.showModal();
}

function updateDashboard(data) {
  const topics = data.topics || {};
  const temperature = findTopic(topics, '/sensors/temperature');
  const humidity = findTopic(topics, '/sensors/humidity');
  const motion = findTopic(topics, '/sensors/motion');
  if (temperature) {
    byId('temperatureValue').innerHTML = escapeHtml(temperature.value) + '<small>°C</small>';
  }
  if (humidity) {
    byId('humidityValue').innerHTML = escapeHtml(humidity.value) + '<small>%</small>';
  }
  if (motion) {
    byId('motionValue').textContent = motion.detected ? 'Có người' : 'Yên tĩnh';
    byId('motionHint').textContent = motion.detected ? 'Vừa phát hiện chuyển động' : 'Không có chuyển động';
    setMapDevice('mapMotion', motion.detected ? 'Có chuyển động' : 'Không có chuyển động', Boolean(motion.detected));
  }
  const smoke = findTopic(topics, '/sensors/smoke');
  if (smoke) {
    byId('smokeValue').textContent = smoke.detected ? 'Có khói' : 'Bình thường';
    byId('smokeHint').textContent = 'Tín hiệu gần nhất';
    setMapDevice('mapSmoke', smoke.detected ? 'Tín hiệu khói gần nhất' : 'Không phát hiện khói', false, Boolean(smoke.detected));
  }
  const ac = findTopic(topics, '/ac/state');
  if (ac) {
    const mode = String(ac.mode || 'OFF').toUpperCase();
    const label = mode === 'HEAT' ? 'Đang sưởi' : mode === 'COOL' ? 'Đang làm mát' : 'Đang nghỉ';
    byId('acModeLabel').textContent = label;
    setDevice('acState', label, mode !== 'OFF');
    setMapDevice('mapAc', label, mode !== 'OFF');
  }
  const humidifier = findTopic(topics, '/humidifier/state');
  if (humidifier) {
    const label = humidifier.on ? 'Đang tạo ẩm' : 'Đang nghỉ';
    byId('humidifierModeLabel').textContent = label;
    setDevice('humidifierState', label, humidifier.on);
    setMapDevice('mapHumidifier', label, Boolean(humidifier.on));
  }
  const light = findTopic(topics, '/light/state');
  if (light) {
    setDevice('lightState', light.on ? 'Đang bật' : 'Đang tắt', light.on);
    setMapDevice('mapLight', light.on ? 'Đang bật' : 'Đang tắt', Boolean(light.on));
  }
  const siren = findTopic(topics, '/siren/state');
  if (siren) {
    byId('sirenState').textContent = siren.on ? 'Đang hú' : 'Đang tắt';
    setDevice('sirenTile', siren.on ? 'Đang hú' : 'Đang tắt', siren.on);
  }
  const sprinkler = findTopic(topics, '/sprinkler/state');
  if (sprinkler) {
    const label = sprinkler.on ? 'Đang phun' : 'Đang tắt';
    setDevice('sprinklerState', label, sprinkler.on);
    setMapDevice('mapSprinkler', label, false, Boolean(sprinkler.on));
  }
  const robot = findTopic(topics, '/robot/state');
  if (robot) {
    const label = robot.state === 'cleaning' ? 'Đang dọn' : 'Ở trạm';
    byId('robotState').textContent = label;
    setDevice('robotTile', label, robot.state === 'cleaning');
    setMapDevice('mapRobot', label, robot.state === 'cleaning');
  }
  const armed = topics['home/mode/anti-theft/state']?.armed === true;
  byId('securitySwitch').classList.toggle('on', armed);
  byId('securitySwitch').setAttribute('aria-checked', String(armed));
  byId('securityDetail').textContent = armed ? 'Đang bảo vệ' : 'Chế độ thường';

  const controller = topics['home/status/controller/availability']?.status === 'online';
  const power = topics['home/power/status'];
  const online = Object.keys(topics).filter(key => key.endsWith('/availability') && topics[key]?.status === 'online').length;
  byId('connectionBadge').classList.toggle('live', controller);
  byId('houseStatus').classList.toggle('live', controller && power?.mains !== 'off');
  byId('connectionText').textContent = controller ? 'MQTT online' : 'Đang kết nối';
  byId('projectStatus').textContent = power?.mains === 'off' ? 'Mất điện lưới' : controller ? 'Đang hoạt động' : 'Đang chờ bộ điều khiển';
  byId('onlineCount').textContent = online;
  byId('packetCount').textContent = Object.keys(topics).length;
  byId('brokerState').textContent = controller ? 'Online' : 'Đang chờ';
  byId('updatedAt').textContent = 'Cập nhật ' + new Date().toLocaleTimeString('vi-VN');

  const events = data.events || [];
  const eventIds = new Set(events.map(item => String(item.event_id || (item.topic + item.time))));
  if (knownEventIds !== null) {
    events.slice().reverse().forEach(item => {
      const id = String(item.event_id || (item.topic + item.time));
      if (!knownEventIds.has(id)) showAlert(item);
    });
  }
  knownEventIds = eventIds;
  byId('eventList').innerHTML = events.length ? events.slice(0, 10).map(item =>
    '<article class="event"><strong>' + escapeHtml(item.message || item.event) +
    '</strong><small>' + escapeHtml(item.time) + '</small></article>'
  ).join('') : '<p class="empty">Chưa có cảnh báo trong phiên này.</p>';
}

async function poll() {
  try {
    const response = await fetch('/api/state', {cache: 'no-store'});
    if (!response.ok) throw new Error('Dashboard unavailable');
    updateDashboard(await response.json());
  } catch {
    byId('connectionBadge').classList.remove('live');
    byId('connectionText').textContent = 'Mất kết nối';
  }
}

document.querySelectorAll('.side-nav a').forEach(link => {
  link.addEventListener('click', () => {
    document.querySelectorAll('.side-nav a').forEach(item => item.classList.toggle('selected', item === link));
  });
});
updateClock();
setInterval(updateClock, 1000);
poll();
setInterval(poll, 1100);
