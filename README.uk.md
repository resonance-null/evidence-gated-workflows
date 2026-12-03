<img align="right" src="docs/assets/resonance-null.jpg" alt="Resonance Null Ø" width="72" height="72">

# Evidence-gated Workflows

[English](README.md) · [Resonance Null](https://resonance-null.github.io/uk/) · [Запуски тестів](https://github.com/resonance-null/evidence-gated-workflows/actions/workflows/proof.yml)

Агент має запис про стан рахунку, але бракує документа, який визначає ліміт. Чи може він підготувати чернетку? У цьому репозиторії відповідь можна перевірити кодом. Сім прикладів на Python показують, як перевіряти докази, повторювати операції й передавати рішення людині.

## Відтворити одне рішення

Запустіть приклад із відсутнім записом із кореня репозиторію. Дата в команді задає момент, на який перевіряємо чинність тестових даних.

```sh
python3 evidence-gate/src/evidence_gate.py --input evidence-gate/fixtures/missing.json --as-of 2026-07-30T12:00:00Z
```

| Вхідні дані на цей момент | Рішення | Причина у відповіді програми |
| --- | --- | --- |
| [Є обидва потрібні записи](evidence-gate/fixtures/clean.json) | `draft` — підготувати чернетку | `EVIDENCE_COMPLETE` |
| [Бракує запису про ліміт](evidence-gate/fixtures/missing.json) | `hold` — призупинити | `EVIDENCE_NOT_ADMISSIBLE` |
| [Записи повні, є фінансовий ризик](evidence-gate/fixtures/risk.json) | `escalate` — передати людині | `HUMAN_AUTHORITY_REQUIRED` |

В усіх трьох випадках програма повертає `external_action_authorized: false`. Чернетку можна переглянути. Рішення про зовнішню дію залишається за людиною.

## Запустити перевірки

Для повного прогону потрібна копія репозиторію, отримана через Git, Linux, **Python 3.12 і Node 24.14.0**. Саме так налаштована перевірка на GitHub. Достатньо стандартних бібліотек, без пакетів, ключів та завантаження моделей.

```sh
python3 run_proof.py                            # результати в терміналі
python3 run_proof.py --json > proof-report.json  # ті самі перевірки, один локальний JSON-файл
```

У разі збою обидві команди завершуються з ненульовим кодом. У JSON видно, які кроки пройдено і на якому перевірка зупинилась. Успішний звіт містить `manifest_tree_sha256` — контрольну суму набору файлів із перевіреного [переліку публікації](egoh-demo/public-pack/PUBLICATION_MANIFEST.json). [Приклад передачі на розгляд](egoh-demo/public-pack/example-valid-review.handoff.json) показує запис, який бачить людина.

## Знайти потрібний приклад

| Завдання | Звідки почати |
| --- | --- |
| Визначити, чи вистачає доказів для чернетки | [Перевірка доказів](evidence-gate/README.md) |
| Обмежити кількість повторів і час очікування | [Асинхронне опитування](async-polling-contract/README.md) |
| Простежити шлях від вхідних даних до розгляду людиною | [Зібраний процес](operating-core-demo/README.md) |
| Записати рішення та повторно перевірити спостереження | [Передача на розгляд](egoh-demo/README.md) |
| Перевірити, що квитанція стосується саме прочитаного вмісту | [Незмінний артефакт](immutable-artifact-handoff-demo/README.md) |
| Зіставити запит на дію з локальним симулятором | [Перевірка дії агента](agent-action-admission-demo/README.md) |
| Простежити збіги слів до контрольних сум джерел | [Перевірка локального контексту](bounded-rag-review/README.md) |

Усі приклади працюють локально на штучних даних. Підключення до провайдера, перевірка особи й надійність у виробничій системі потребують окремих випробувань. [Межі прикладів](egoh-demo/public-pack/LIMITS.md) · [Демо у браузері](https://resonance-null.github.io/evidence-gated-workflows/uk.html#failure-traces) · [Ліцензія MIT](LICENSE).
