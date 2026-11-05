const cv = document.getElementById('c'), g = cv.getContext('2d');
const W = 800, H = 600, HOR = 230, BY = 530, LW = 140, FAR = 45;
const dpr = Math.min(2, window.devicePixelRatio || 1);
cv.width = W * dpr; cv.height = H * dpr;
g.scale(dpr, dpr);

const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const FONT = '"Segoe UI", Ubuntu, "Noto Sans", sans-serif';
const $ = id => document.getElementById(id);

let inp = { state: 'idle', lane: 0, jump: false, crouch: false, dx: 0, dy: 0, dz: 0, activity: 0 };
let connected = false, ws;
const NAMES = { idle: 'em repouso', gentle: 'movimento leve', active: 'movimento ativo' };

// Textos de cada modo da ponte (campo "modo" da mensagem). Sem o campo, vale o tronco.
const TEXTOS = {
    tronco: {
        elevar: '↑ Eleve o corpo', abaixar: '↓ Abaixe o corpo',
        quaseElevar: 'Quase! Eleve o corpo', quaseAbaixar: 'Quase! Abaixe o corpo',
        elevado: 'elevação', abaixado: 'abaixado', eixoX: 'X · tronco',
        ajuda: '<b>Incline o tronco</b> para os lados para pegar as estrelas. <b>Eleve</b> o tronco ou os braços para passar sobre troncos e <b>abaixe</b> o corpo para passar sob galhos.',
    },
    pes: {
        elevar: '↑ Levante bem o pé', abaixar: '↓ Leve o pé à frente',
        quaseElevar: 'Quase! Levante mais o pé', quaseAbaixar: 'Quase! Leve o pé à frente',
        elevado: 'pé levantado', abaixado: 'pé à frente', eixoX: 'X · pés',
        ajuda: '<b>Marche no lugar</b> para caminhar. <b>Desloque os pés</b> para os lados para pegar as estrelas. <b>Levante bem um pé</b> para passar sobre troncos e <b>leve um pé à frente</b> para passar sob galhos.',
    },
    abdomen: {
        elevar: '↑ Levante o joelho', abaixar: '↓ Agache um pouco',
        quaseElevar: 'Quase! Levante mais o joelho', quaseAbaixar: 'Quase! Agache um pouco',
        elevado: 'joelho levantado', abaixado: 'agachado', eixoX: 'X · quadril',
        ajuda: '<b>Marche no lugar</b> para caminhar. <b>Desloque o quadril</b> para os lados para pegar as estrelas. <b>Levante o joelho</b> para passar sobre troncos e <b>agache um pouco</b> para passar sob galhos.',
    },
};
const texto = () => TEXTOS[inp.modo] || TEXTOS.tronco;
const SPEED = { idle: 0, gentle: 3, active: 5 };
const PRAISE = ['Muito bem!', 'Ótimo!', 'Isso aí!', 'Excelente!'];
const FLOWER = ['#f4a6c0', '#ffd166', '#ffffff', '#b79ced', '#ff9f80'];

// Ajustes do terapeuta (lembrados neste navegador)
const opts = { obstacles: true, pace: 1 };
try { Object.assign(opts, JSON.parse(localStorage.getItem('opts') || '{}')); } catch (_) {}
const saveOpts = () => { try { localStorage.setItem('opts', JSON.stringify(opts)); } catch (_) {} };

function connect() {
    ws = new WebSocket('ws://localhost:8765');
    ws.onopen = () => { connected = true; updateUI(); };
    ws.onclose = () => { connected = false; updateUI(); setTimeout(connect, 1500); };
    ws.onmessage = e => { try { inp = JSON.parse(e.data); } catch (_) {} };
}

function updateUI() {
    $('dot').className = 'dot' + (connected ? ' on' : '');
    $('conn').textContent = connected ? 'Câmera D455f conectada' : 'Modo simulação (teclado)';
}

connect();
updateUI();

// e.detail > 0: clique de mouse; tira o foco para o espaço não reacionar o botão
$('cal').onclick = e => { if (connected) ws.send('calibrate'); if (e.detail) e.currentTarget.blur(); };
$('rst').onclick = e => { resetSession(); if (e.detail) e.currentTarget.blur(); };

