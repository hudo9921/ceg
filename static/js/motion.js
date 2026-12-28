/*
 * Movimento do CegManager (skill ceg-design §4). GSAP + ScrollTrigger vêm de static/vendor/ e só carregam na página da CEG.
 *
 * Grande momento da página: os photocards de TODOS os sets (e dos avulsos) entram quando chegam na tela, e
 * entram de novo se a pessoa voltar para cima e descer outra vez (quem já passou por eles rolando para cima não
 * vê nada se repetir). Cada entrada tem três tempos, com a assinatura de cada tema:
 *   1. o card sobe e aparece (fileira em cascata de 70 ms);
 *   2. a foto se revela de baixo para cima, como quem tira o photocard da capinha;
 *   3. passa o brilho do photocard: gloss holográfico na diagonal (Pearl Y2K) ou scan-line de cima a baixo (Y3K Chrome).
 * A barra de vagas do set (ui-seg) acende segmento por segmento quando o título do set entra.
 * Card reservado (evento `slots-claimed`) afunda, volta e ganha o brilho: o objeto que mudou responde.
 *
 * Ritmo: Pearl macio (expo.out, 900 ms); Chrome seco (power3.out, 550 ms). Nunca quica, sem zoom na foto.
 * Reduzir movimento, sem JS ou com o GSAP falhando: tudo aparece pronto (ver _detail_motion_head.html).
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
    function liberar() { root.classList.remove('motion-on'); }
    function fotos(cards) { return cards.map(function (c) { return c.querySelector('.ui-pc'); }).filter(Boolean); }

    function brilhar(pcs, atraso) {
        var r = ritmo(), de = escuro() ? -110 : -130, ate = escuro() ? 320 : 130;
        pcs.forEach(function (pc) { pc.classList.add('motion-sweep'); });
        return gsap.fromTo(pcs, { '--sweep': de + '%' }, {
            '--sweep': ate + '%', duration: r.brilho, ease: 'power2.inOut', stagger: r.passo, delay: atraso || 0,
            onComplete: function () { pcs.forEach(function (pc) { pc.classList.remove('motion-sweep'); }); }
        });
    }

    function esconder(cards) {
        gsap.killTweensOf(cards);
        gsap.set(cards, { opacity: 0, y: 28, transition: 'none' });  // a transição de hover do .ui-pick brigaria com o GSAP
        gsap.set(fotos(cards), { clipPath: 'inset(38% 0% 0% 0%)' });
    }

    function entrar(cards) {
        var r = ritmo(), pcs = fotos(cards);
        gsap.to(cards, { opacity: 1, y: 0, duration: r.dur, ease: r.ease, stagger: r.passo, overwrite: true,
                         clearProps: 'opacity,transform,transition' });
        gsap.to(pcs, { clipPath: 'inset(0% 0% 0% 0%)', duration: r.dur * 1.1, ease: r.ease, stagger: r.passo,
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

    function iniciar() {
        gsap = window.gsap; ST = window.ScrollTrigger;
        if (!gsap || !ST) { liberar(); return; }
        gsap.registerPlugin(ST);
        window.cegMotion.iniciado = true;
        var mm = gsap.matchMedia();
        window.cegMotion.mm = mm;
        mm.add({ ok: '(prefers-reduced-motion: no-preference)', reduzir: '(prefers-reduced-motion: reduce)' }, function (ctx) {
            var cards = gsap.utils.toArray('[data-motion-grid] > .ui-pick');
            if (ctx.conditions.reduzir || !cards.length) { liberar(); return; }
            esconder(cards);
            liberar();
            ST.batch(cards, {
                start: 'top 92%',
                onEnter: entrar,
                onLeaveBack: esconder   // saiu por baixo da tela: prepara para entrar de novo na próxima descida
            });
            acenderBarras();
            // Trocar de aba (Set 1, Avulsos...) mostra grades que estavam escondidas: recalcula as posições.
            var filtros = document.querySelector('[aria-label="Filtrar itens da CEG"]');
            var recalcular = function () { setTimeout(function () { ST.refresh(); }, 60); };
            if (filtros) filtros.addEventListener('click', recalcular);
            var imprimir = function () { gsap.set(cards, { clearProps: 'all' }); gsap.set(fotos(cards), { clearProps: 'clipPath' }); };
            window.addEventListener('beforeprint', imprimir);
            return function () {
                if (filtros) filtros.removeEventListener('click', recalcular);
                window.removeEventListener('beforeprint', imprimir);
            };
        });
        window.addEventListener('slots-claimed', function (e) {
            if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
            var r = ritmo(), cards = [];
            ((e.detail && e.detail.ids) || []).forEach(function (id) {
                var c = document.querySelector('.ui-pick[data-slot-id="' + id + '"]');
                if (c) cards.push(c);
            });
            if (!cards.length) return;
            gsap.fromTo(cards, { scale: 0.94, transition: 'none' }, { scale: 1, duration: r.dur, ease: r.ease, stagger: r.passo, clearProps: 'transform,transition' });
            brilhar(fotos(cards), 0.1);
        });
    }

    window.cegMotion = { iniciado: false, liberar: liberar };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
    else iniciar();
})();
