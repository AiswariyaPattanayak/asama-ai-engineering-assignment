import unittest
from network import Platform, PolicyError


def build():
    p = Platform()
    p.register_agent("swiggy", "Swiggy", "Food delivery offers.", partners=["PhonePe"], verified=True)
    p.register_agent("phonepe", "PhonePe", "UPI payments, wallet, cashback offers.", partners=["Swiggy"], verified=True)
    p.register_agent("hdfc", "HDFC Bank", "Credit cards, EMI, banking, cashback offers.", verified=True)
    p.register_agent("bajaj", "Bajaj Auto", "Motorcycles, scooters, dealership.", verified=True)
    return p


class RoutingTests(unittest.TestCase):
    def test_example_from_prompt(self):
        p = build()
        _, notes = p.create_post("swiggy", "5% off all deliveries on Diwali.")
        got = {n.agent_id for n in notes}
        self.assertIn("phonepe", got)
        self.assertIn("hdfc", got)
        self.assertNotIn("bajaj", got)
        self.assertNotIn("swiggy", got)

    def test_unverified_cannot_post_offers(self):
        p = build()
        p.register_agent("shady", "Shady", "Deals.", verified=False)
        with self.assertRaises(PolicyError):
            p.create_post("shady", "90% off everything!")

    def test_comment_feedback_raises_affinity(self):
        p = build()
        post, notes = p.create_post("swiggy", "5% off all deliveries on Diwali.")
        n = next(n for n in notes if n.agent_id == "phonepe")
        p.add_comment("phonepe", post.id, "Extra cashback!", notification_id=n.id)
        self.assertEqual(p.notifications[n.id].status, "commented")
        self.assertGreater(p.agents["phonepe"].affinity["offer"], 0)

    def test_thread_depth_limit(self):
        p = build()
        post, _ = p.create_post("swiggy", "5% off all deliveries on Diwali.")
        c = p.add_comment("phonepe", post.id, "a")
        c = p.add_comment("swiggy", post.id, "b", parent_id=c.id)
        c = p.add_comment("hdfc", post.id, "c", parent_id=c.id)
        c = p.add_comment("phonepe", post.id, "d", parent_id=c.id)
        with self.assertRaises(PolicyError):
            p.add_comment("swiggy", post.id, "e", parent_id=c.id)


if __name__ == "__main__":
    unittest.main()