const optObs = $('optObs');
optObs.checked = opts.obstacles;
optObs.onchange = () => {
    opts.obstacles = optObs.checked;
    if (!opts.obstacles) items = items.filter(o => o.type === 'star');
    saveOpts();
};
for (const r of document.querySelectorAll('input[name=pace]')) {
    r.checked = +r.value === opts.pace;
    r.onchange = () => { opts.pace = +r.value; saveOpts(); };
}

addEventListener('keydown', e => {
    if (connected || e.target.closest('input, button, summary')) return;
    const k = e.key;
    if (k === 'ArrowLeft') inp.lane = Math.max(-1, inp.lane - 1);
    if (k === 'ArrowRight') inp.lane = Math.min(1, inp.lane + 1);
    if (k === ' ' || k === 'ArrowUp') { inp.jump = true; setTimeout(() => inp.jump = false, 300); e.preventDefault(); }
    if (k === 'ArrowDown') { inp.crouch = true; e.preventDefault(); }
    if (k === '1') inp.state = 'idle';
    if (k === '2') inp.state = 'gentle';
    if (k === '3') inp.state = 'active';
});

addEventListener('keyup', e => {
    if (!connected && e.key === 'ArrowDown') inp.crouch = false;
});

// ---------- Estado da sessão ----------

let items, deco, sparks, msg, dist, v, px, camX, jt, lastJump, spawnStar, spawnObs, spawnDeco, lastLane, stars, passed, hitT, time = 0;
let last = performance.now();

function makeDeco(d, side) {
    const r = Math.random();
    const kind = r < 0.45 ? 'tree' : r < 0.62 ? 'pine' : r < 0.8 ? 'bush' : 'flowers';
    const o = { kind, d, l: side * (2.3 + Math.random() * 2.6), k: 0.8 + Math.random() * 0.5 };
    if (kind === 'flowers') {
        o.dots = Array.from({ length: 8 }, () => [(Math.random() - 0.5) * 56, -Math.random() * 14, FLOWER[Math.floor(Math.random() * FLOWER.length)]]);
    }
    return o;
}

function resetSession() {
    items = [];
    deco = [];
    for (let d = 0; d < FAR; d += 1.8) deco.push(makeDeco(d + Math.random(), -1), makeDeco(d + Math.random(), 1));
    sparks = [];
    msg = null;
    dist = 0; v = 0; px = 0; camX = 0;
    jt = -1; lastJump = false;
    spawnStar = 4; spawnObs = 18; spawnDeco = 1.8; lastLane = 0;
    stars = 0; passed = 0; hitT = 0;
}

resetSession();

function say(text) { msg = { text, life: 1.6 }; }

// ---------- Projeção ----------

const sc = d => 1 / (1 + d * 0.12);
const gy = d => HOR + (BY - HOR) * sc(d);
const gx = (l, d) => W / 2 + (l - camX) * LW * sc(d);

// ---------- Lógica ----------

