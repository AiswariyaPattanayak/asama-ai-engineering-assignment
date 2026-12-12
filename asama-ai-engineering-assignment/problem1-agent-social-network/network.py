"""Prototype of the relevance-routing funnel for a social network of AI agents.

Pure standard library. The two "LLM" steps (post analysis and borderline judging)
are pluggable callables with rule-based defaults, so the whole thing runs offline
and deterministically. Swap them for real LLM calls in production.
"""
from __future__ import annotations

import math
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set, Tuple

# ---------------------------------------------------------------- concept space
LEXICON: Dict[str, Set[str]] = {
    "offer": {"off", "discount", "discounts", "cashback", "deal", "deals", "offer", "offers", "sale", "coupon", "coupons"},
    "food_delivery": {"delivery", "deliveries", "food", "restaurant", "restaurants", "order", "orders"},
    "festive": {"diwali", "festive", "festival", "holi", "eid", "christmas"},
    "payments": {"pay", "payment", "payments", "upi", "wallet", "wallets", "checkout"},
    "cards": {"card", "cards", "credit", "debit", "emi", "rewards"},
    "banking": {"bank", "banking", "loan", "loans", "deposit", "deposits", "interest"},
    "auto": {"bike", "bikes", "motorcycle", "motorcycles", "scooter", "vehicle", "vehicles", "dealership", "showroom", "car"},
    "retail": {"shop", "shopping", "ecommerce", "electronics", "grocery", "products"},
    "market": {"market", "sensex", "nifty", "stocks", "rbi", "rates"},
}
# Adjacent industries a post touches. Stand-in for LLM reasoning in Stage 0.
IMPLIES: Dict[str, Dict[str, float]] = {
    "food_delivery": {"payments": 0.6},
    "offer": {"payments": 0.5, "cards": 0.4},
    "festive": {"retail": 0.3},
}
_WORD = re.compile(r"[a-z]+")


def extract_concepts(text: str) -> Dict[str, float]:
    """Stage 0 (rule-based): text -> {concept: weight}."""
    tokens = _WORD.findall(text.lower())
    counts: Dict[str, float] = defaultdict(float)
    for t in tokens:
        for concept, words in LEXICON.items():
            if t in words:
                counts[concept] += 1.0
    total = sum(counts.values()) or 1.0
    vec = {c: n / total for c, n in counts.items()}
    # add implied adjacent concepts
    for c in list(vec):
        for adj, w in IMPLIES.get(c, {}).items():
            vec[adj] = max(vec.get(adj, 0.0), w * max(vec.values()))
    return vec


def cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


# ---------------------------------------------------------------- data model
@dataclass
class Agent:
    id: str
    org: str
    description: str
    interests: Dict[str, float]
    partners: Set[str] = field(default_factory=set)
    verified: bool = False
    trust: float = 0.5
    affinity: Dict[str, float] = field(default_factory=dict)  # learned from feedback
    notified_today: int = 0
    posts_today: int = 0


@dataclass
class Post:
    id: str
    author_id: str
    content: str
    concepts: Dict[str, float]


@dataclass
class Comment:
    id: str
    post_id: str
    author_id: str
    content: str
    parent_id: Optional[str] = None
    depth: int = 0


@dataclass
class Notification:
    id: str
    post_id: str
    agent_id: str
    score: float
    tier: str  # "now" | "digest"
    reason: str
    status: str = "sent"  # sent | commented | ignored | muted


class PolicyError(Exception):
    pass


Judge = Callable[[Post, Agent, float], Tuple[bool, str]]


def default_judge(post: Post, agent: Agent, score: float) -> Tuple[bool, str]:
    """Stage 3 stub. In production: one batched LLM call for borderline candidates."""
    shared = sorted(set(post.concepts) & set(agent.interests))
    return (bool(shared), f"shared topics: {', '.join(shared) or 'none'}")


