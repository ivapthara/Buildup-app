import os, re, json, base64, sqlite3, hashlib, secrets, time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import streamlit as st
import google.generativeai as genai

MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
TZ = ZoneInfo("Asia/Kolkata")
DB = "buildup.db"
Path("docs").mkdir(exist_ok=True)
st.set_page_config(page_title="BUILD UP", page_icon="🐰", layout="centered")

st.markdown("""<style>
.stApp{background:linear-gradient(135deg,#e6eefc,#efe7fb 50%,#eceff4)}
section[data-testid=stSidebar]{background:#e3dcf7}
.stButton>button{background:#7c5cbf;color:white;border-radius:14px;border:0}
.orbit{position:relative;width:360px;height:380px;margin:10px auto}
.pic{position:absolute;left:70px;top:45px;width:220px}
.pic img{width:100%}
.board{position:absolute;top:57%;left:12%;width:76%;height:26%;display:flex;
align-items:center;justify-content:center;text-align:center;font-weight:700;
color:#5b3fa0;font-size:15px;line-height:1.2}
.ring{position:absolute;inset:0;animation:spin 16s linear infinite}
.ring span{position:absolute;top:50%;left:50%;font-size:26px;margin:-14px;
transform:rotate(calc(var(--i)*36deg)) translateX(160px)}
@keyframes spin{to{transform:rotate(360deg)}}
</style>""", unsafe_allow_html=True)

# ---------- database ----------
def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c
with db() as c:
    c.execute("CREATE TABLE IF NOT EXISTS users(agent_id TEXT PRIMARY KEY,name TEXT,"
              "email TEXT UNIQUE,salt TEXT,pw TEXT,perms TEXT,sos TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY AUTOINCREMENT,"
              "agent_id TEXT,kind TEXT,title TEXT,body TEXT,created TEXT)")

def hp(pw, salt): return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200000).hex()
def add_item(kind, title, body):
    with db() as c:
        c.execute("INSERT INTO items(agent_id,kind,title,body,created) VALUES(?,?,?,?,?)",
                  (st.session_state.u["agent_id"], kind, title, body,
                   datetime.now(TZ).strftime("%Y-%m-%d %H:%M")))
def get_items(kind):
    with db() as c:
        return c.execute("SELECT * FROM items WHERE agent_id=? AND kind=? ORDER BY id DESC",
                         (st.session_state.u["agent_id"], kind)).fetchall()

# ---------- permissions ----------
PERMS = {"notifications": "Alerts & reminders", "diary": "Save diary, projects & chats",
         "documents": "Store my documents", "location": "Share location in SOS",
         "camera": "Use camera / photos (Photo Studio)", "voice": "Voice input"}
def allowed(p): return json.loads(st.session_state.u["perms"]).get(p, False)
def need(p):
    if not allowed(p):
        st.warning(f"Permission needed: **{PERMS[p]}**. Turn it on in Settings.")
        return False
    return True

# ---------- AI (Gemini) ----------
def ask(system, user, history=None, image=None, mime="image/png"):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        try: key = st.secrets["GEMINI_API_KEY"]
        except Exception: pass
    if not key: return "⚠️ Set GEMINI_API_KEY first."
    try:
        genai.configure(api_key=key)
        model = genai.GenerativeModel(MODEL, system_instruction=system)
        msgs = [{"role": "model" if m["role"] == "assistant" else "user",
                 "parts": [m["content"]]} for m in (history or [])]
        parts = [user]
        if image:
            parts = [{"mime_type": mime, "data": image}, user]
        msgs.append({"role": "user", "parts": parts})
        r = model.generate_content(msgs, generation_config={"max_output_tokens": 1800})
        return r.text
    except Exception as e:
        return f"⚠️ AI error: {e}"

BASE = ("You are BUILD UP, a friendly, warm AI assistant for students and job seekers in India. "
        "Give practical, step-by-step, honest answers. Never invent exact cutoffs, dates or fees; "
        "say they must be verified on the official site. Reply in the user's language.")

# ---------- hero ----------
def greeting(name):
    h = datetime.now(TZ).hour
    p = "Morning" if 5 <= h < 12 else "Afternoon" if 12 <= h < 17 else "Evening" if h < 21 else "Night"
    return f"Lucky {p},<br>{name}! 🐰"
def hero(text):
    f = Path("assets/rabbit.png")
    b64 = base64.b64encode(f.read_bytes()).decode() if f.exists() else ""
    rabbits = "".join(f'<span style="--i:{i}">🐰</span>' for i in range(10))
    st.markdown(f'<div class="orbit"><div class="ring">{rabbits}</div><div class="pic">'
                f'<img src="data:image/png;base64,{b64}"/><div class="board">{text}</div></div></div>',
                unsafe_allow_html=True)

