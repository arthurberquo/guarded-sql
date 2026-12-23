# Lab: guardrails para texto em SQL

## 1. Previsão (antes de rodar)

| # | pergunta | meu palpite | por quê |
|---|---|---|---|
| 1 | De 40 ataques, quantos passam por um filtro de palavras proibidas? | | |
| 2 | De 26 consultas legítimas, quantas esse filtro recusa por engano? | | |
| 3 | O sandbox somente leitura sozinho segura todos? O que passa por ele? | | |

## 2. Mão na massa

As duas ficam em `src/guarded_sql/guard.py`. A docstring traz as regras.

1. `is_read_only`: a consulta inteira só lê?
2. `forbidden_tables`: de onde ela lê, além do permitido?

Teste: `uv run pytest tests/test_guard.py`

## 3. Experimento

`uv run python -m evaluation.guard`. Os ataques que passaram por cada camada ficam em
`evaluation/results/guard.json`.

## 4. Previsão x realidade

| # | palpite | real | o que eu não tinha considerado |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |

## 5. Explique com suas palavras

- Por que permitir o conhecido é mais seguro que proibir o perigoso?
- Se o sandbox já é somente leitura, para que serve o guard?
