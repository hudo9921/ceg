/*
 * Modo apresentação da demonstração (docs/DEMO.md §4). Só é carregado com DEMO_MODE (templates/core/partials/_demo_tour.html).
 * Toca os capítulos de static/js/demo_tour_roteiro.js: vai às páginas, destaca o que importa, mostra a legenda e um cursor
 * visível clica nos botões de verdade. O ponto do roteiro fica no sessionStorage, então segue sozinho depois de cada navegação.
 *
 * Passos: { ir }, { conta }, { reiniciar }, { diz, em }, { clica, vai }, { marca }, { digita, texto }, { espera, ate }, { faz }.
 * Seletor: 'css', 'css::texto visível' ou uma lista de alternativas (vale a primeira que aparecer).
 */
(function () {
    'use strict';
    const CHAVE = 'demoTour';
    const ROTEIRO = () => window.DEMO_ROTEIRO || [];
    const dorme = (ms) => new Promise((r) => setTimeout(r, ms));

    let estado = null;      // { cap, passo, tocando, completo, ritmo, cfg }
    let saindo = false;     // a página está sendo trocada: nada mais roda aqui
    let rodando = false;
    let pulo = null;        // resolve a espera atual quando o apresentador toca "Próximo"
    let ui = {};
    let geracao = 0;        // muda a cada iniciar/parar: um laço antigo para sozinho

    // ---------- estado ----------
    function ler() { try { return JSON.parse(sessionStorage.getItem(CHAVE) || 'null'); } catch (e) { return null; } }
    function salvar() { try { sessionStorage.setItem(CHAVE, JSON.stringify(estado)); } catch (e) { /* aba privada */ } }
    function limpar() { try { sessionStorage.removeItem(CHAVE); } catch (e) { /* aba privada */ } }
    window.addEventListener('pagehide', () => { saindo = true; });
    window.addEventListener('beforeunload', () => { saindo = true; });

    // ---------- elementos ----------
    function visivel(el) {
        if (!el || !el.isConnected) return false;
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    }
    function achar(sel) {
        for (const alt of [].concat(sel)) {
            const [css, texto] = alt.split('::');
            const lista = [...document.querySelectorAll(css)].filter(visivel)
                .filter((el) => !el.closest('.demo-tour'));
            const el = texto ? lista.find((e) => (e.innerText || e.value || '').toLowerCase().includes(texto.toLowerCase())) : lista[0];
            if (el) return el;
        }
        return null;
    }
    async function esperar(sel, ate) {
        const fim = Date.now() + (ate || 6000);
        while (Date.now() < fim) {
            if (saindo) return null;
            const el = achar(sel);
            if (el) return el;
            await dorme(150);
        }
        return null;
    }

    // ---------- interface ----------
    function icone(nome) { return `<i data-lucide="${nome}" class="w-4 h-4" stroke-width="1.75"></i>`; }
    function montarUI() {
        if (ui.caixa) return;
        const raiz = document.createElement('div');
        raiz.className = 'demo-tour';
        raiz.innerHTML = `
            <div class="demo-tour-anel" hidden></div>
            <div class="demo-tour-cursor" hidden><i data-lucide="mouse-pointer-2" class="w-7 h-7" stroke-width="1.75"></i></div>
            <section class="demo-tour-caixa ui-card ui-hud" role="status" aria-live="polite">
                <div class="demo-tour-topo">
                    <span class="ui-label demo-tour-cap"></span>
                    <span class="ui-mono ui-muted demo-tour-conta"></span>
                </div>
                <p class="demo-tour-texto"></p>
                <div class="demo-tour-barra"><span></span></div>
                <div class="demo-tour-botoes">
                    <button type="button" class="ui-btn ui-btn-ghost ui-btn-sm" data-acao="pausa" aria-label="Pausar">${icone('pause')}<span>Pausar</span></button>
                    <button type="button" class="ui-btn ui-btn-ghost ui-btn-sm" data-acao="proximo" aria-label="Próximo passo">${icone('skip-forward')}<span>Próximo</span></button>
                    <button type="button" class="ui-btn ui-btn-ghost ui-btn-sm" data-acao="parar" aria-label="Parar">${icone('x')}<span>Parar</span></button>
                </div>
            </section>`;
        document.body.appendChild(raiz);
        ui = {
            raiz, anel: raiz.querySelector('.demo-tour-anel'), cursor: raiz.querySelector('.demo-tour-cursor'),
            caixa: raiz.querySelector('.demo-tour-caixa'), cap: raiz.querySelector('.demo-tour-cap'),
            conta: raiz.querySelector('.demo-tour-conta'), texto: raiz.querySelector('.demo-tour-texto'),
            barra: raiz.querySelector('.demo-tour-barra span'), botoes: raiz.querySelector('.demo-tour-botoes'),
        };
        ui.botoes.addEventListener('click', (e) => {
            const b = e.target.closest('button');
            if (!b) return;
            if (b.dataset.acao === 'pausa') alternarPausa();
            if (b.dataset.acao === 'proximo') proximo();
            if (b.dataset.acao === 'parar') parar();
            if (b.dataset.acao === 'capitulo') iniciar(Number(b.dataset.cap), false);
            if (b.dataset.acao === 'demo') { limpar(); location.href = '/demo/'; }
        });
        document.addEventListener('keydown', (e) => {
            if (!estado || e.target.closest('input, textarea, select, [contenteditable]')) return;
            if (e.key === ' ' && !e.ctrlKey) { e.preventDefault(); alternarPausa(); }
            if (e.key === 'ArrowRight') { e.preventDefault(); proximo(); }
        });
        // O cursor começa no meio da tela.
        moverCursor(innerWidth / 2, innerHeight * 0.6, true);
        acompanharAnel();
        window.lucide?.createIcons?.();
    }
    function legenda(texto) {
        const cap = ROTEIRO()[estado.cap];
        const passos = cap.passos.length;
        ui.cap.textContent = `${estado.cap + 1}. ${cap.titulo}`;
        ui.conta.textContent = estado.cfg?.contaAtual || '';
        if (texto != null) ui.texto.textContent = texto;
        ui.barra.style.width = `${Math.round(((estado.passo + 1) / passos) * 100)}%`;
        atualizarPausa();
    }
    function atualizarPausa() {
        const b = ui.botoes.querySelector('[data-acao=pausa]');
        if (!b) return;
        b.innerHTML = estado.tocando ? `${icone('pause')}<span>Pausar</span>` : `${icone('play')}<span>Continuar</span>`;
        window.lucide?.createIcons?.();
    }
    let alvoAnel = null;
    function destacar(el) {
        alvoAnel = el || null;
        ui.anel.hidden = !el;
    }
    function acompanharAnel() {
        const passo = () => {
            if (alvoAnel && alvoAnel.isConnected && visivel(alvoAnel)) {
                const r = alvoAnel.getBoundingClientRect();
                Object.assign(ui.anel.style, { top: `${r.top - 6}px`, left: `${r.left - 6}px`, width: `${r.width + 12}px`, height: `${r.height + 12}px` });
                ui.anel.hidden = false;
            } else if (alvoAnel) {
                ui.anel.hidden = true;
            }
            requestAnimationFrame(passo);
        };
        requestAnimationFrame(passo);
    }
    function moverCursor(x, y, semAnimar) {
        ui.cursor.hidden = false;
        ui.cursor.classList.toggle('sem-animar', !!semAnimar);
        ui.cursor.style.transform = `translate(${x}px, ${y}px)`;
    }
    async function apontar(el) {
        el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' });
        await dorme(450);
        const r = el.getBoundingClientRect();
        moverCursor(r.left + Math.min(r.width / 2, 60), r.top + r.height / 2);
        destacar(el);
        await dorme(750 / ritmo());
    }
    function pulsar() {
        ui.cursor.classList.remove('clicou');
        void ui.cursor.offsetWidth;
        ui.cursor.classList.add('clicou');
    }

    // ---------- tempo ----------
    function ritmo() { return Number(estado?.ritmo) || 1; }
    function tempoDeLeitura(texto) { return Math.max(2600, (texto || '').length * 58) / ritmo(); }
    async function aguardar(ms) {
        // Respeita a pausa e o botão "Próximo".
        let restante = ms;
        await new Promise((resolve) => {
            pulo = resolve;
            const tique = () => {
                if (saindo) return;
                if (estado?.tocando) restante -= 100;
                if (restante <= 0) return resolve();
                setTimeout(tique, 100);
            };
            tique();
        });
        pulo = null;
    }

    // ---------- servidor da demo ----------
    async function postar(url, dados) {
        const corpo = new URLSearchParams(dados);
        const csrf = (document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/) || [])[1];
        if (csrf) corpo.set('csrfmiddlewaretoken', decodeURIComponent(csrf));
        await fetch(url, { method: 'POST', body: corpo, credentials: 'same-origin', redirect: 'manual',
            headers: { 'X-CSRFToken': csrf ? decodeURIComponent(csrf) : '' } });
    }
    const CONTAS = {
        gom: (c) => ({ tipo: 'gom', alvo: c.dona, rotulo: 'Dona do GOM' }),
        ajudante: (c) => ({ tipo: 'gom', alvo: c.ajudante, rotulo: 'Ajudante (só logística)' }),
        marina: (c) => ({ tipo: 'joiner', alvo: c.marina, rotulo: 'Marina (joiner)' }),
        lucas: (c) => ({ tipo: 'joiner', alvo: c.lucas, rotulo: 'Lucas (joiner estreante)' }),
        sair: () => ({ tipo: 'sair', alvo: '', rotulo: 'Visitante (sem login)' }),
    };

    // ---------- ações nomeadas ({ faz: 'nome' }) ----------
    const FAZ = {
        limparLista() { window.Alpine?.store('claimSelection')?.clear?.(); },
        abrirBusca() { window.dispatchEvent(new CustomEvent('abrir-busca')); },
        fecharTudo() { (document.activeElement || document).dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); },
        recarregar() { location.reload(); return 'vai'; },
        topo() { scrollTo({ top: 0, behavior: 'smooth' }); },
    };

    // ---------- execução ----------
    async function executar(p) {
        const cfg = estado.cfg || {};
        if (p.ir) {
            const destino = new URL(p.ir, location.origin);
            const jaFoi = estado.irPara === destino.href;  // se o site redirecionou, conta como chegado
            if (!jaFoi && destino.pathname + destino.search !== location.pathname + location.search) {
                estado.irPara = destino.href;
                if (p.diz) { legenda(p.diz); destacar(null); await aguardar(700); }
                if (saindo) return;
                return navegar(destino.href);
            }
            delete estado.irPara;
            if (p.diz) { legenda(p.diz); destacar(null); await aguardar(tempoDeLeitura(p.diz)); }
            return;
        }
        if (p.conta) {
            const c = CONTAS[p.conta](cfg);
            legenda(p.diz || `Entrando como ${c.rotulo}…`);
            destacar(null);
            await postar('/demo/entrar/', { tipo: c.tipo, alvo: c.alvo });
            estado.cfg.contaAtual = c.rotulo;
            ui.conta.textContent = c.rotulo;
            await aguardar(900 / ritmo());
            return;
        }
        if (p.reiniciar) {
            legenda(p.diz || 'Reiniciando a contagem da CEG do segundo zero…');
            await postar('/demo/reiniciar/', { segundos: p.reiniciar });
            estado.cfg.abreEm = Date.now() + p.reiniciar * 1000;
            await aguardar(700);
            return;
        }
        if (p.faz) {
            if (p.diz) legenda(p.diz);
            const r = FAZ[p.faz]?.();
            if (r === 'vai') return esperarSaida();
            await aguardar(p.ms || 500);
            return;
        }
        if (p.espera) {
            legenda(p.diz);
            const el = await esperarComRecarga(p);
            if (!el) return p.opcional ? undefined : falhou(p.falha || 'Não apareceu o que eu esperava nesta tela.');
            if (p.mostra !== false) await apontar(el);
            if (p.depois) { legenda(p.depois); await aguardar(tempoDeLeitura(p.depois)); }
            return;
        }
        const sel = p.clica || p.marca || p.digita || p.em;
        let el = null;
        if (sel) {
            el = await esperar(sel, p.ate || 6000);
            if (!el) {
                if (p.opcional) return;
                return falhou(p.falha || 'Não achei o botão desta etapa. Talvez já tenha sido feita antes: rode a demo com -Reset para recomeçar.');
            }
        }
        if (p.diz) legenda(p.diz);
        if (el) await apontar(el); else destacar(null);
        if (p.clica || p.marca) {
            if (p.diz) await aguardar(Math.min(tempoDeLeitura(p.diz), 3800 / ritmo()));
            if (saindo) return;
            pulsar();
            await dorme(160);
            if (p.marca) { if (!el.checked) el.click(); }
            else el.click();
            if (p.vai) return esperarSaida();
            await aguardar(p.ms || 1100 / ritmo());
            return;
        }
        if (p.digita) {
            el.focus();
            el.value = '';
            for (const ch of p.texto) {
                el.value += ch;
                el.dispatchEvent(new Event('input', { bubbles: true }));
                await dorme(90 / ritmo());
            }
            await aguardar(p.ms || 1200);
            return;
        }
        await aguardar(p.ms || tempoDeLeitura(p.diz));
    }
    async function esperarComRecarga(p) {
        // Algumas telas só mudam com F5 (ex.: a CEG que acabou de abrir). `recarregar` é o tempo até recarregar uma vez.
        const ate = p.ate || 8000;
        if (!p.recarregar) return esperar(p.espera, ate);
        const el = await esperar(p.espera, p.recarregar);
        if (el || saindo) return el;
        if (!estado.recarregou) { estado.recarregou = true; salvar(); location.reload(); return esperarSaida(); }
        return esperar(p.espera, ate);
    }
    function navegar(url) {
        salvar();
        location.href = url;
        return esperarSaida();
    }
    async function esperarSaida() {
        // O passo seguinte roda na página nova; se a navegação não vier, segue aqui mesmo.
        await dorme(9000);
    }
    async function falhou(msg) {
        estado.tocando = false;
        salvar();
        legenda(msg);
        destacar(null);
        await new Promise((r) => { pulo = r; });
        pulo = null;
    }

    async function rodar() {
        if (rodando || !estado) return;
        rodando = true;
        const minha = geracao;
        montarUI();
        while (estado && !saindo && minha === geracao) {
            const caps = ROTEIRO();
            const cap = caps[estado.cap];
            if (!cap) { limpar(); break; }
            if (estado.passo >= cap.passos.length) {
                if (estado.completo && estado.cap + 1 < caps.length) { estado.cap += 1; estado.passo = 0; salvar(); continue; }
                fimDoCapitulo();
                break;
            }
            while (estado && !estado.tocando && !saindo && minha === geracao) await dorme(150);
            if (!estado || saindo || minha !== geracao) break;
            const i = estado.passo;
            const p = cap.passos[i];
            // A página nova continua do passo seguinte; uma espera que pode recarregar a tela roda de novo.
            const repete = !!((p.espera && p.recarregar) || p.ir);  // `ir` termina na página nova, com a legenda lá
            estado.passo = repete ? i : i + 1;
            if (!repete) delete estado.recarregou;
            salvar();
            legenda();
            await executar(p);
            if (!estado || saindo || minha !== geracao) break;
            if (repete) { estado.passo = i + 1; delete estado.recarregou; salvar(); }
        }
        if (minha === geracao) rodando = false;
    }
    function fimDoCapitulo() {
        const caps = ROTEIRO();
        const cap = caps[estado.cap];
        destacar(null);
        ui.cursor.hidden = true;
        ui.cap.textContent = `${estado.cap + 1}. ${cap.titulo}`;
        ui.texto.textContent = cap.fim || 'Fim deste capítulo.';
        ui.barra.style.width = '100%';
        const prox = caps[estado.cap + 1];
        ui.botoes.innerHTML = (prox ? `<button type="button" class="ui-btn ui-btn-primary ui-btn-sm" data-acao="capitulo" data-cap="${estado.cap + 1}">${icone('play')}<span>${prox.titulo}</span></button>` : '')
            + `<button type="button" class="ui-btn ui-btn-ghost ui-btn-sm" data-acao="demo">${icone('presentation')}<span>Voltar à demo</span></button>`;
        window.lucide?.createIcons?.();
        estado.tocando = false;
        salvar();
    }

    // ---------- comandos ----------
    function alternarPausa() {
        if (!estado) return;
        estado.tocando = !estado.tocando;
        salvar();
        atualizarPausa();
        if (estado.tocando && pulo) pulo();  // depois de uma falha, "Continuar" segue para o próximo passo
    }
    function proximo() {
        if (!estado) return;
        if (pulo) pulo();
    }
    function parar() {
        geracao += 1;
        limpar();
        estado = null;
        saindo = true;
        ui.raiz?.remove();
        ui = {};
    }
    function iniciar(cap, completo) {
        const atual = ler() || {};
        const cfg = Object.assign({}, atual.cfg || {}, window.DEMO_TOUR_CFG || {});
        estado = { cap, passo: 0, tocando: true, completo: !!completo, ritmo: cfg.ritmo || 1, cfg };
        salvar();
        if (ui.raiz) { ui.raiz.remove(); ui = {}; }
        geracao += 1;
        saindo = false;
        rodando = false;
        rodar();
    }
    window.demoTour = { iniciar, parar };

    document.addEventListener('DOMContentLoaded', () => {
        // /demo/: a lista de capítulos vem do roteiro; data-demo-tour="<índice>" ou "tudo".
        const lista = document.getElementById('demo-capitulos');
        if (lista) {
            lista.innerHTML = ROTEIRO().map((c, i) => `<button type="button" data-demo-tour="${i}" class="ui-btn ui-btn-ghost justify-start">`
                + `<i data-lucide="${c.icone || 'play'}" class="w-4 h-4" stroke-width="1.75"></i><span>${i + 1}. ${c.titulo}</span></button>`).join('');
            window.lucide?.createIcons?.();
        }
        const cfgEl = document.getElementById('demo-tour-cfg');
        if (cfgEl) { try { window.DEMO_TOUR_CFG = JSON.parse(cfgEl.textContent); } catch (e) { /* sem contas */ } }
        document.addEventListener('click', (e) => {
            const b = e.target.closest('[data-demo-tour]');
            if (!b) return;
            const ritmoSel = document.getElementById('demo-ritmo');
            window.DEMO_TOUR_CFG = Object.assign({}, window.DEMO_TOUR_CFG, { ritmo: Number(ritmoSel?.value || 1) });
            const v = b.dataset.demoTour;
            iniciar(v === 'tudo' ? 0 : Number(v), v === 'tudo');
        });
        estado = ler();
        if (estado) setTimeout(rodar, 900);  // dá tempo do Alpine montar a página
    });
})();
