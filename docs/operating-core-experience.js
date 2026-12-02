"use strict";

const CORE_STAGES = Object.freeze([
  Object.freeze({ id: "system-boundary", reference: "typed-source-target-boundary", input: "named-source-target-owner-schema", limit: "no-external-system-access-or-production" }),
  Object.freeze({ id: "evidence-decision", reference: "fail-closed-decision-trace", input: "agreed-valid-and-hostile-fixtures", limit: "no-production-evidence-or-certification-claim" }),
  Object.freeze({ id: "bounded-lifecycle", reference: "fingerprint-bounded-retries-terminal-states", input: "platform-version-and-test-environment", limit: "no-live-worker-or-multi-writer-claim" }),
  Object.freeze({ id: "human-authority", reference: "named-human-decision-boundary", input: "human-approved-action-and-decision-owner", limit: "no-automatic-activation-or-external-action" }),
  Object.freeze({ id: "receipt-handoff", reference: "fixture-hashes-decision-and-known-limits", input: "reviewable-handoff-and-next-decision", limit: "no-provider-observation-or-production-receipt" }),
]);

const CORE_COPY = Object.freeze({
  en: Object.freeze({
    "system-boundary": Object.freeze({ title: "System boundary", reference: "Typed source-to-target boundary", input: "Named source, target, owner, and schema", limit: "No external system access or production." }),
    "evidence-decision": Object.freeze({ title: "Evidence decision", reference: "Fail-closed decision trace", input: "Agreed valid and hostile fixtures", limit: "No production evidence or certification claim." }),
    "bounded-lifecycle": Object.freeze({ title: "Bounded lifecycle", reference: "Fingerprint, bounded retries, terminal states", input: "Platform version and test environment", limit: "No live worker or multi-writer claim." }),
    "human-authority": Object.freeze({ title: "Human authority", reference: "Named human decision boundary", input: "Human-approved action and decision owner", limit: "No automatic activation or external action." }),
    "receipt-handoff": Object.freeze({ title: "Receipt / handoff", reference: "Fixture hashes, decision, and known limits", input: "Reviewable handoff and next decision", limit: "No provider observation or production receipt." }),
  }),
  uk: Object.freeze({
    "system-boundary": Object.freeze({ title: "Межа системи", reference: "Звідки надходять дані та куди їх передають", input: "Джерело, отримувач, відповідальний і схема даних", limit: "Приклад працює з локальними даними." }),
    "evidence-decision": Object.freeze({ title: "Перевірка доказів", reference: "Запис рішення з причиною зупинки", input: "Приклади для прийняття й відмови", limit: "Результат стосується тестових даних." }),
    "bounded-lifecycle": Object.freeze({ title: "Обробка з лімітом повторів", reference: "Ідентифікатор запиту, ліміт повторів і кінцевий стан", input: "Версія платформи та тестове середовище", limit: "Один локальний виконавець." }),
    "human-authority": Object.freeze({ title: "Рішення людини", reference: "Визначено, хто ухвалює рішення", input: "Погоджена дія та її відповідальний", limit: "Зовнішню дію має окремо дозволити людина." }),
    "receipt-handoff": Object.freeze({ title: "Передача результату", reference: "Контрольні суми, рішення та межі перевірки", input: "Запис для перевірки та наступне рішення", limit: "Квитанція підтверджує локальний приклад." }),
  }),
});

const coreControls = Array.from(document.querySelectorAll("[data-core-stage]"));
const coreStage = document.querySelector("[data-core-stage-id]");
const coreTitle = document.querySelector("[data-core-title]");
const coreReference = document.querySelector("[data-core-reference]");
const coreInput = document.querySelector("[data-core-input]");
const coreLimit = document.querySelector("[data-core-limit]");
const coreAuthority = document.querySelector("[data-core-authority]");
const coreExternal = document.querySelector("[data-core-external]");
const coreProduction = document.querySelector("[data-core-production]");
const coreProvider = document.querySelector("[data-core-provider]");
const coreById = new Map(CORE_STAGES.map((stage) => [stage.id, stage]));
const coreLanguage = CORE_COPY[document.documentElement.lang] ? document.documentElement.lang : "en";

function renderCore(stage) {
  const copy = CORE_COPY[coreLanguage][stage.id];
  coreStage.textContent = stage.id;
  coreTitle.textContent = copy.title;
  coreReference.textContent = copy.reference;
  coreInput.textContent = copy.input;
  coreLimit.textContent = copy.limit;
  coreAuthority.textContent = "none";
  coreExternal.textContent = "false";
  coreProduction.textContent = "false";
  coreProvider.textContent = "false";
  coreControls.forEach((control) => {
    const selected = control.dataset.coreStage === stage.id;
    control.classList.toggle("is-selected", selected);
    control.setAttribute("aria-pressed", String(selected));
  });
}

renderCore(coreById.get("system-boundary"));

coreControls.forEach((control) => {
  control.disabled = false;
  control.addEventListener("click", () => {
    renderCore(coreById.get(control.dataset.coreStage));
  });
});