# ---------- auth ----------
def auth():
    hero("BUILD UP<br>AI Agent")
    t1, t2 = st.tabs(["Login", "Create Agent ID"])
    with t1:
        e = st.text_input("Email", key="le"); p = st.text_input("Password", type="password", key="lp")
        if st.button("Login"):
            with db() as c: u = c.execute("SELECT * FROM users WHERE email=?", (e.lower(),)).fetchone()
            if u and secrets.compare_digest(u["pw"], hp(p, u["salt"])):
                st.session_state.u = dict(u); st.rerun()
            else: st.error("Wrong email or password")
    with t2:
        n = st.text_input("Your name"); e = st.text_input("Email", key="se")
        p = st.text_input("Password (min 8 chars)", type="password", key="sp")
        st.markdown("**Allow BUILD UP to use these features:**")
        ch = {k: st.checkbox(v, value=False, key="p_" + k) for k, v in PERMS.items()}
        ok = st.checkbox("I agree to apply the selected features to my account")
        if st.button("Create my Agent ID"):
            if not (n and re.match(r"[^@]+@[^@]+\.[^@]+", e) and len(p) >= 8 and ok):
                st.error("Fill name, valid email, 8+ char password and agree.")
            else:
                aid, salt = "BU-" + secrets.token_hex(3).upper(), secrets.token_hex(8)
                try:
                    with db() as c:
                        c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?)",
                                  (aid, n, e.lower(), salt, hp(p, salt), json.dumps(ch), ""))
                    st.success(f"Agent ID created: **{aid}**. Now login.")
                except sqlite3.IntegrityError: st.error("Email already registered")

if "u" not in st.session_state:
    auth(); st.stop()
U = st.session_state.u

# ---------- generic AI tools from your notes ----------
TOOLS = {
 "Eligibility Test": (BASE + " Run a skill eligibility test: ask 5 questions about the user's skill, "
   "score the answers, give a progress report and a learning plan.", "Tell me your skill (e.g. Python, Tamil typing, Excel)"),
 "Education Guide": (BASE + " Give inch-by-inch guidance for after 10th, 12th, UG, PG, PhD: courses, "
   "start-up/business ideas, internships, top & affordable colleges, eligibility, cutoff trend (verify officially).",
   "Your level + interest (e.g. After 12th, Engineering)"),
 "Entrance Exam Coach": (BASE + " Create a daily + weekly plan, mock test, mind map in text, roadmap, "
   "formula/notes sheet, weightage-wise important questions, and explain topics simply.", "Exam + topic (e.g. NEET Biology)"),
 "Scholarships": (BASE + " Suggest government, private and abroad scholarships, free merit seats, "
   "exam-based eligibility and start-up/business funding ideas. Tell user to verify on official portals.", "Your marks, income, course, state"),
 "Job & Skill Match": (BASE + " Do skill analysis, match to jobs/internships/part-time work, show "
   "eligibility and a dream-job roadmap with skills to learn.", "Your skills, studies, dream job"),
 "My World Studio": (BASE + " Help build the user's own website, app, 2D/3D game, anime story, "
   "original poem, story or song. Give complete working code or full text.", "What do you want to create?"),
 "Food & Fashion": (BASE + " Budget-friendly daily meal plan with protein focus and outfit/style ideas "
   "for the occasion.", "Budget, food preference, occasion"),
 "Mentor": (BASE + " Act as a career mentor: dream-job reality check, roadmap, daily learning table, "
   "application tips.", "Your dream job and current level"),
}

# ---------- sidebar ----------
PAGES = ["Home Chat", *TOOLS, "Resume Generator", "Photo Studio", "Soul Healer", "Project Manager",
         "Document Manager", "Diary", "Alerts", "Study Mode", "My Map", "SOS Safety",
         "Complaint & Appreciation", "Settings"]
page = st.sidebar.radio("BUILD UP features", PAGES)
st.sidebar.caption(f"Agent ID: {U['agent_id']}")
if st.sidebar.button("Logout"): del st.session_state.u; st.rerun()

hero(greeting(U["name"]))
st.header(page)

def chat_page(system, key):
    h = st.session_state.setdefault(key, [])
    for m in h: st.chat_message(m["role"]).write(m["content"])
    q = st.chat_input("Type here...")
    if q:
        st.chat_message("user").write(q)
        a = ask(system, q, h); st.chat_message("assistant").write(a)
        h += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]

if page == "Home Chat":
    chat_page(BASE + f" The user's name is {U['name']}.", "h_home")

elif page in TOOLS:
    sys_p, hint = TOOLS[page]
    q = st.text_area(hint, height=120)
    if st.button("Go") and q:
        with st.spinner("Thinking..."):
            out = ask(sys_p, q)
        st.markdown(out); st.download_button("Download", out, f"{page}.txt")

elif page == "Resume Generator":
    quals = st.text_area("Qualification & certificates"); skills = st.text_area("Skills")
    job = st.text_input("Target job")
    projs = "\n".join(f"{p['title']}: {p['body']}" for p in get_items("project"))
    st.caption("Saved projects are added automatically:\n\n" + (projs or "none yet"))
    if st.button("Generate resume"):
        out = ask(BASE + " Write an ATS-friendly one-page resume in markdown.",
                  f"Name:{U['name']}\nEmail:{U['email']}\nQual:{quals}\nSkills:{skills}\nJob:{job}\nProjects:{projs}")
        st.markdown(out); st.download_button("Download", out, "resume.md")

