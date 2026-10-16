        const cv = document.getElementById('c'), g = cv.getContext('2d');
        const W = 800, H = 600, HOR = 190, BY = 520, LW = 150;
        let inp = { state: 'idle', lane: 0, jump: false, crouch: false, dx: 0, dy: 0, dz: 0, activity: 0 };
        let connected = false, ws;
        const NAMES = { idle: 'repouso', gentle: 'movimento leve', active: 'movimento ativo' };
        const SPEED = { idle: 0, gentle: 3, active: 6 };

        function connect() {
            ws = new WebSocket('ws://localhost:8765');
            ws.onopen = () => { connected = true; updateUI(); };
            ws.onclose = () => { connected = false; updateUI(); setTimeout(connect, 1500); };
            ws.onmessage = e => { try { inp = JSON.parse(e.data); } catch (_) {} };
        }

        function updateUI() {
            document.getElementById('dot').className = 'dot' + (connected ? ' on' : '');
            document.getElementById('conn').textContent = connected ? 'Câmera D455f Conectada' : 'Modo Simulação (Teclado)';
        }

        connect();
        updateUI();

        document.getElementById('cal').onclick = () => { if (connected) ws.send('calibrate'); };
        document.getElementById('rst').onclick = () => resetSession();

        addEventListener('keydown', e => {
            if (connected) return;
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

        let obs, dist, v, lives, px, jt, lastJump, spawn, flash, over, last = performance.now();

        function resetSession() {
            obs = [];
            dist = 0;
            v = 0;
            lives = 5;
            px = 0;
            jt = -1;
            lastJump = false;
            spawn = 8;
            flash = 0;
            over = false;
        }

        resetSession();

        const sc = d => 1 / (1 + d * 0.12);
        const gy = d => HOR + (BY - HOR) * sc(d);
        const gx = (l, d) => W / 2 + l * LW * sc(d);

        function update(dt) {
            if (over) return;
            v += (SPEED[inp.state] - v) * Math.min(1, dt * 3);
            dist += v * dt;
            px += (inp.lane - px) * Math.min(1, dt * 10);
            
            if (inp.jump && !lastJump && jt < 0) jt = 0;
            lastJump = inp.jump;
            if (jt >= 0) {
                jt += dt;
                if (jt > 0.8) jt = -1;
            }

            spawn -= v * dt;
            if (spawn <= 0) {
                obs.push({
                    d: 45,
                    lane: Math.floor(Math.random() * 3) - 1,
                    t: ['low', 'high', 'block'][Math.floor(Math.random() * 3)]
                });
                spawn = 12 + Math.random() * 8;
            }

            const air = jt >= 0 ? Math.sin(Math.PI * jt / 0.8) : 0;
            for (const o of obs) {
                o.d -= v * dt;
                if (!o.done && o.d <= 0.2) {
                    o.done = true;
                    const same = Math.abs(px - o.lane) < 0.6;
                    const hit = same && ((o.t === 'block') || (o.t === 'low' && air < 0.4) || (o.t === 'high' && !inp.crouch));
                    if (hit) {
                        lives--;
                        flash = 0.4;
                        if (lives <= 0) over = true;
                    }
                }
            }
            obs = obs.filter(o => o.d > -1);
            flash = Math.max(0, flash - dt);
        }

        function draw() {
            g.fillStyle = '#16202e'; g.fillRect(0, 0, W, HOR);
            g.fillStyle = '#0e131c'; g.fillRect(0, HOR, W, H - HOR);
            
            // Pista e faixas
            g.fillStyle = '#1d2638';
            g.beginPath(); g.moveTo(W / 2, HOR); g.lineTo(W / 2 + 1.5 * LW * 1.7, H); g.lineTo(W / 2 - 1.5 * LW * 1.7, H); g.fill();
            
            g.strokeStyle = '#33405a'; g.lineWidth = 2;
            for (const b of [-1.5, -0.5, 0.5, 1.5]) {
                g.beginPath(); g.moveTo(W / 2, HOR); g.lineTo(W / 2 + b * LW * 1.7, H); g.stroke();
            }

            g.strokeStyle = '#2b3547';
            for (let i = 0; i < 8; i++) {
                const d = ((i * 6 - dist * 1) % 45 + 45) % 45, y = gy(d);
                g.beginPath(); g.moveTo(W / 2 - 1.5 * LW * sc(d) * 1.7, y); g.lineTo(W / 2 + 1.5 * LW * sc(d) * 1.7, y); g.stroke();
            }

            // Obstáculos
            for (const o of [...obs].sort((a, b) => b.d - a.d)) {
                const s = sc(Math.max(o.d, -0.5)), x = gx(o.lane, Math.max(o.d, -0.5)), y = gy(Math.max(o.d, -0.5)), w = 110 * s;
                if (o.t === 'low') { g.fillStyle = '#ff5d6c'; g.fillRect(x - w / 2, y - 40 * s, w, 40 * s); }
                if (o.t === 'high') {
                    g.fillStyle = '#38ef7d'; g.fillRect(x - w / 2, y - 110 * s, w, 35 * s);
                    g.fillStyle = '#8b97ad'; g.fillRect(x - w / 2, y - 110 * s, 6 * s, 110 * s); g.fillRect(x + w / 2 - 6 * s, y - 110 * s, 6 * s, 110 * s);
                }
                if (o.t === 'block') { g.fillStyle = '#38ef7d'; g.fillRect(x - w / 2, y - 110 * s, w, 110 * s); }
            }

            // Jogador (avatar)
            const air = jt >= 0 ? Math.sin(Math.PI * jt / 0.8) * 100 : 0;
            const h = inp.crouch ? 55 : 105;
            const x = W / 2 + px * LW, y = BY - air;

            g.fillStyle = 'rgba(0,0,0,.4)';
            g.beginPath(); g.ellipse(x, BY + 4, 34, 8, 0, 0, 7); g.fill();

            g.fillStyle = flash > 0 ? '#ff5d6c' : '#38ef7d';
            g.fillRect(x - 22, y - h, 44, h);
            g.fillStyle = '#eef2f8';
            g.beginPath(); g.arc(x, y - h - 12, 12, 0, 7); g.fill();

            // HUD
            g.fillStyle = '#eef2f8'; g.font = 'bold 22px Trebuchet MS, sans-serif';
            g.fillText(Math.floor(dist) + ' m', 20, 34);
            g.fillText('Vidas/Progresso: ' + '♥'.repeat(Math.max(lives, 0)), 20, 64);

            if (over) {
                g.fillStyle = 'rgba(10,13,19,.85)'; g.fillRect(0, 0, W, H);
                g.fillStyle = '#eef2f8'; g.font = 'bold 36px Trebuchet MS, sans-serif'; g.textAlign = 'center';
                g.fillText('Sessão Concluída · ' + Math.floor(dist) + ' m', W / 2, H / 2 - 10);
                g.font = '18px Trebuchet MS, sans-serif';
                g.fillText('Bom trabalho! Clique em "Reiniciar Sessão"', W / 2, H / 2 + 30);
                g.textAlign = 'left';
            }
        }

        function updatePanel() {
            document.getElementById('st').textContent = inp.crouch ? 'abaixado' : (jt >= 0 ? 'elevação/alcance' : NAMES[inp.state] || 'repouso');
            document.getElementById('extra').textContent = 'Atividade: ' + (inp.activity || 0).toFixed(3);
            const m = (v, r) => Math.max(0, Math.min(100, 50 + (v || 0) / r * 50)) + '%';
            document.getElementById('ax').style.left = m(inp.dx, 0.4);
            document.getElementById('ay').style.left = m(inp.dy, 0.3);
            document.getElementById('az').style.left = m(inp.dz, 0.4);
        }

        function loop(t) {
            const dt = Math.min(0.05, (t - last) / 1000);
            last = t;
            update(dt);
            draw();
            updatePanel();
            requestAnimationFrame(loop);
        }

        requestAnimationFrame(loop);