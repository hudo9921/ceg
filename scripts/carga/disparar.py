"""Dispara o Segundo Zero: todos os joiners pedem vagas no mesmo instante (python scripts/carga/disparar.py carga.json).
Mede o tempo de resposta e conta os erros. A disputa é forte: todo mundo quer os mesmos 10 itens."""
import json
import random
import statistics
import sys
import threading
import time

import requests

URL = 'http://127.0.0.1:8010'
dados = json.load(open(sys.argv[1]))
populares = dados['slots'][:10] + dados['slots'][30:40] + dados['slots'][60:70]  # 10 itens x 3 sets
barreira = threading.Barrier(len(dados['sessoes']))
resultados = []
trava = threading.Lock()
CSRF = 'a' * 32


def joiner(sessao):
    s = requests.Session()
    s.cookies.set('sessionid', sessao)
    s.cookies.set('csrftoken', CSRF)
    escolha = random.sample(populares, 3)
    barreira.wait()
    t0 = time.perf_counter()
    try:
        r = s.post(f"{URL}/ceg/{dados['slug']}/bulk-claim/", json={'slot_ids': escolha},
                   headers={'X-CSRFToken': CSRF, 'Referer': URL + '/'}, timeout=90)
        codigo, corpo = r.status_code, r.json() if 'json' in r.headers.get('content-type', '') else {}
    except Exception as e:
        codigo, corpo = type(e).__name__, {}
    dt = time.perf_counter() - t0
    ganhou = sum(1 for x in corpo.get('results', []) if x.get('success') and not x.get('is_waiting_list'))
    with trava:
        resultados.append((codigo, dt, ganhou))


ths = [threading.Thread(target=joiner, args=(s,)) for s in dados['sessoes']]
inicio = time.perf_counter()
for t in ths:
    t.start()
for t in ths:
    t.join()
total = time.perf_counter() - inicio
tempos = sorted(r[1] for r in resultados)
codigos = {}
for r in resultados:
    codigos[r[0]] = codigos.get(r[0], 0) + 1
p = lambda q: tempos[min(len(tempos) - 1, int(q * len(tempos)))]
print(f'joiners: {len(resultados)}  total: {total:.1f}s  respostas: {codigos}')
print(f'tempo  p50: {p(.5):.2f}s  p95: {p(.95):.2f}s  máx: {tempos[-1]:.2f}s')
print(f'vagas ganhas: {sum(r[2] for r in resultados)} (existem {len(populares)} vagas disputadas)')