elif page == "Photo Studio":
    if need("camera"):
        img = st.camera_input("Take a photo") or st.file_uploader("...or upload", type=["png", "jpg", "jpeg"])
        if img and st.button("Suggest mood & style"):
            st.markdown(ask(BASE + " From the photo give a friendly guess of the person's mood, "
                "recovery/wellness tips, and fashion + photo style ideas. Be kind, no medical diagnosis.",
                "Analyse this photo.", image=img.getvalue(),
                mime=getattr(img, "type", None) or "image/png"))

elif page == "Soul Healer":
    st.info("A caring friend to talk to. Not a doctor. In India you can call Tele-MANAS 14416 any time.")
    chat_page(BASE + " You are a warm, non-judgemental friend helping with stress, loneliness and low mood. "
              "Listen first, give small gentle steps. If the user mentions self-harm, respond with care, "
              "urge them to contact a trusted person or Tele-MANAS 14416 / 112 now.", "h_soul")

elif page == "Project Manager":
    if need("diary"):
        topic = st.text_input("Job / course topic")
        if st.button("Get beginner → pro project ideas") and topic:
            st.markdown(ask(BASE, f"Give 5 software/hardware project ideas from beginner to pro for: {topic}"))
        t = st.text_input("My project name"); d = st.text_area("Description / tech used")
        if st.button("Save project") and t: add_item("project", t, d); st.success("Saved (used in resume)")
        for p in get_items("project"): st.write(f"**{p['title']}** – {p['body']}")

elif page == "Document Manager":
    if need("documents"):
        folder = Path("docs") / U["agent_id"]; folder.mkdir(exist_ok=True)
        f = st.file_uploader("Upload certificate / ID / marksheet")
        if f: (folder / Path(f.name).name).write_bytes(f.getvalue()); st.success("Saved")
        for p in folder.iterdir(): st.download_button(p.name, p.read_bytes(), p.name, key=p.name)

elif page == "Diary":
    if need("diary"):
        t = st.text_input("Title"); b = st.text_area("Today's story", height=150)
        if st.button("Save entry") and b: add_item("diary", t, b)
        for d in get_items("diary"): st.markdown(f"**{d['created']} – {d['title']}**\n\n{d['body']}")

elif page == "Alerts":
    if need("notifications"):
        t = st.text_input("Alert for (exam / interview / deadline)")
        d = st.date_input("Date"); tm = st.time_input("Time")
        if st.button("Set alert") and t: add_item("alert", t, f"{d} {tm.strftime('%H:%M')}")
        now = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
        for a in get_items("alert"):
            st.write(("🔔 DUE: " if a["body"] <= now else "⏰ ") + f"{a['title']} – {a['body']}")

elif page == "Study Mode":
    topic = st.text_input("Entrance exam topic"); mins = st.slider("Minutes", 5, 90, 25)
    st.caption("Phone-wide app blocking needs a native Android app. This is a focus timer.")
    if st.button("Start focus") and topic:
        box = st.empty()
        for s in range(mins * 60, 0, -1):
            box.metric(f"Studying {topic}", f"{s//60:02d}:{s%60:02d}"); time.sleep(1)
        st.balloons()

elif page == "My Map":
    place = st.text_input("Job place / college / any place")
    if place:
        q = place.replace(" ", "+")
        st.link_button("Open in Google Maps", f"https://www.google.com/maps/search/{q}")

elif page == "SOS Safety":
    sos = st.text_input("Emergency contact number", value=U.get("sos") or "")
    if st.button("Save contact"):
        with db() as c: c.execute("UPDATE users SET sos=? WHERE agent_id=?", (sos, U["agent_id"]))
        U["sos"] = sos
    st.markdown("### 🚨 Emergency")
    st.markdown("[📞 Call 112 (India)](tel:112)")
    if sos:
        body = f"SOS! I need help. - {U['name']}. Sent from BUILD UP."
        st.markdown(f"[💬 SMS my contact](sms:{sos}?body={body.replace(' ', '%20')})")
    if allowed("location"):
        st.link_button("📍 Share my live location (Google Maps)", "https://www.google.com/maps/search/?api=1&query=my+location")

elif page == "Complaint & Appreciation":
    c = st.text_area("Suggest a change or new feature")
    if st.button("Submit") and c:
        with db() as k:
            k.execute("INSERT INTO items(agent_id,kind,title,body,created) VALUES(?,?,?,?,?)",
                      (U["agent_id"], "complaint", "box", c, datetime.now(TZ).isoformat()))
        st.success("Thank you! Useful ideas get rewards 🎁")

elif page == "Settings":
    cur = json.loads(U["perms"])
    new = {k: st.checkbox(v, value=cur.get(k, False)) for k, v in PERMS.items()}
    if st.button("Save permissions"):
        with db() as c: c.execute("UPDATE users SET perms=? WHERE agent_id=?", (json.dumps(new), U["agent_id"]))
        U["perms"] = json.dumps(new); st.success("Updated")
