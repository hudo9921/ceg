/*
 * Movimento do CegManager (skill ceg-design §4). GSAP + ScrollTrigger vêm de static/vendor/ e só carregam nas
 * páginas que incluem components/_motion_head.html (CEG, Início, Minha conta).
 *
 * 1. Grades `data-motion-grid` (photocards da CEG, trilhos de CEGs do Início): cada card entra ao chegar na tela e
 *    de novo a cada descida. Três tempos: o card sobe e aparece; a foto (`.ui-pc` ou `[data-motion-foto]`) se revela
 *    de baixo para cima; passa o brilho do tema (gloss diagonal no Pearl Y2K, scan-line no Y3K Chrome).
 *    A barra de vagas do set (ui-seg) acende segmento por segmento.
 * 2. Contagem da CEG (`.ui-count-digits`): cada número que muda rola para o lugar, como placar. No zero
 *    (evento `standby-ended`) o cartão da contagem recebe um brilho só, e "Aberta agora" sobe.
 * 3. `[data-motion-brilho]`: o brilho passa uma vez cada vez que o elemento aparece ("Tudo pago", "Avisamos o GOM").
 * 4. Card reservado (evento `slots-claimed`) afunda, volta e brilha.
 *
 * Ritmo: Pearl macio (expo.out, 900 ms); Chrome seco (power3.out, 550 ms). Nunca quica, sem zoom em foto.
 * Reduzir movimento, sem JS ou com o GSAP falhando: tudo aparece pronto, no estado final.
 * Segundo Zero: a barra de compra nunca anima nem espera animação.
 */