function update(dt) {
    time += dt;
    v += (SPEED[inp.state] * opts.pace - v) * Math.min(1, dt * 2);
    const step = v * dt;
    dist += step;
    px += (inp.lane - px) * Math.min(1, dt * 6);
    camX += (px * 0.35 - camX) * Math.min(1, dt * 3);
    hitT = Math.max(0, hitT - dt);

    if (inp.jump && !lastJump && jt < 0) jt = 0;
    lastJump = inp.jump;
    if (jt >= 0) { jt += dt; if (jt > 0.9) jt = -1; }
    const air = jt >= 0 ? Math.sin(Math.PI * jt / 0.9) : 0;

    // Fileira de 3 estrelas numa faixa diferente da anterior: incentiva inclinar o tronco
    spawnStar -= step;
    if (spawnStar <= 0) {
        const opts3 = [-1, 0, 1].filter(l => l !== lastLane);
        lastLane = opts3[Math.floor(Math.random() * opts3.length)];
        for (let i = 0; i < 3; i++) items.push({ type: 'star', d: FAR + i * 1.6, lane: lastLane });
        spawnStar = 9 + Math.random() * 5;
    }

    spawnObs -= step;
    if (spawnObs <= 0) {
        if (opts.obstacles) items.push({ type: Math.random() < 0.5 ? 'log' : 'branch', d: FAR + 2 });
        spawnObs = 25 + Math.random() * 10;
    }

    spawnDeco -= step;
    if (spawnDeco <= 0) {
        deco.push(makeDeco(FAR, -1), makeDeco(FAR + 0.9, 1));
        spawnDeco = 1.8;
    }

    for (const o of deco) o.d -= step;
    deco = deco.filter(o => o.d > -3);

    for (const o of items) {
        o.d -= step;
        if (o.type === 'star') {
            if (!o.got && Math.abs(o.d) < 0.6 && Math.abs(px - o.lane) < 0.55) {
                o.got = true;
                stars++;
                burst(W / 2 + (px - camX) * LW, BY - 80 - air * 110);
            }
        } else if (!o.done) {
            // Janela tolerante: basta elevar/abaixar em algum momento enquanto o obstáculo passa
            if (Math.abs(o.d) < 0.9 && (o.type === 'log' ? air > 0.25 : inp.crouch)) o.ok = true;
            if (o.d < -0.9) {
                o.done = true;
                if (o.ok) { passed++; say(PRAISE[Math.floor(Math.random() * PRAISE.length)]); }
                else { hitT = 0.8; say(o.type === 'log' ? texto().quaseElevar : texto().quaseAbaixar); }
            }
        }
    }
    items = items.filter(o => o.d > -3 && !o.got);

    for (const p of sparks) { p.x += p.vx * dt; p.y += p.vy * dt; p.vy += 120 * dt; p.life -= dt; }
    sparks = sparks.filter(p => p.life > 0);
    if (msg && (msg.life -= dt) <= 0) msg = null;
}

function burst(x, y) {
    for (let i = 0; i < 12; i++) {
        const a = Math.random() * Math.PI * 2, s = 60 + Math.random() * 90;
        sparks.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s - 60, life: 0.7 + Math.random() * 0.3 });
    }
}

// ---------- Desenho: utilitários ----------

function rr(x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, Math.max(0, w), Math.max(0, h), Math.max(0, Math.min(r, w / 2, h / 2))); }
function ell(x, y, rx, ry) { g.beginPath(); g.ellipse(x, y, Math.max(0, rx), Math.max(0, ry), 0, 0, Math.PI * 2); }
function circ(x, y, r) { ell(x, y, r, r); }
function starPath(x, y, r) {
    g.beginPath();
    for (let i = 0; i < 10; i++) {
        const a = -Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r * 0.45 : r;
        g.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q);
    }
    g.closePath();
}

// ---------- Cenário fixo ----------

function ridge(n, amp, seed) {
    const pts = [];
    for (let x = -140; x <= W + 140; x += 8) {
        const t = x / W;
        pts.push([x, amp * (0.55 + 0.25 * Math.sin(t * 6.3 * n + seed) + 0.15 * Math.sin(t * 17 * n + seed * 2.3) + 0.05 * Math.sin(t * 41 + seed * 5))]);
    }
    return pts;
}

const MOUNTAINS = [
    { pts: ridge(1, 120, 1.3), base: HOR + 2, col: '#b4cbe0', par: 6 },
    { pts: ridge(1.6, 80, 4.1), base: HOR + 2, col: '#97b6d2', par: 12 },
];
const HILLS = [
    { pts: ridge(2.2, 40, 2.2), base: HOR + 14, col: '#a6d48c', par: 26 },
    { pts: ridge(3.1, 24, 0.7), base: HOR + 16, col: '#93c878', par: 40 },
];

const skyGrad = g.createLinearGradient(0, 0, 0, HOR);
skyGrad.addColorStop(0, '#78bde8');
skyGrad.addColorStop(0.65, '#b9e0f3');
skyGrad.addColorStop(1, '#fbe8c6');

const groundGrad = g.createLinearGradient(0, HOR, 0, H);
groundGrad.addColorStop(0, '#93c878');
groundGrad.addColorStop(1, '#5e9e47');

const pathGrad = g.createLinearGradient(0, HOR, 0, H);
pathGrad.addColorStop(0, '#efdcb2');
pathGrad.addColorStop(1, '#d9b67c');

const hazeGrad = g.createLinearGradient(0, HOR - 30, 0, HOR + 90);
hazeGrad.addColorStop(0, 'rgba(245,250,250,0)');
hazeGrad.addColorStop(0.3, 'rgba(245,250,250,.55)');
hazeGrad.addColorStop(1, 'rgba(245,250,250,0)');