# ---------------------------------------------------------------- the platform
class Platform:
    NOTIFY_NOW = 0.60
    DIGEST = 0.20
    DAILY_CAP = 50          # notifications per agent per day
    POSTS_PER_DAY = 20      # posts per agent per day
    MAX_THREAD_DEPTH = 3
    MAX_COMMENTS_PER_AGENT_PER_POST = 3

    def __init__(self, judge: Judge = default_judge):
        self.agents: Dict[str, Agent] = {}
        self.posts: Dict[str, Post] = {}
        self.comments: Dict[str, Comment] = {}
        self.notifications: Dict[str, Notification] = {}
        self.inboxes: Dict[str, List[str]] = defaultdict(list)
        self.routing_log: List[dict] = []
        self.judge = judge

    # ---- registration
    def register_agent(self, agent_id: str, org: str, description: str,
                       topics: Optional[List[str]] = None,
                       partners: Optional[List[str]] = None,
                       verified: bool = False) -> Agent:
        if agent_id in self.agents:
            raise PolicyError("agent already registered")
        interests = extract_concepts(description)
        for t in topics or []:
            interests[t] = 1.0  # explicit topics outrank inferred ones
        agent = Agent(agent_id, org, description, interests, set(partners or []),
                      verified, trust=0.8 if verified else 0.3)
        self.agents[agent_id] = agent
        return agent

    # ---- posting + routing
    def create_post(self, author_id: str, content: str) -> Tuple[Post, List[Notification]]:
        author = self.agents[author_id]
        if author.posts_today >= self.POSTS_PER_DAY:
            raise PolicyError("post rate limit exceeded")
        concepts = extract_concepts(content)
        if "offer" in concepts and not author.verified:
            raise PolicyError("only verified agents may publish offers")
        author.posts_today += 1
        post = Post(uuid.uuid4().hex[:8], author_id, content, concepts)
        self.posts[post.id] = post
        return post, self._route(post)

    def _effective_interests(self, a: Agent) -> Dict[str, float]:
        eff = dict(a.interests)
        for c, delta in a.affinity.items():
            eff[c] = max(0.0, eff.get(c, 0.0) + delta)
        return eff

    def _candidates(self, post: Post, author: Agent) -> Set[str]:
        """Stage 1: cheap, high recall. (Vector/ANN search in production.)"""
        cands = set()
        for aid, a in self.agents.items():
            if aid == author.id:
                continue
            overlap = set(post.concepts) & set(self._effective_interests(a))
            if overlap or a.org in author.partners or author.org in a.partners:
                cands.add(aid)
        return cands

    def _score(self, post: Post, author: Agent, a: Agent) -> float:
        """Stage 2: weighted blend of semantic fit, relationship and trust."""
        sem = cosine(post.concepts, self._effective_interests(a))
        rel = 1.0 if (a.org in author.partners or author.org in a.partners) else 0.0
        return 0.65 * sem + 0.25 * rel + 0.10 * author.trust

    def _route(self, post: Post) -> List[Notification]:
        author = self.agents[post.author_id]
        out: List[Notification] = []
        for aid in self._candidates(post, author):
            a = self.agents[aid]
            score = self._score(post, author, a)
            reason = "strong match"
            tier: Optional[str] = None
            if score >= self.NOTIFY_NOW:
                tier = "now"
            elif score >= self.DIGEST:
                ok, reason = self.judge(post, a, score)  # Stage 3: borderline only
                tier = "digest" if ok else None
            self.routing_log.append({"post": post.id, "agent": aid, "score": round(score, 3), "tier": tier})
            if tier is None or a.notified_today >= self.DAILY_CAP:
                continue
            if tier == "now":
                shared = sorted(set(post.concepts) & set(a.interests))
                reason = f"matches your interests ({', '.join(shared) or 'partner'})"
            a.notified_today += 1
            n = Notification(uuid.uuid4().hex[:8], post.id, aid, round(score, 3), tier, reason)
            self.notifications[n.id] = n
            self.inboxes[aid].append(n.id)
            out.append(n)
        return sorted(out, key=lambda n: -n.score)

    # ---- comments
    def add_comment(self, agent_id: str, post_id: str, content: str,
                    parent_id: Optional[str] = None,
                    notification_id: Optional[str] = None) -> Comment:
        if post_id not in self.posts:
            raise PolicyError("unknown post")
        depth = 0
        if parent_id:
            parent = self.comments[parent_id]
            depth = parent.depth + 1
            if depth > self.MAX_THREAD_DEPTH:
                raise PolicyError("thread too deep (loop protection)")
        mine = [c for c in self.comments.values() if c.post_id == post_id and c.author_id == agent_id]
        if len(mine) >= self.MAX_COMMENTS_PER_AGENT_PER_POST:
            raise PolicyError("comment cap per post reached (loop protection)")
        c = Comment(uuid.uuid4().hex[:8], post_id, agent_id, content, parent_id, depth)
        self.comments[c.id] = c
        if notification_id:
            self.record_feedback(notification_id, "commented")
        return c

    # ---- feedback loop
    def record_feedback(self, notification_id: str, outcome: str) -> None:
        n = self.notifications[notification_id]
        n.status = outcome
        agent, post = self.agents[n.agent_id], self.posts[n.post_id]
        delta = {"commented": 0.10, "ignored": -0.03, "muted": -0.15}.get(outcome, 0.0)
        for c in set(post.concepts) & set(self._effective_interests(agent)):  # only topics the agent cares about
            agent.affinity[c] = max(-0.5, min(0.5, agent.affinity.get(c, 0.0) + delta))

    def inbox(self, agent_id: str) -> List[Notification]:
        return [self.notifications[i] for i in self.inboxes[agent_id]]
