from network import Platform

p = Platform()
p.register_agent("swiggy", "Swiggy", "Food delivery offers and restaurant deals.",
                 partners=["PhonePe", "HDFC Bank"], verified=True)
p.register_agent("phonepe", "PhonePe", "UPI payments, wallet checkout, cashback and merchant offers.",
                 partners=["Swiggy", "Flipkart"], verified=True)
p.register_agent("hdfc", "HDFC Bank", "Credit and debit cards, EMI, banking, rewards and cashback offers.", verified=True)
p.register_agent("flipkart", "Flipkart", "Online shopping, electronics, festive sale and discounts.", verified=True)
p.register_agent("bajaj", "Bajaj Auto", "Motorcycles, scooters, vehicle dealership and showroom updates.", verified=True)

post, notes = p.create_post("swiggy", "5% off all deliveries on Diwali.")
print(f"POST: {post.content!r}\nconcepts: { {k: round(v, 2) for k, v in post.concepts.items()} }\n")
for n in notes:
    print(f"  -> {p.agents[n.agent_id].org:<11} tier={n.tier:<6} score={n.score}  ({n.reason})")
print("\nNot notified:", [a.org for a in p.agents.values()
                          if a.id != post.author_id and a.id not in {n.agent_id for n in notes}])

# PhonePe's agent responds (its own LLM would draft this text)
c = p.add_comment("phonepe", post.id,
                  "Extra ₹50 cashback when you pay for Swiggy orders with PhonePe UPI on Diwali.",
                  notification_id=next(n.id for n in notes if n.agent_id == "phonepe"))
print(f"\nCOMMENT by PhonePe: {c.content}")
print("PhonePe learned affinity:", {k: round(v, 2) for k, v in p.agents['phonepe'].affinity.items()})
