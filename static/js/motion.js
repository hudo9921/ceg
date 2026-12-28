/*
 * Movimento do CegManager (skill ceg-design §4). GSAP vem de static/vendor/ e só é carregado nas páginas que animam.
 *
 * - Grande momento da página da CEG: os photocards do primeiro set ([data-motion-grid]) se organizam quando a
 *   grade aparece na tela (no celular ela fica abaixo da dobra).
 *   As fileiras descem em cascata (80 ms); os cards de uma fileira chegam quase juntos (30 ms).
 * - Resposta no próprio card: vaga reservada (evento `slots-claimed`) afunda e volta.
 * - Ritmo por tema: Pearl Y2K macio (expo.out, 800 ms); Y3K Chrome seco (power3.out, 500 ms). Nunca quica.
 * - Reduzir movimento, sem JS ou se o GSAP falhar: tudo aparece pronto (a classe `motion-on`, que esconde os
 *   cards antes da entrada, é posta no <head> só quando dá para animar e sai sozinha em 1,5 s se nada rodar).
 * - Segundo Zero: a barra de compra nunca anima nem espera animação.
 */
(function () {
    'use strict';
    var root = document.documentElement;
    var MAX_CARDS = 12;

    function ritmo() {
        return root.classList.contains('dark')
            ? { ease: 'power3.out', dur: 0.5 }
            : { ease: 'expo.out', dur: 0.8 };
    }

    function liberar() { root.classList.remove('motion-on'); }

    function cardsDaGrade() {
        var grade = document.querySelector('[data-motion-grid]');
        if (!grade) return [];
        return Array.prototype.filter.call(grade.children, function (el) {
            return el.classList.contains('ui-pick') && el.offsetParent !== null;
        }).slice(0, MAX_CARDS);
    }

    function atrasos(cards) {
        // Uma leitura de layout só, na abertura: fileira pela posição vertical, coluna pela ordem na fileira.
        var topos = [], linhas = {};
        cards.forEach(function (c) {
            var t = Math.round(c.offsetTop);
            if (topos.indexOf(t) === -1) topos.push(t);
        });
        topos.sort(function (a, b) { return a - b; });
        return cards.map(function (c) {
            var linha = topos.indexOf(Math.round(c.offsetTop));
            linhas[linha] = (linhas[linha] || 0) + 1;
            return linha * 0.08 + (linhas[linha] - 1) * 0.03;
        });
    }

    function iniciar() {
        if (!window.gsap) { liberar(); return; }
        window.cegMotion.iniciado = true;
        var mm = window.gsap.matchMedia();
        window.cegMotion.mm = mm;
        mm.add({ ok: '(prefers-reduced-motion: no-preference)', reduzir: '(prefers-reduced-motion: reduce)' }, function (ctx) {
            var cards = cardsDaGrade();
            if (ctx.conditions.reduzir || !cards.length) { liberar(); return; }
            var r = ritmo(), espera = atrasos(cards);
            window.gsap.set(cards, { opacity: 0, y: 14 });
            liberar();
            var entrar = function () {
                cards.forEach(function (c, i) {
                    window.gsap.to(c, { opacity: 1, y: 0, duration: r.dur, ease: r.ease, delay: espera[i], clearProps: 'opacity,transform' });
                });
            };
            // No celular a grade fica abaixo da dobra: a entrada roda quando ela aparece na tela, não ao abrir.
            if (!('IntersectionObserver' in window)) { entrar(); return; }
            var obs = new IntersectionObserver(function (entradas) {
                if (entradas.some(function (e) { return e.isIntersecting; })) { obs.disconnect(); entrar(); }
            }, { threshold: 0.15 });
            obs.observe(cards[0]);
            var imprimir = function () { obs.disconnect(); window.gsap.set(cards, { clearProps: 'opacity,transform' }); };
            window.addEventListener('beforeprint', imprimir);  // impressão sai sempre completa
            return function () { obs.disconnect(); window.removeEventListener('beforeprint', imprimir); };
        });
        window.addEventListener('slots-claimed', function (e) {
            if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
            var ids = (e.detail && e.detail.ids) || [], r = ritmo();
            ids.forEach(function (id) {
                var card = document.querySelector('.ui-pick[data-slot-id="' + id + '"]');
                if (card) window.gsap.fromTo(card, { scale: 0.97 }, { scale: 1, duration: r.dur * 0.75, ease: r.ease, clearProps: 'transform' });
            });
        });
    }

    window.cegMotion = { iniciado: false, liberar: liberar };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
    else iniciar();
})();