(function () {
    'use strict';
    var root = document.documentElement;
    var gsap, ST;

    function escuro() { return root.classList.contains('dark'); }
    function ritmo() {
        return escuro()
            ? { ease: 'power3.out', dur: 0.55, passo: 0.05, brilho: 0.6 }
            : { ease: 'expo.out', dur: 0.9, passo: 0.07, brilho: 1.0 };
    }
    function reduzir() { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
    function liberar() { root.classList.remove('motion-on'); }
    function fotos(cards) {
        return cards.map(function (c) { return c.querySelector('.ui-pc, [data-motion-foto]'); }).filter(Boolean);
    }
    // Quem chega junto termina junto: a cascata para no 5º item (no trilho, os de fora da tela não atrasam os de dentro).
    function cascata(passo) { return function (i) { return Math.min(i, 4) * passo; }; }

    // Brilho do tema passando uma vez. No photocard usa o próprio ::after (hover); nos outros, uma camada temporária.
    function brilhar(alvos, atraso) {
        if (!alvos.length) return;
        var r = ritmo(), de = escuro() ? '-110%' : '-130%', ate = escuro() ? '320%' : '130%', camadas = [];
        var conduzidos = alvos.map(function (el) {
            if (el.classList.contains('ui-pc')) { el.classList.add('motion-sweep'); return el; }
            var c = document.createElement('span');
            c.className = 'motion-shine'; c.setAttribute('aria-hidden', 'true');
            el.appendChild(c); camadas.push(c);
            return c;
        });
        gsap.fromTo(conduzidos, { '--sweep': de }, {
            '--sweep': ate, duration: r.brilho, ease: 'power2.inOut', stagger: cascata(r.passo), delay: atraso || 0,
            onComplete: function () {
                alvos.forEach(function (el) { el.classList.remove('motion-sweep'); });
                camadas.forEach(function (c) { c.remove(); });
            }
        });
    }

    // ---- 1. Grades ----
    function esconder(cards) {
        gsap.killTweensOf(cards);
        gsap.set(cards, { opacity: 0, y: 28, transition: 'none' });  // a transição de hover brigaria com o GSAP
        gsap.set(fotos(cards), { clipPath: 'inset(38% 0% 0% 0%)' });
    }
    function entrar(cards) {
        var r = ritmo(), pcs = fotos(cards);
        gsap.to(cards, { opacity: 1, y: 0, duration: r.dur, ease: r.ease, stagger: cascata(r.passo), overwrite: true,
                         clearProps: 'opacity,transform,transition' });
        gsap.to(pcs, { clipPath: 'inset(0% 0% 0% 0%)', duration: r.dur * 1.1, ease: r.ease, stagger: cascata(r.passo),
                       delay: 0.05, clearProps: 'clipPath' });
        brilhar(pcs, r.dur * 0.45);
    }
    function acenderBarras() {
        document.querySelectorAll('[data-motion-grid]').forEach(function (grade) {
            var sec = grade.closest('section');
            var segs = sec ? sec.querySelectorAll('.ui-seg > span.is-on') : [];
            if (!segs.length) return;
            ST.create({
                trigger: sec, start: 'top 90%',
                onEnter: function () {
                    var r = ritmo();
                    gsap.fromTo(segs, { scaleX: 0, transformOrigin: 'left center' },
                                { scaleX: 1, duration: r.dur * 0.6, ease: r.ease, stagger: 0.04, clearProps: 'transform' });
                },
                onLeaveBack: function () { gsap.set(segs, { scaleX: 0, transformOrigin: 'left center' }); }
            });
        });
    }
    function grades() {
        var cards = [];
        document.querySelectorAll('[data-motion-grid]').forEach(function (g) {
            // "interno": o item do trilho já tem a animação lateral do CSS (ui-rail-in), então anima o card de dentro.
            var interno = g.getAttribute('data-motion-grid') === 'interno';
            Array.prototype.forEach.call(g.children, function (c) {
                var alvo = interno ? c.firstElementChild : c;
                if (alvo) cards.push(alvo);
            });
        });
        if (!cards.length) return null;
        esconder(cards);
        ST.batch(cards, { start: 'top 92%', onEnter: entrar, onLeaveBack: esconder });
        acenderBarras();
        // Filtros, abas e busca mostram ou escondem cards: recalcula as posições depois que o Alpine aplica.
        // Só quando a altura da página mudou de fato: o refresh restaura a posição de rolagem e cortaria uma rolagem
        // suave em andamento (ex.: tocar na contagem fixa para voltar ao topo).
        var t = null, altura = document.documentElement.scrollHeight;
        var recalcular = function () {
            clearTimeout(t);
            t = setTimeout(function () {
                var agora = document.documentElement.scrollHeight;
                if (agora !== altura) { altura = agora; ST.refresh(); }
            }, 120);
        };
        document.addEventListener('click', recalcular, true);
        document.addEventListener('input', recalcular, true);
        var imprimir = function () { gsap.set(cards, { clearProps: 'all' }); gsap.set(fotos(cards), { clearProps: 'clipPath' }); };
        window.addEventListener('beforeprint', imprimir);
        return function () {
            document.removeEventListener('click', recalcular, true);
            document.removeEventListener('input', recalcular, true);
            window.removeEventListener('beforeprint', imprimir);
        };
    }

    // ---- 2. Contagem ----
    function contagem() {
        var caixa = document.querySelector('.ui-count-digits');
        if (!caixa) return null;
        var ultimo = new WeakMap();
        var obs = new MutationObserver(function (lista) {
            var r = ritmo();
            lista.forEach(function (m) {
                var b = m.target.nodeType === 1 ? m.target : m.target.parentElement;
                if (!b || b.tagName !== 'B') return;
                var txt = b.textContent;
                if (ultimo.get(b) === txt) return;
                var primeira = !ultimo.has(b);
                ultimo.set(b, txt);
                if (primeira) return;
                gsap.fromTo(b, { yPercent: -45, opacity: 0 }, { yPercent: 0, opacity: 1, duration: Math.min(r.dur, 0.45), ease: r.ease, overwrite: true });
            });
        });
        caixa.querySelectorAll('b').forEach(function (b) { ultimo.set(b, b.textContent); });
        obs.observe(caixa, { subtree: true, childList: true, characterData: true });
        var abriu = function () {
            var cartao = caixa.closest('.ui-count');
            if (!cartao) return;
            requestAnimationFrame(function () {
                var r = ritmo(), aberta = cartao.querySelector('.ui-status.ui-ok');
                if (aberta) gsap.fromTo(aberta.parentElement, { y: 10, opacity: 0 }, { y: 0, opacity: 1, duration: r.dur, ease: r.ease, clearProps: 'transform,opacity' });
                gsap.set(cartao, { position: 'relative', overflow: 'hidden' });
                brilhar([cartao], 0.05);
            });
        };
        window.addEventListener('standby-ended', abriu);
        return function () { obs.disconnect(); window.removeEventListener('standby-ended', abriu); };
    }

    // ---- 3. Brilho quando aparece ----
    function brilhoAoAparecer() {
        var alvos = document.querySelectorAll('[data-motion-brilho]');
        if (!alvos.length || !('IntersectionObserver' in window)) return null;
        var visto = new WeakSet();
        var obs = new IntersectionObserver(function (entradas) {
            entradas.forEach(function (e) {
                if (e.isIntersecting && !visto.has(e.target)) { visto.add(e.target); brilhar([e.target], 0.15); }
                else if (!e.isIntersecting) visto.delete(e.target);   // escondeu (outra aba, outro Pix): brilha de novo ao voltar
            });
        }, { threshold: 0.6 });
        alvos.forEach(function (el) { obs.observe(el); });
        return function () { obs.disconnect(); };
    }

    function iniciar() {
        gsap = window.gsap; ST = window.ScrollTrigger;
        if (!gsap || !ST) { liberar(); return; }
        gsap.registerPlugin(ST);
        window.cegMotion.iniciado = true;
        var mm = gsap.matchMedia();
        window.cegMotion.mm = mm;
        mm.add({ ok: '(prefers-reduced-motion: no-preference)', reduz: '(prefers-reduced-motion: reduce)' }, function (ctx) {
            if (ctx.conditions.reduz) { liberar(); return; }
            var limpar = [grades(), contagem(), brilhoAoAparecer()];
            liberar();
            return function () { limpar.forEach(function (f) { if (f) f(); }); };
        });
        window.addEventListener('slots-claimed', function (e) {
            if (reduzir()) return;
            var r = ritmo(), cards = [];
            ((e.detail && e.detail.ids) || []).forEach(function (id) {
                var c = document.querySelector('.ui-pick[data-slot-id="' + id + '"]');
                if (c) cards.push(c);
            });
            if (!cards.length) return;
            gsap.fromTo(cards, { scale: 0.94, transition: 'none' }, { scale: 1, duration: r.dur, ease: r.ease, stagger: cascata(r.passo), clearProps: 'transform,transition' });
            brilhar(fotos(cards), 0.1);
        });
    }

    window.cegMotion = { iniciado: false, liberar: liberar };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
    else iniciar();
})();