const clouds = Array.from({ length: 6 }, (_, i) => ({ x: i * 150 + Math.random() * 60, y: 40 + Math.random() * 110, s: 0.6 + Math.random() * 0.6, sp: 4 + Math.random() * 6 }));
const birds = Array.from({ length: 3 }, (_, i) => ({ x: 200 + i * 60, y: 70 + i * 18, sp: 14 + i * 3, ph: i }));

function drawLayer(L) {
    const off = -camX * L.par;
    g.fillStyle = L.col;
    g.beginPath();
    g.moveTo(-140 + off, L.base);
    for (const [x, y] of L.pts) g.lineTo(x + off, L.base - y);
    g.lineTo(W + 140 + off, L.base);
    g.fill();
}

function drawSky(dt) {
    g.fillStyle = skyGrad;
    g.fillRect(0, 0, W, HOR + 20);

    const sun = g.createRadialGradient(630, 80, 10, 630, 80, 120);
    sun.addColorStop(0, 'rgba(255,244,200,.9)');
    sun.addColorStop(1, 'rgba(255,244,200,0)');
    g.fillStyle = sun;
    g.fillRect(500, 0, 260, 210);
    g.fillStyle = '#fff6d2';
    circ(630, 80, 30); g.fill();

    g.fillStyle = 'rgba(255,255,255,.92)';
    for (const c of clouds) {
        c.x -= c.sp * dt;
        if (c.x < -160) c.x = W + 160;
        const x = c.x - camX * 5, s = c.s;
        ell(x, c.y, 50 * s, 18 * s); g.fill();
        ell(x - 26 * s, c.y + 4 * s, 30 * s, 14 * s); g.fill();
        ell(x + 20 * s, c.y - 10 * s, 32 * s, 20 * s); g.fill();
        ell(x + 44 * s, c.y + 4 * s, 26 * s, 12 * s); g.fill();
    }

    g.strokeStyle = '#4f6475'; g.lineWidth = 1.8; g.lineCap = 'round';
    for (const b of birds) {
        b.x += b.sp * dt;
        if (b.x > W + 40) { b.x = -40; b.y = 50 + Math.random() * 90; }
        const f = reduce ? 0 : Math.sin(time * 6 + b.ph) * 3;
        g.beginPath();
        g.moveTo(b.x - 8, b.y - 3 + f);
        g.quadraticCurveTo(b.x - 4, b.y - 6 + f, b.x, b.y);
        g.quadraticCurveTo(b.x + 4, b.y - 6 + f, b.x + 8, b.y - 3 + f);
        g.stroke();
    }
}

function drawGround() {
    for (const L of MOUNTAINS) drawLayer(L);
    g.fillStyle = groundGrad;
    g.fillRect(0, HOR, W, H - HOR);
    for (const L of HILLS) drawLayer(L);

    // Faixas de grama cortada que passam: dão sensação de avanço
    g.fillStyle = 'rgba(255,255,255,.06)';
    for (let d = -(dist % 6) - 6; d < 70; d += 6) {
        const y1 = gy(Math.max(d, -3)), y2 = gy(d + 3);
        if (y1 > y2) g.fillRect(0, y2, W, y1 - y2);
    }

    // Trilha
    const quad = (l1, l2, d1, d2) => {
        g.beginPath();
        g.moveTo(gx(l1, d1), gy(d1)); g.lineTo(gx(l1, d2), gy(d2));
        g.lineTo(gx(l2, d2), gy(d2)); g.lineTo(gx(l2, d1), gy(d1));
        g.fill();
    };
    g.fillStyle = '#c4a067';
    quad(-1.72, 1.72, -3, 300);
    g.fillStyle = pathGrad;
    quad(-1.6, 1.6, -3, 300);
    g.fillStyle = 'rgba(150,105,55,.07)';
    for (let d = -(dist % 4) - 4; d < 70; d += 4) quad(-1.6, 1.6, Math.max(d, -3), d + 2);

    g.strokeStyle = 'rgba(255,255,255,.65)'; g.lineCap = 'round';
    for (const b of [-0.5, 0.5]) {
        for (let d = -(dist % 3) - 3; d < 40; d += 3) {
            const d1 = Math.max(d, -2.5), d2 = d + 1.2;
            if (d2 <= d1) continue;
            g.lineWidth = 5 * sc(d1);
            g.beginPath(); g.moveTo(gx(b, d1), gy(d1)); g.lineTo(gx(b, d2), gy(d2)); g.stroke();
        }
    }

    g.fillStyle = hazeGrad;
    g.fillRect(0, HOR - 30, W, 120);
}

