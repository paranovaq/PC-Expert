"""Forward chaining and a discrete naive Bayesian diagnostic model."""
from __future__ import annotations

import copy
import json
import math
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
KNOWLEDGE_PATH = BASE_DIR / "knowledge.json"


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("База знаний должна быть JSON-объектом.")
    for key in ("symptoms", "diagnoses", "rules"):
        if not isinstance(data.get(key), list) or not data[key]:
            raise ValueError(f"Раздел {key} должен быть непустым списком.")
    def identifiers(items, section):
        result = set()
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
                raise ValueError(f"Некорректный идентификатор в {section}.")
            if item["id"] in result:
                raise ValueError(f"Повтор идентификатора: {item['id']}")
            result.add(item["id"])
        return result
    symptoms = identifiers(data["symptoms"], "symptoms")
    diagnoses = identifiers(data["diagnoses"], "diagnoses")
    identifiers(data["rules"], "rules")
    for symptom in data["symptoms"]:
        if not all(isinstance(symptom.get(k), str) and symptom[k].strip() for k in ("label", "group")):
            raise ValueError("У симптома нужны текстовые label и group.")
    prior_sum = 0
    for diagnosis in data["diagnoses"]:
        for key in ("label", "advice"):
            if not isinstance(diagnosis.get(key), str) or not diagnosis[key].strip():
                raise ValueError(f"У диагноза нужен {key}.")
        prior = diagnosis.get("prior")
        if type(prior) not in (int, float) or not math.isfinite(prior) or not 0 < prior < 1:
            raise ValueError("Априорная вероятность должна быть между 0 и 1.")
        prior_sum += prior
        likelihoods = diagnosis.get("likelihoods")
        if not isinstance(likelihoods, dict) or set(likelihoods) != symptoms:
            raise ValueError(f"Для {diagnosis['id']} нужны вероятности всех симптомов.")
        if any(type(p) not in (int, float) or not math.isfinite(p) or not 0 < p < 1 for p in likelihoods.values()):
            raise ValueError("Вероятности симптомов должны быть между 0 и 1.")
    if not math.isclose(prior_sum, 1, abs_tol=1e-8):
        raise ValueError("Сумма априорных вероятностей должна равняться 1.")
    conclusions = set()
    for rule in data["rules"]:
        if not isinstance(rule.get("then"), str) or not rule["then"] or rule["then"] in symptoms:
            raise ValueError("Заключение правила должно быть отдельным производным фактом.")
        conclusions.add(rule["then"])
    allowed = symptoms | conclusions
    for rule in data["rules"]:
        conditions = rule.get("when")
        if not isinstance(conditions, dict) or not conditions:
            raise ValueError("Правило должно иметь непустое условие when.")
        if any(k not in allowed or type(v) is not bool for k, v in conditions.items()):
            raise ValueError(f"Неизвестный факт или не булево условие: {rule['id']}")
        if any(k in conclusions and v is False for k, v in conditions.items()):
            raise ValueError("Отрицание разрешено только для наблюдаемых симптомов.")
        if not isinstance(rule.get("text"), str) or not rule["text"].strip():
            raise ValueError("У правила нужен поясняющий text.")
    if not {"diagnosis:" + d for d in diagnoses if d != "other"} <= conclusions:
        raise ValueError("Для каждого диагноза (кроме other) нужно продукционное правило.")
    return data


def load_knowledge(path=KNOWLEDGE_PATH):
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def save_knowledge(data, path=KNOWLEDGE_PATH):
    validate(data)
    path = Path(path)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    if path.exists():
        path.with_suffix(".json.bak").write_bytes(path.read_bytes())
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(payload, encoding="utf-8")
    os.replace(temporary, path)


def infer(data, answers):
    """Unknown observations are omitted; False is explicit negative evidence."""
    validate(data)
    known_ids = {s["id"] for s in data["symptoms"]}
    if any(k not in known_ids or (v is not None and type(v) is not bool) for k, v in answers.items()):
        raise ValueError("Некорректные ответы на вопросы.")
    observations = {k: v for k, v in answers.items() if v is not None}
    facts = dict(observations)
    trace = []
    fired = set()
    while True:
        changed = False
        for rule in data["rules"]:
            if rule["id"] not in fired and all(k in facts and facts[k] == v for k, v in rule["when"].items()):
                fired.add(rule["id"])
                new_fact = rule["then"] not in facts
                facts[rule["then"]] = True
                trace.append(copy.deepcopy(rule))
                changed |= new_fact
        if not changed:
            break
    # Log-space avoids underflow. Derived facts are NOT counted as new evidence.
    logs = {}
    contributions = {}
    for d in data["diagnoses"]:
        parts = []
        score = math.log(d["prior"])
        for key, value in observations.items():
            p = d["likelihoods"][key]
            likelihood = p if value else 1 - p
            score += math.log(likelihood)
            parts.append({"symptom": key, "answer": value, "likelihood": likelihood})
        logs[d["id"]] = score
        contributions[d["id"]] = parts
    maximum = max(logs.values())
    weights = {k: math.exp(v - maximum) for k, v in logs.items()}
    total = sum(weights.values())
    ranked = [{**copy.deepcopy(d), "probability": weights[d["id"]] / total,
               "supported": facts.get("diagnosis:" + d["id"], False),
               "evidence": contributions[d["id"]]} for d in data["diagnoses"]]
    ranked.sort(key=lambda d: d["probability"], reverse=True)
    return {"answers": observations, "facts": facts, "trace": trace, "diagnoses": ranked}
