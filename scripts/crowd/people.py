"""The made-up crowd and the equal-length app descriptions. No real person is in here.
The mix (who uses what, who dislikes AI) is an assumption, not a survey."""
import json
import os
import random
from pathlib import Path

# Five descriptions of the same length, kept out of this public repo: the CROWD_APPS secret, or crowd_apps.json here.
APPS = json.loads(os.environ.get("CROWD_APPS") or Path(__file__).parents[2].joinpath("crowd_apps.json").read_text())

FIRST_F = "Aditi Ananya Isha Kavya Mrunal Neha Pooja Rutuja Sakshi Shreya Tanvi Vaishnavi Zoya Riya Sneha Aishwarya Gauri Simran Anjali Megha Fatima Priyanka Nikita Radhika Sayali".split()
FIRST_M = "Aarav Aditya Akash Arjun Chinmay Dev Faizan Harsh Ishaan Karan Kunal Manav Nikhil Omkar Pranav Rahul Rohit Sahil Sameer Siddharth Tejas Varun Vedant Yash Zaid".split()
LAST = "Kulkarni Deshmukh Joshi Patil Shinde Jadhav Pawar Kale Bhosale Gokhale Shaikh Khan Pathan Nair Iyer Reddy Sharma Gupta Singh Mehta Shah Fernandes DSouza Kamble Gaikwad".split()
AREAS = "Kothrud,Viman Nagar,Baner,Hinjewadi,Wakad,Kharadi,Hadapsar,Koregaon Park,Aundh,Katraj,Pimpri,Camp,FC Road,Sinhagad Road,Magarpatta".split(",")
STUDY = ["engineering student", "commerce student", "design student", "law student", "medical student", "arts student"]
WORK = ["software developer", "customer support associate", "nurse", "bank officer", "marketing executive", "barista", "teacher", "graphic designer", "sales executive", "civil engineer", "freelance video editor", "HR associate"]
GOALS = [("a serious relationship", 34), ("marriage in a few years", 14), ("something casual", 18), ("to see what happens", 24), ("new friends first", 10)]
NOW = [("uses Tinder", 24), ("uses Bumble", 20), ("uses Hinge", 18), ("uses Aisle", 8), ("uses no dating app and never has", 14), ("deleted dating apps last year", 16)]
MOOD = [("is happy with it", 30), ("finds it okay", 40), ("is tired of it", 30)]
AI = [("likes trying AI apps", 32), ("has no strong view on AI", 38), ("does not trust AI with private feelings", 30)]
CARE = ["seeing many people to choose from", "photos before anything else", "privacy and not being seen by relatives or colleagues", "safety and verified people", "deep conversation", "a similar background and faith", "saving time", "not paying anything", "fun and banter", "what their friends use"]


def pick(rng, table):
    return rng.choices([t for t, _ in table], [w for _, w in table])[0]


def people(n, seed=27):
    rng, out, used = random.Random(seed), [], set()
    while len(out) < n:
        g = ("woman", "man")[len(out) % 2]
        name = f"{rng.choice(FIRST_F if g == 'woman' else FIRST_M)} {rng.choice(LAST)}"
        if name in used:
            continue
        used.add(name)
        age = rng.randint(18, 29)
        wants = rng.choices([{"woman": "men", "man": "women"}[g], {"woman": "women", "man": "men"}[g], "men and women"], [88, 6, 6])[0]
        job = rng.choice(STUDY if age < 22 else WORK)
        an = "an" if job[0] in "aeiou" else "a"
        now = pick(rng, NOW)
        mood = f" and {pick(rng, MOOD)}" if now.startswith("uses ") and "no dating" not in now else ""
        cares = rng.sample(CARE, 2)
        out.append({"name": name, "age": age, "gender": g, "job": job, "now": now, "ai": pick(rng, AI), "goal": pick(rng, GOALS),
                    "text": (f"{name} is a single {age}-year-old {g} in {rng.choice(AREAS)}, Pune, {an} {job} interested in {wants}. "
                             f"{name} wants {{goal}}, {now}{mood}, {{ai}}, and cares most about {cares[0]} and {cares[1]}.")})
        p = out[-1]
        p["text"] = p["text"].format(goal=p["goal"], ai=p["ai"])
    return out


def seed_doc(crowd):
    apps = "\n\n".join(APPS.values())
    return ("# Dating apps young people in Pune can choose from\n\n" + apps +
            "\n\n# Single people in Pune who are talking about which dating app to use\n\n" + "\n\n".join(p["text"] for p in crowd) + "\n")
