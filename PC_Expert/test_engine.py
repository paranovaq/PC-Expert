import copy
import json
import tempfile
import unittest
from pathlib import Path

from engine import infer, load_knowledge, save_knowledge, validate
from generate_knowledge import build


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.data = build()

    def test_base_contains_thirty_rules(self):
        validate(self.data)
        self.assertEqual(len(self.data["rules"]),30)

    def test_forward_chain_not_dependent_on_rule_order(self):
        self.data["rules"].reverse()
        result = infer(self.data,{"ram_test_bad":True})
        self.assertTrue(result["facts"]["memory_problem"])
        self.assertTrue(result["facts"]["diagnosis:ram"])
        self.assertEqual(len(result["trace"]),2)
        self.assertEqual(result["diagnoses"][0]["id"],"ram")

    def test_unknown_is_not_negative(self):
        unknown = infer(self.data,{"power_dead":True,"socket_ok":None})
        negative = infer(self.data,{"power_dead":True,"socket_ok":False})
        self.assertNotIn("diagnosis:external_power",unknown["facts"])
        self.assertTrue(negative["facts"]["diagnosis:external_power"])
        self.assertNotEqual(unknown["diagnoses"][0]["probability"],negative["diagnoses"][0]["probability"])

    def test_no_evidence_returns_priors(self):
        result = infer(self.data,{})
        for d in result["diagnoses"]:
            self.assertAlmostEqual(d["probability"],d["prior"])
        self.assertFalse(result["trace"])

    def test_bayes_matches_independent_manual_product(self):
        answers = {"cpu_hot":True,"gpu_hot":False,"load_crash":True}
        result = infer(self.data,answers)
        products = {d["id"]:d["prior"]*d["likelihoods"]["cpu_hot"]*(1-d["likelihoods"]["gpu_hot"])*d["likelihoods"]["load_crash"] for d in self.data["diagnoses"]}
        for d in result["diagnoses"]:
            self.assertAlmostEqual(d["probability"],products[d["id"]]/sum(products.values()))

    def test_cpu_overheat_scenario(self):
        result = infer(self.data,{"cpu_hot":True,"gpu_hot":False,"fan_loud":True,"load_crash":True,"power_cuts":True,"cpu_fan_stopped":False,"dust":False})
        self.assertEqual(result["diagnoses"][0]["id"],"cpu_overheat")
        self.assertTrue(result["diagnoses"][0]["supported"])

    def test_negative_answers_normalize(self):
        result = infer(self.data,{s["id"]:False for s in self.data["symptoms"]})
        self.assertAlmostEqual(sum(d["probability"] for d in result["diagnoses"]),1)
        self.assertTrue(all(0 <= d["probability"] <= 1 for d in result["diagnoses"]))

    def test_cycles_terminate(self):
        self.data["rules"].append({"id":"cycle","when":{"diagnosis:ram":True},"then":"memory_problem","text":"Цикл"})
        self.assertEqual(len(infer(self.data,{"ram_test_bad":True})["trace"]),3)

    def test_invalid_models_rejected(self):
        mutations = [lambda d:d["rules"][0]["when"].update(typo=True),
                     lambda d:d["diagnoses"][0].update(prior=.9),
                     lambda d:d["diagnoses"][0]["likelihoods"].update(cpu_hot=1),
                     lambda d:d["rules"][0]["when"].update(memory_problem=False)]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                data = copy.deepcopy(self.data)
                mutation(data)
                with self.assertRaises(ValueError):
                    validate(data)

    def test_save_reload_and_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"kb.json"
            save_knowledge(self.data,path)
            edited = copy.deepcopy(self.data)
            edited["rules"][0]["text"] = "Изменённое пояснение"
            save_knowledge(edited,path)
            self.assertEqual(load_knowledge(path),edited)
            self.assertEqual(json.loads(path.with_suffix(".json.bak").read_text(encoding="utf-8")),self.data)


if __name__ == "__main__":
    unittest.main()
