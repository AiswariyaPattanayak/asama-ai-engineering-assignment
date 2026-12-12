import unittest

from hwassist import fixtures, parsers
from hwassist.agent import Assistant
from hwassist.llm import KeywordLLM
from hwassist.runner import COMMANDS, SystemRunner
from hwassist.tools import Toolbox


class ParserTests(unittest.TestCase):
    def test_lscpu(self):
        d = parsers.parse_lscpu(fixtures.LSCPU)
        self.assertEqual((d["physical_cores"], d["logical_cpus"]), (4, 8))

    def test_free(self):
        self.assertEqual(parsers.parse_free(fixtures.FREE)["total_bytes"], 17179869184)

    def test_lsblk_nvme_vs_hdd(self):
        disks = {x["name"]: x for x in parsers.parse_lsblk(fixtures.LSBLK)}
        self.assertTrue(disks["nvme0n1"]["is_nvme"])
        self.assertEqual(disks["sda"]["kind"], "HDD")
        self.assertEqual(len(disks), 2)  # partitions excluded

    def test_gpus(self):
        names = [g["model"] for g in parsers.parse_lspci_gpus(fixtures.LSPCI)]
        self.assertEqual(len(names), 2)
        self.assertTrue(any("RTX 3050" in n for n in names))

    def test_dmidecode(self):
        d = parsers.parse_dmidecode_memory(fixtures.DMIDECODE_MEM)
        self.assertEqual((d["slots_total"], d["slots_used"], d["installed_gb"], d["max_capacity_gb"]), (2, 1, 16, 64))
        self.assertNotIn("1234ABCD", str(d))  # serial numbers never leave the parser

    def test_garbage_raises(self):
        with self.assertRaises(ValueError):
            parsers.parse_free("nonsense")


class ToolTests(unittest.TestCase):
    def test_ram_upgrade_matches_prompt_example(self):
        r = Toolbox(fixtures.mock_runner()).call("get_ram_upgrade_options")["data"]
        self.assertEqual((r["slots_free"], r["max_stick_gb"], r["can_add"]), (1, 32, True))

    def test_unknown_tool_rejected(self):
        self.assertEqual(Toolbox(fixtures.mock_runner()).call("rm_rf")["error"], "unknown_tool")

    def test_runner_allowlist_only(self):
        with self.assertRaises(ValueError):
            SystemRunner().run("rm -rf /")
        self.assertTrue(all(isinstance(v[0], list) for v in COMMANDS.values()))

    def test_permission_denied_is_reported_not_guessed(self):
        box = Toolbox(fixtures.mock_runner(errors={"dmidecode_memory": "permission_denied"}))
        r = box.call("get_ram_upgrade_options")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "permission_denied")
        self.assertIn("root", r["hint"])

    def test_missing_tool(self):
        box = Toolbox(fixtures.mock_runner(errors={"lspci": "not_installed"}))
        self.assertEqual(box.call("get_gpu")["error"], "not_installed")


class EndToEndTests(unittest.TestCase):
    def bot(self, **kw):
        return Assistant(KeywordLLM(), Toolbox(fixtures.mock_runner(**kw)))

    def test_ram_upgrade_answer(self):
        a = self.bot().ask("Can I add more RAM, and how much?")
        self.assertIn("16 GB in 1 of 2 slots", a)
        self.assertIn("64 GB", a)
        self.assertIn("32 GB", a)

    def test_nvme_question(self):
        self.assertIn("NVMe SSD", self.bot().ask("Is my SSD NVMe?"))

    def test_followup_gpu(self):
        b = self.bot()
        b.ask("How much RAM do I have?")
        self.assertIn("RTX 3050", b.ask("and what about the GPU?"))

    def test_says_dont_know_without_root(self):
        a = self.bot(errors={"dmidecode_memory": "permission_denied"}).ask("Can I upgrade my RAM?")
        self.assertIn("couldn't determine", a)
        self.assertNotIn("32 GB", a)

    def test_off_topic_is_not_hallucinated(self):
        self.assertIn("don't know", self.bot().ask("What's the battery cycle count?"))


if __name__ == "__main__":
    unittest.main()