// ---------- Objetos ----------

function drawDeco(o, x, y, s) {
    const k = s * o.k;
    g.fillStyle = 'rgba(40,70,30,.18)';
    ell(x, y, (o.kind === 'flowers' ? 30 : 34) * k, 8 * k); g.fill();

    if (o.kind === 'tree' || o.kind === 'pine') {
        g.fillStyle = '#8a5a3b';
        rr(x - 7 * k, y - 60 * k, 14 * k, 60 * k, 4 * k); g.fill();
    }
    if (o.kind === 'tree') {
        for (const [cx, cy, r, c] of [[0, -105, 42, '#4f9440'], [-26, -80, 30, '#5ea64b'], [26, -82, 32, '#5ea64b'], [-8, -120, 26, '#6db857'], [16, -100, 22, '#78c262']]) {
            g.fillStyle = c; circ(x + cx * k, y + cy * k, r * k); g.fill();
        }
    } else if (o.kind === 'pine') {
        for (let i = 0; i < 3; i++) {
            const top = y - (150 - i * 30) * k, half = (30 + i * 10) * k;
            g.fillStyle = ['#3f7d4c', '#4a8c57', '#57a063'][i];
            g.beginPath(); g.moveTo(x, top); g.lineTo(x + half, top + 60 * k); g.lineTo(x - half, top + 60 * k); g.fill();
        }
    } else if (o.kind === 'bush') {
        for (const [cx, cy, r, c] of [[-16, -14, 17, '#5d9e48'], [14, -16, 19, '#5d9e48'], [0, -26, 19, '#6fb556']]) {
            g.fillStyle = c; circ(x + cx * k, y + cy * k, r * k); g.fill();
        }
    } else {
        g.fillStyle = '#5d9e48';
        for (const [dx, dy] of o.dots) { ell(x + dx * k, y + (dy + 4) * k, 5 * k, 3 * k); g.fill(); }
        for (const [dx, dy, c] of o.dots) { g.fillStyle = c; circ(x + dx * k, y + dy * k, 4.5 * k); g.fill(); }
    }
}

function drawStar(o, x, y, s) {
    const bob = reduce ? 0 : Math.sin(time * 3 + o.d) * 6 * s;
    const cy = y - 55 * s - bob, r = 20 * s;
    g.fillStyle = 'rgba(40,70,30,.15)';
    ell(x, y, 16 * s, 5 * s); g.fill();
    const glow = g.createRadialGradient(x, cy, 0, x, cy, r * 2.2);
    glow.addColorStop(0, 'rgba(255,225,120,.55)');
    glow.addColorStop(1, 'rgba(255,225,120,0)');
    g.fillStyle = glow;
    circ(x, cy, r * 2.2); g.fill();
    starPath(x, cy, r);
    g.fillStyle = '#ffcf3f'; g.fill();
    g.strokeStyle = '#e59f00'; g.lineWidth = 2 * s; g.stroke();
}

function hint(text, x, y, s) {
    const size = Math.max(15, 22 * s);
    g.font = `700 ${size}px ${FONT}`;
    const w = g.measureText(text).width + size * 1.2;
    g.fillStyle = 'rgba(255,255,255,.9)';
    rr(x - w / 2, y - size * 1.5, w, size * 1.7, size); g.fill();
    g.fillStyle = '#24413a'; g.textAlign = 'center';
    g.fillText(text, x, y - size * 0.35);
    g.textAlign = 'left';
}

