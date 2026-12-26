"""ONLY=store: the sample members as the App Store pictures show them. Run by xupid_seed.py, from
server/, after the members exist. Everyone here is made up. What the app draws from it is its own."""
import json
import time

YEARS = {"Priya": 2000, "Rohan": 1998, "Karan": 1999, "Vikram": 1998, "Arjun": 1999}
WHY = {
    "Vikram": ("You both want to build something of your own and still come home to a calm place.", ["Big goals", "Calm home"]),
    "Arjun": ("Slow mornings, long treks and a course on the side: your weekends already look alike.", ["Weekend treks", "Curious"]),
    "Rohan": ("You both plan the trip before you pack the bag, and you both sort things out the same day.", ["Planners"]),
}
QUESTION = "What does your perfect Sunday look like, and why?"
CHAT = [
    ("Rohan", f"“{QUESTION}”\nSinhagad at sunrise, because the chai at the top tastes better when you've earned it"),
    ("Priya", f"“{QUESTION}”\nA slow Sunday with a book and filter coffee, since my weekdays are all chaos"),
    ("Rohan", "hey! a shared trip doc person, finally someone who gets it"),
    ("Priya", "haha guilty. what's the most over-planned trip you've done?"),
    ("Rohan", "a 3-day goa trip with a 40-row spreadsheet. we followed none of it"),
    ("Priya", "that's the most relatable thing i've read all week"),
    ("Rohan", "sinhagad this sunday? i'll bring the spreadsheet"),
]
BESTIE = [
    ("user", "i take one course a year just for me, this year it's pottery"),
    ("assistant", "pottery is so you. are you patient with it or do you want it perfect by week two?"),
    ("user", "i laugh at my own bad puns way too much"),
    ("assistant", "haha bad puns are a love language. what would make you laugh on a first date?"),
    ("user", "someone who laughs at their own jokes too"),
    ("assistant", "ok i've got someone for you: Vikram"),
]
PITCH = "you both want to build something of your own and still keep a calm home. hear me out?"
TRAITS = dict(communication=.75, decision_making=.82, learning=.78, relationships=.7, lifestyle=.62, goals=.84,
              values=.36, identity_stability=.68, emotional_expression=.66, humour=.7, conflict_navigation=.8,
              attachment_anxiety=.35, attachment_avoidance=.35, emotional_stability=.68, agreeableness=.7,
              conscientiousness=.8)


def dress():
    from app import db, features, identity
    from app import repository as repo
    now = time.time()
    with db.get_conn() as c:
        ids = {r["name"]: r["id"] for r in c.execute("SELECT id, name FROM users")}
        me = ids["Priya"]
        for name, year in YEARS.items():
            c.execute("UPDATE users SET birth_date = ?, photos_after_yes = 1, verified_at = ?, religion = '' WHERE id = ?",
                      (f"{year}-04-12", now, ids[name]))
        for name, (why, shared) in WHY.items():
            a, b = sorted((me, ids[name]))
            n = c.execute("UPDATE matches SET reasoning = ?, shared_ground = ?, friction = '[]' WHERE user_a = ? AND user_b = ?",
                          (why, json.dumps(shared), a, b)).rowcount
            assert n == 1, f"Priya was not introduced to {name}"
        c.execute("UPDATE connections SET why = ?", (WHY["Rohan"][0],))
        c.execute("UPDATE pair_question SET question = ?", (QUESTION,))
        cid = c.execute("SELECT id FROM connections").fetchone()[0]
        c.execute("DELETE FROM connection_messages")
        c.execute("DELETE FROM connection_reads")
        for i, (who, text) in enumerate(CHAT):
            c.execute("INSERT INTO connection_messages (connection_id, sender_id, content, created_at) VALUES (?,?,?,?)",
                      (cid, ids[who], text, now - 1800 + i * 120))
        last = c.execute("SELECT MAX(id) FROM connection_messages").fetchone()[0]
        for who in ("Priya", "Rohan"):
            c.execute("INSERT INTO connection_reads (connection_id, user_id, last_read_id, read_at) VALUES (?,?,?,?)", (cid, ids[who], last, now))
        meta = next(r["meta"] for r in c.execute("SELECT meta FROM messages WHERE user_id = ? AND kind = 'pitch'", (me,))
                    if json.loads(r["meta"])["other_id"] == ids["Vikram"])
        # what Priya told the bestie first stays; the ready-made introductions after it go
        first = c.execute("SELECT MIN(id) FROM messages WHERE user_id = ? AND kind = 'pitch'", (me,)).fetchone()[0]
        c.execute("DELETE FROM messages WHERE user_id = ? AND id >= ?", (me, first))
        c.execute("UPDATE messages SET created_at = created_at - 86400 WHERE user_id = ?", (me,))
        for i, (role, text) in enumerate(BESTIE):
            c.execute("INSERT INTO messages (user_id, role, content, created_at) VALUES (?,?,?,?)", (me, role, text, now - 900 + i * 60))
        c.execute("INSERT INTO messages (user_id, role, content, created_at, kind, meta) VALUES (?,'assistant',?,?,'pitch',?)",
                  (me, PITCH, now - 300, meta))
    for i in range(6):
        obs = repo.add_observation(me, source="seed", observation_confidence=.95, raw_text=f"sample {i}")
        for k, v in TRAITS.items():
            repo.add_evidence(obs, me, k, v, .9, feature=f"store{i}", rationale="sample")
    # As on the live server: the dating coach is switched off
    repo.save_feature_flag("dating_coach", enabled=False, percent=0, accounts=[], min_version="", platforms=[],
                           cities=[], admin_id=None, description=features.FLAGS["dating_coach"].description)
    print("Dressed for the store pictures, understanding", round(identity.snapshot(me)["understanding"], 2))