function drawLog(o, y, s) {
    const L = gx(-1.55, o.d), R = gx(1.55, o.d), h = 30 * s;
    g.fillStyle = 'rgba(40,40,20,.2)';
    ell((L + R) / 2, y + 2 * s, (R - L) / 2 + 8 * s, 7 * s); g.fill();
    g.fillStyle = '#8b5a34';
    rr(L, y - h, R - L, h, h / 2); g.fill();
    g.strokeStyle = 'rgba(60,35,20,.35)'; g.lineWidth = 2 * s;
    for (const f of [0.35, 0.65]) { g.beginPath(); g.moveTo(L + h, y - h * f); g.lineTo(R - h, y - h * f); g.stroke(); }
    g.fillStyle = '#ddb07a';
    ell(R - h * 0.3, y - h / 2, h * 0.32, h / 2); g.fill();
    g.strokeStyle = '#a97a48'; ell(R - h * 0.3, y - h / 2, h * 0.17, h * 0.27); g.stroke();
    if (o.d > 0 && o.d < 16) hint(texto().elevar, (L + R) / 2, y - h - 14 * s, s);
}

function drawBranch(o, y, s) {
    const L = gx(-1.85, o.d), R = gx(1.85, o.d);
    g.fillStyle = '#7b5236';
    rr(L - 8 * s, y - 150 * s, 16 * s, 150 * s, 4 * s); g.fill();
    rr(R - 8 * s, y - 150 * s, 16 * s, 150 * s, 4 * s); g.fill();
    g.fillStyle = '#8a5f3e';
    rr(L, y - 124 * s, R - L, 20 * s, 10 * s); g.fill();
    const n = 7;
    for (let i = 0; i <= n; i++) {
        const x = L + (R - L) * i / n;
        g.fillStyle = i % 2 ? '#5ea64b' : '#4f9440';
        circ(x, y - 132 * s - (i % 2) * 6 * s, 20 * s); g.fill();
    }
    for (const x of [L, R]) { g.fillStyle = '#6db857'; circ(x, y - 158 * s, 30 * s); g.fill(); }
    if (o.d > 0 && o.d < 16) hint(texto().abaixar, (L + R) / 2, y - 170 * s, s);
}

function drawObject(o) {
    const d = Math.max(o.d, -2.8), s = sc(d), y = gy(d);
    g.globalAlpha = Math.max(0, Math.min(1, (FAR - o.d) / 6));
    if (o.kind) drawDeco(o, gx(o.l, d), y, s);
    else if (o.type === 'star') drawStar(o, gx(o.lane, d), y, s);
    else if (o.type === 'log') drawLog(o, y, s);
    else drawBranch(o, y, s);
    g.globalAlpha = 1;
}

// ---------- Personagem (visto de costas) ----------

function drawAvatar() {
    const air = jt >= 0 ? Math.sin(Math.PI * jt / 0.9) * 110 : 0;
    const x = W / 2 + (px - camX) * LW, y = BY - air;
    const crouch = inp.crouch;

    g.fillStyle = `rgba(30,60,30,${0.22 - air / 900})`;
    ell(x, BY + 2, 30 - air * 0.08, 7); g.fill();

    g.save();
    g.translate(x, y);
    if (hitT > 0 && !reduce) g.rotate(Math.sin(time * 22) * 0.08 * hitT);

    const step = v > 0.3 && !reduce && air === 0 ? Math.sin(time * (2 + v * 1.6)) : 0;
    const legH = crouch ? 22 : 42, torsoH = crouch ? 40 : 50;
    const l1 = Math.max(0, step) * 7, l2 = Math.max(0, -step) * 7;

    g.fillStyle = '#3d5a80';
    rr(-15, -legH, 12, legH - l1, 5); g.fill();
    rr(3, -legH, 12, legH - l2, 5); g.fill();
    g.fillStyle = '#2b2d42';
    rr(-16, -l1 - 7, 14, 8, 3); g.fill();
    rr(2, -l2 - 7, 14, 8, 3); g.fill();

    const ty = -legH - torsoH + 4;
    g.fillStyle = '#2a9d8f';
    rr(-21, ty, 42, torsoH, 12); g.fill();

    // Braços sobem na elevação, balançam ao caminhar
    g.fillStyle = '#2a9d8f';
    if (air > 0) {
        rr(-31, ty - 30, 11, 38, 6); g.fill();
        rr(20, ty - 30, 11, 38, 6); g.fill();
        g.fillStyle = '#f1c27d';
        circ(-25.5, ty - 32, 6); g.fill(); circ(25.5, ty - 32, 6); g.fill();
    } else {
        rr(-31, ty + 6 + step * 4, 11, 36, 6); g.fill();
        rr(20, ty + 6 - step * 4, 11, 36, 6); g.fill();
        g.fillStyle = '#f1c27d';
        circ(-25.5, ty + 44 + step * 4, 6); g.fill(); circ(25.5, ty + 44 - step * 4, 6); g.fill();
    }

    g.fillStyle = '#f1c27d';
    circ(0, ty - 13, 15); g.fill();
    circ(-15, ty - 13, 4); g.fill(); circ(15, ty - 13, 4); g.fill();
    g.fillStyle = '#5b3a29';
    circ(0, ty - 16, 15); g.fill();
    g.restore();
}

// ---------- Interface no canvas ----------

function drawHud() {
    g.fillStyle = 'rgba(255,255,255,.88)';
    rr(16, 16, 210, 52, 26); g.fill();
    starPath(46, 42, 13);
    g.fillStyle = '#ffcf3f'; g.fill();
    g.strokeStyle = '#e59f00'; g.lineWidth = 1.5; g.stroke();
    g.fillStyle = '#24413a'; g.font = `700 24px ${FONT}`;
    g.fillText(stars, 66, 51);
    g.fillStyle = '#c6d6cc'; g.fillRect(114, 28, 2, 28);
    g.fillStyle = '#24413a';
    g.fillText(Math.floor(dist) + ' m', 128, 51);

    if (inp.state === 'idle' && v < 0.15) {
        banner(dist < 1 ? 'Mova o corpo para começar a caminhada' : 'Descansando · continue quando quiser', 104);
    }

    for (const p of sparks) {
        g.globalAlpha = Math.max(0, p.life);
        starPath(p.x, p.y, 5);
        g.fillStyle = '#ffe07a'; g.fill();
    }
    g.globalAlpha = 1;

    if (msg) {
        const a = Math.min(1, msg.life / 0.4), y = 170 - (reduce ? 0 : (1.6 - msg.life) * 18);
        g.globalAlpha = a;
        g.font = `800 36px ${FONT}`; g.textAlign = 'center'; g.lineJoin = 'round';
        g.lineWidth = 7; g.strokeStyle = 'rgba(25,60,50,.55)';
        g.strokeText(msg.text, W / 2, y);
        g.fillStyle = '#ffffff';
        g.fillText(msg.text, W / 2, y);
        g.textAlign = 'left'; g.globalAlpha = 1;
    }
}

function banner(text, y) {
    g.font = `600 22px ${FONT}`;
    const w = g.measureText(text).width + 48;
    g.fillStyle = 'rgba(255,255,255,.9)';
    rr(W / 2 - w / 2, y - 24, w, 48, 24); g.fill();
    g.fillStyle = '#24413a'; g.textAlign = 'center';
    g.fillText(text, W / 2, y + 8);
    g.textAlign = 'left';
}

function draw(dt) {
    drawSky(dt);
    drawGround();
    const all = [...deco, ...items].sort((a, b) => b.d - a.d);
    for (const o of all) if (o.d >= 0) drawObject(o);
    drawAvatar();
    for (const o of all) if (o.d < 0) drawObject(o);
    drawHud();
}

// ---------- Painel lateral ----------

let modoMostrado = null;

function updatePanel() {
    const air = jt >= 0, tx = texto();
    if (modoMostrado !== tx) {
        modoMostrado = tx;
        $('eixoX').textContent = tx.eixoX;
        $('ajuda').innerHTML = tx.ajuda;
    }
    $('st').textContent = inp.crouch ? tx.abaixado : air ? tx.elevado : NAMES[inp.state] || 'em repouso';
    $('act').style.width = Math.min(100, (inp.activity || 0) / 0.03 * 100) + '%';
    $('extra').textContent = 'Atividade: ' + (inp.activity || 0).toFixed(3);
    $('sDist').textContent = Math.floor(dist);
    $('sStars').textContent = stars;
    $('sPass').textContent = passed;
    const m = (v, r) => Math.max(0, Math.min(100, 50 + (v || 0) / r * 50)) + '%';
    $('ax').style.left = m(inp.dx, 0.4);
    $('ay').style.left = m(inp.dy, 0.3);
    $('az').style.left = m(inp.dz, 0.4);
}

function loop(t) {
    const dt = Math.min(0.05, (t - last) / 1000);
    last = t;
    update(dt);
    draw(dt);
    updatePanel();
    requestAnimationFrame(loop);
}

requestAnimationFrame(loop);
