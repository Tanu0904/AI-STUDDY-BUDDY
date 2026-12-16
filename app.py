import os
import re
import time
import html
import streamlit as st

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*_args, **_kwargs):
        env_path = os.path.join(os.path.dirname(__file__), ".env")
        if os.path.exists(env_path):
            with open(env_path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        return True

from auth import (
    init_auth, register_user, authenticate_user, get_user_subjects,
    subject_key, save_attempt, get_attempts, update_password
)
from study_buddy import (
    StudyBuddy, documents, retrieve, retrieve_for_quiz,
    ask_llm, make_study_material, generate_mcq_quiz,
    fetch_youtube_transcript, generate_lecture_bundle,
    convert_lecture_text
)

load_dotenv()
init_auth()
st.set_page_config(
    page_title="Study Buddy | Live Class & Video Lecture AI",
    page_icon="🧸",
    layout="wide",
    initial_sidebar_state="expanded"
)

TEDDY_SVG = '<svg width="56" height="56" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="Study Buddy Teddy Bear"><circle cx="17" cy="18" r="9" fill="#C68642"/><circle cx="17" cy="18" r="5" fill="#F1C27D"/><circle cx="47" cy="18" r="9" fill="#C68642"/><circle cx="47" cy="18" r="5" fill="#F1C27D"/><circle cx="32" cy="34" r="20" fill="#D49553"/><ellipse cx="32" cy="39" rx="10" ry="8" fill="#F5D0A9"/><circle cx="24" cy="29" r="3" fill="#1E293B"/><circle cx="40" cy="29" r="3" fill="#1E293B"/><circle cx="25" cy="28" r="1" fill="#FFFFFF"/><circle cx="41" cy="28" r="1" fill="#FFFFFF"/><ellipse cx="32" cy="36" rx="3.8" ry="2.8" fill="#4A2C18"/><path d="M28.5 41C29.8 43 34.2 43 35.5 41" stroke="#4A2C18" stroke-width="2.2" stroke-linecap="round"/><circle cx="20" cy="36" r="2.8" fill="#F4978E" opacity="0.55"/><circle cx="44" cy="36" r="2.8" fill="#F4978E" opacity="0.55"/></svg>'

# ---------------------------- Design system ----------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
:root {
  --ink:#18233B; --muted:#69758C; --blue:#4263EB; --blue2:#6D83F5;
  --line:#E8ECF4; --surface:#FFFFFF; --canvas:#F5F7FC;
  --green:#159B72; --amber:#B7791F;
}
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp { background:var(--canvas); color:var(--ink); }
[data-testid="stHeader"] { background:rgba(245,247,252,.92); }
.block-container { max-width:1280px; padding-top:2.3rem; padding-bottom:3rem; }
h1,h2,h3 { font-family:'Manrope',sans-serif !important; color:var(--ink); letter-spacing:-.035em; }
h1 { font-weight:800 !important; }
p, label, .stMarkdown { color:var(--ink); }
[data-testid="stSidebar"] { background:#17181C; border-right:1px solid #2A2C34; }
[data-testid="stSidebar"] * { color:#F3F4F6 !important; }
[data-testid="stSidebar"] [data-testid="stRadio"] label { background:transparent; border-radius:10px; padding:8px 10px; }
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background:#252730; }
[data-testid="stSidebar"] [data-testid="stRadio"] input:checked + div { color:#FFFFFF !important; }
[data-testid="stSidebar"] hr { border-color:#2A2C34; }
[data-testid="stSidebar"] [data-testid="stButton"] button { background:#252730; color:#FFFFFF !important; border:1px solid #383B47; }
[data-testid="stSidebar"] [data-testid="stButton"] button:hover { background:#323540; border-color:#4B4F5E; color:#FFFFFF !important; }
.stButton > button, .stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button, button[kind="primary"] {
  border-radius:11px; min-height:2.7rem; font-weight:700;
  border:1px solid #4263EB; background:#4263EB; color:#FFFFFF !important;
  box-shadow:0 5px 14px rgba(66,99,235,.15);
}
.stButton > button *, .stDownloadButton > button *, div[data-testid="stFormSubmitButton"] > button *, button[kind="primary"] * {
  color:#FFFFFF !important;
}
.stButton > button:hover, .stDownloadButton > button:hover, div[data-testid="stFormSubmitButton"] > button:hover, button[kind="primary"]:hover {
  background:#3454D1; border-color:#3454D1; color:#FFFFFF !important;
}
.stButton > button:hover *, .stDownloadButton > button:hover *, div[data-testid="stFormSubmitButton"] > button:hover *, button[kind="primary"]:hover * {
  color:#FFFFFF !important;
}
div[data-baseweb="input"] input, div[data-baseweb="textarea"] textarea,
div[data-baseweb="select"] > div { border-radius:10px !important; }
[data-testid="stMetric"] { background:white; border:1px solid var(--line); border-radius:16px; padding:16px 18px; box-shadow:0 4px 16px rgba(22,34,66,.035); }
[data-testid="stMetricLabel"] { color:var(--muted) !important; font-weight:600; }
[data-testid="stMetricValue"] { color:var(--ink) !important; font-family:'Manrope',sans-serif; }
div[data-testid="stTabs"] button { font-weight:700; }
div[data-testid="stTabs"] button[aria-selected="true"] { color:var(--blue); }
div[data-testid="stExpander"] { background:white; border:1px solid var(--line); border-radius:12px; }
div[data-testid="stForm"] { background:white; border:1px solid var(--line); padding:18px; border-radius:16px; }
[data-testid="stFileUploader"] { background:#fff; border:1px dashed #B9C6E4; border-radius:14px; padding:8px; }
[data-testid="stAlert"] { border-radius:12px; }
[data-testid="stAlert"] p, [data-testid="stAlert"] div { color:inherit !important; }
.small-muted { color:#75819A; font-size:.88rem; }
.eyebrow { color:#4263EB; text-transform:uppercase; font-size:.74rem; font-weight:800; letter-spacing:.13em; }
.hero {
  background:linear-gradient(120deg,#18294D 0%,#2E4A91 58%,#526BE1 100%);
  color:white; border-radius:24px; padding:30px 34px; margin-bottom:22px;
  box-shadow:0 14px 34px rgba(32,55,115,.16);
}
.hero h1 { color:white !important; font-size:2.05rem !important; margin:.25rem 0 .45rem 0; }
.hero p { color:#DDE5FF !important; margin:0; max-width:720px; }
.hero .eyebrow { color:#C6D1FF; }
.panel {
  background:white; border:1px solid var(--line); border-radius:17px;
  padding:19px 21px; box-shadow:0 4px 16px rgba(22,34,66,.035); margin-bottom:12px;
}
.panel h3 { margin-top:0; font-size:1.06rem; }
.feature-icon { display:inline-flex; width:42px; height:42px; border-radius:13px;
  align-items:center; justify-content:center; background:#EEF2FF; font-size:1.3rem; }
.auth-wrap { max-width:980px; margin:3vh auto 0 auto; }
.auth-card { background:white; border:1px solid #E6EAF3; border-radius:24px; padding:28px; box-shadow:0 18px 50px rgba(26,42,83,.09); }
.auth-hero { min-height:450px; padding:38px; border-radius:24px;
  background:linear-gradient(145deg,#17264A,#2F4B93 65%,#667CEF); color:white;
  display:flex; flex-direction:column; justify-content:space-between; }
.auth-hero h1 { color:white !important; font-size:2.5rem !important; line-height:1.12; }
.auth-hero p { color:#E0E7FF !important; }
.auth-hero .eyebrow { color:#C6D1FF !important; }
.auth-chip { display:inline-block; border:1px solid rgba(255,255,255,.24); color:#F0F3FF;
  border-radius:999px; padding:7px 12px; margin:4px 5px 0 0; font-size:.8rem; }
div[data-testid="stRadio"] > div { gap:7px; }
hr { border-color:var(--line); }
.teddy-badge {
  display:inline-flex; align-items:center; gap:12px;
  background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.22);
  border-radius:18px; padding:10px 16px; margin-bottom:14px;
}
.buddy-banner {
  display:flex; align-items:center; gap:16px;
  background:linear-gradient(120deg,#FFF8EC 0%,#EEF2FF 100%);
  border:1px solid #E4D7C3; border-radius:18px; padding:16px 20px; margin-bottom:18px;
}
.flashcard-box {
  background:#FFFFFF; border:1px solid var(--line); border-left:5px solid #D49553;
  border-radius:14px; padding:14px 18px; margin-bottom:10px;
  box-shadow:0 4px 14px rgba(22,34,66,.04);
}
@media(max-width:800px) {
 .block-container { padding-left:1rem; padding-right:1rem; }
 .hero { padding:22px; }
 .auth-hero { min-height:280px; padding:25px; margin-bottom:16px; }
}
</style>
""", unsafe_allow_html=True)

@st.cache_resource
def get_engine():
    return StudyBuddy()

def safe_subject_key(username, display_subject):
    return subject_key(username, display_subject)

def page_header(kicker, title, subtitle=""):
    st.markdown(
        f'<div class="eyebrow">{html.escape(kicker)}</div><h1 style="margin:.15rem 0 .25rem 0">{html.escape(title)}</h1>'
        + (f'<p class="small-muted" style="margin-top:0">{html.escape(subtitle)}</p>' if subtitle else ""),
        unsafe_allow_html=True
    )

def login_screen():
    st.markdown('<div class="auth-wrap">', unsafe_allow_html=True)
    left, right = st.columns([1.05, .95], gap="large")
    with left:
        st.markdown(
            f'<div class="auth-hero"><div>'
            f'<div class="teddy-badge">{TEDDY_SVG}<div><div style="font-weight:800;font-size:1.15rem">Study Buddy</div><div style="font-size:.78rem;color:#DCE4FF">Your Teddy Bear AI Companion</div></div></div>'
            f'<div class="eyebrow">LIVE CLASS &amp; VIDEO LECTURE AI</div>'
            f'<h1>Study smarter.<br>Understand deeper.</h1>'
            f'<p>Turn live classes and video lectures into short notes, summaries, flashcards and quizzes with Study Buddy.</p>'
            f'</div><div>'
            f'<span class="auth-chip">📝 Short Notes</span>'
            f'<span class="auth-chip">📋 Summary</span>'
            f'<span class="auth-chip">🗂️ Flashcards</span>'
            f'<span class="auth-chip">🧠 Smart Quizzes</span>'
            f'<p style="font-size:.78rem;margin-top:22px;color:#D0DAFF">Built for focused, evidence-based learning.</p>'
            f'</div></div>',
            unsafe_allow_html=True
        )
    with right:
        st.markdown('<div class="auth-card">', unsafe_allow_html=True)
        st.markdown("### 🧸 Welcome to Study Buddy")
        st.markdown('<p class="small-muted">Sign in to continue to your learning workspace.</p>', unsafe_allow_html=True)
        login_tab, signup_tab = st.tabs(["Sign in", "Create account"])
        with login_tab:
            with st.form("login_form", clear_on_submit=False):
                username=st.text_input("Username", placeholder="Your username")
                password=st.text_input("Password", type="password", placeholder="Your password")
                submitted=st.form_submit_button("Sign in", type="primary", use_container_width=True)
            if submitted:
                ok, result=authenticate_user(username,password)
                if ok:
                    st.session_state["user"]=result
                    st.session_state["active_page"]="Dashboard"
                    st.rerun()
                else:
                    st.error(result)
        with signup_tab:
            with st.form("signup_form", clear_on_submit=True):
                display=st.text_input("Your name", placeholder="How should we address you?")
                new_username=st.text_input("Choose a username", placeholder="3–24 characters")
                new_password=st.text_input("Create password", type="password", placeholder="At least 8 characters")
                confirm=st.text_input("Confirm password", type="password")
                created=st.form_submit_button("Create my account", type="primary", use_container_width=True)
            if created:
                if new_password != confirm:
                    st.error("The passwords do not match.")
                else:
                    ok,result=register_user(new_username,display,new_password)
                    if ok:
                        st.session_state["user"]=result
                        st.session_state["active_page"]="Dashboard"
                        st.success("Account created. Your workspace is ready.")
                        st.rerun()
                    else:
                        st.error(result)
        st.markdown('<p class="small-muted" style="font-size:.76rem;margin-top:18px">Local prototype account · Passwords are stored as salted PBKDF2 hashes.</p>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

if "user" not in st.session_state:
    login_screen()
    st.stop()

user=st.session_state["user"]
username=user["username"]
display_name=user["display_name"]
engine=get_engine()
user_subjects=get_user_subjects(username)

# ---------------------------- Sidebar navigation ----------------------------
with st.sidebar:
    st.markdown(f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:4px">{TEDDY_SVG}<div><div style="font-size:1.25rem;font-weight:800;line-height:1.1">Study Buddy</div><div style="font-size:.72rem;color:#9CA3AF!important">LIVE &amp; VIDEO LECTURE AI</div></div></div>',unsafe_allow_html=True)
    st.divider()
    st.markdown(f"**{html.escape(display_name)}**")
    st.markdown(f'<span style="color:#9CA3AF!important;font-size:.78rem">@{html.escape(username)}</span>',unsafe_allow_html=True)
    st.divider()
    pages=["Dashboard","🧸 Study Buddy","My Library","AI Tutor","Smart Quiz","Flashcards","My Progress","Account"]
    current_page=st.session_state.get("active_page","Dashboard")
    page_idx=pages.index(current_page) if current_page in pages else 0
    active=st.radio("NAVIGATION",pages,index=page_idx,label_visibility="visible")
    st.session_state["active_page"]=active
    st.divider()
    st.markdown('<div style="font-size:.78rem;color:#9CA3AF!important;margin-bottom:6px">AI STATUS</div>',unsafe_allow_html=True)
    if os.getenv("GEMINI_API_KEY","").strip():
        st.markdown('<div style="display:flex;align-items:center;gap:8px;background:rgba(16,185,129,0.16);border:1px solid rgba(52,211,153,0.45);border-radius:10px;padding:9px 12px;margin-bottom:8px"><span style="width:9px;height:9px;border-radius:50%;background:#34D399;display:inline-block;flex-shrink:0"></span><span style="color:#ECFDF5!important;font-weight:600;font-size:.88rem">Gemini connected</span></div>',unsafe_allow_html=True)
    else:
        st.markdown('<div style="display:flex;align-items:center;gap:8px;background:rgba(245,158,11,0.16);border:1px solid rgba(251,191,36,0.45);border-radius:10px;padding:9px 12px;margin-bottom:8px"><span style="width:9px;height:9px;border-radius:50%;background:#FBBF24;display:inline-block;flex-shrink:0"></span><span style="color:#FEF3C7!important;font-weight:600;font-size:.88rem">Local mode (add Gemini key)</span></div>',unsafe_allow_html=True)
    st.caption("Your indexed notes are stored in the local workspace.")
    if st.button("↪  Sign out",use_container_width=True):
        for key in ["user","active_page","generated_quiz","quiz_submitted","quiz_answers","answer","cards_result","lecture_bundle","lecture_quiz_submitted","lecture_quiz_answers"]:
            st.session_state.pop(key,None)
        st.rerun()

# ---------------------------- Shared helpers ----------------------------
def subject_picker(label="Choose a subject", key="subject_picker"):
    choices=get_user_subjects(username)
    if not choices:
        st.info("Your library is empty. Upload a PDF or TXT file in **My Library** to get started.")
        return None
    current=st.session_state.get(key)
    idx=choices.index(current) if current in choices else 0
    return st.selectbox(label,choices,index=idx,key=key)

def user_docs(subject_name):
    return documents(safe_subject_key(username,subject_name))

def show_sources(passages):
    for i,p in enumerate(passages,1):
        with st.expander(f"{i}. {p['filename']} · page {p['page']} · relevance {p.get('score',0):.3f}"):
            st.write(p["text"])

# ---------------------------- Dashboard ----------------------------
if active=="Dashboard":
    docs_all=[]
    for s in user_subjects:
        docs_all.extend(user_docs(s))
    total_docs=len(docs_all)
    total_chunks=sum(d.get("chunks",0) for d in docs_all)
    attempts=get_attempts(username)
    avg_score=(sum((a["score"]/a["total"])*100 for a in attempts if a["total"])/len([a for a in attempts if a["total"]]) if attempts else 0)
    st.markdown(
        f'<div class="hero">'
        f'<div style="display:flex;align-items:center;gap:14px;margin-bottom:8px">{TEDDY_SVG}'
        f'<div><div class="eyebrow">🧸 STUDY BUDDY WORKSPACE</div>'
        f'<h1 style="margin:0">Good to see you, {html.escape(display_name.split()[0])} 👋</h1></div></div>'
        f'<p>Your teddy bear Study Buddy is ready! Drop in a live class or video lecture to generate short notes, summaries, flashcards, and quizzes.</p>'
        f'</div>',
        unsafe_allow_html=True
    )
    m1,m2,m3,m4=st.columns(4)
    m1.metric("Subjects",len(user_subjects))
    m2.metric("Documents",total_docs)
    m3.metric("Indexed passages",total_chunks)
    m4.metric("Average quiz score",f"{avg_score:.0f}%" if attempts else "—")
    st.write("")
    left,right=st.columns([1.15,.85],gap="large")
    with left:
        st.markdown("### Continue learning")
        features=[
            ("🧸","Study Buddy (Live & Video)","Generate short notes, summary, flashcards & quiz from any live class or video lecture.","🧸 Study Buddy"),
            ("📚","My Library","Upload notes and organize them by subject.","My Library"),
            ("💬","AI Tutor","Ask questions grounded in your own material.","AI Tutor"),
            ("🧠","Smart Quiz","Practise with conceptual and scenario-based MCQs.","Smart Quiz"),
            ("🗂️","Flashcards","Turn your notes into active-recall cards.","Flashcards")
        ]
        for icon,title,desc,target in features:
            c1,c2=st.columns([.12,.88])
            with c1: st.markdown(f'<div class="feature-icon">{icon}</div>',unsafe_allow_html=True)
            with c2:
                st.markdown(f"**{title}**  \n<span class='small-muted'>{desc}</span>",unsafe_allow_html=True)
                if st.button(f"Open {title} →",key=f"dash_{target}"):
                    st.session_state["active_page"]=target
                    st.rerun()
            st.write("")
    with right:
        st.markdown("### Recent quiz activity")
        if attempts:
            for a in attempts[:5]:
                pct=100*a["score"]/a["total"] if a["total"] else 0
                st.markdown(
                    f'<div class="panel"><b>{html.escape(a["quiz_title"])}</b><br>'
                    f'<span class="small-muted">{html.escape(a["subject"])} · {html.escape(a["created_at"])}</span>'
                    f'<div style="margin-top:8px;font-weight:700;color:#4263EB">{a["score"]}/{a["total"]} · {pct:.0f}%</div></div>',
                    unsafe_allow_html=True
                )
        else:
            st.markdown('<div class="panel"><h3>No quiz attempts yet</h3><p class="small-muted">Your completed quizzes and scores will appear here.</p></div>',unsafe_allow_html=True)
    st.markdown("### Your subjects")
    if user_subjects:
        cols=st.columns(min(3,len(user_subjects)))
        for i,s in enumerate(user_subjects):
            with cols[i%len(cols)]:
                d=user_docs(s)
                st.markdown(f'<div class="panel"><div class="eyebrow">SUBJECT</div><h3>{html.escape(s)}</h3><p class="small-muted">{len(d)} document(s) · {sum(x["chunks"] for x in d)} passages</p></div>',unsafe_allow_html=True)
    else:
        st.info("Start by adding your first subject and lecture notes in My Library.")

# ---------------------------- Study Buddy (Live & Video) ----------------------------
elif active=="🧸 Study Buddy":
    page_header("🧸 TEDDY BEAR COMPANION","Study Buddy — Live Class & Video Lecture Studio","Turn any live class or video lecture into short notes, summary, flashcards, and an interactive quiz.")
    st.markdown(
        f'<div class="buddy-banner">{TEDDY_SVG}'
        f'<div><div style="font-weight:800;font-size:1.05rem;color:#18233B">Hi! I\'m Study Buddy 🧸</div>'
        f'<div class="small-muted">Paste your live class notes, enter a YouTube lecture link, or upload a lecture file (.pdf, .txt, .srt, .vtt) and I\'ll generate your complete study pack!</div></div>'
        f'</div>',
        unsafe_allow_html=True
    )

    source_mode=st.radio(
        "How would you like to share your lecture?",
        ["🎙️ Paste Live Class / Lecture Text","📺 Video Lecture Link (YouTube)","📄 Upload Lecture File (PDF / TXT / SRT / VTT)"],
        horizontal=True,
        key="buddy_source_mode"
    )

    c_title,c_subj=st.columns([1.1,.9])
    with c_title:
        lecture_title=st.text_input("Lecture / Class title",value="Live Class Lecture",placeholder="e.g. Neural Networks — Lecture 3",key="buddy_lecture_title")
    with c_subj:
        save_subject=st.text_input("Subject (optional, to save in My Library)",placeholder="e.g. Machine Learning",key="buddy_save_subject")

    if "pending_lecture_text" in st.session_state:
        pending_txt=st.session_state.pop("pending_lecture_text")
        st.session_state["buddy_lecture_text"]=pending_txt
        st.session_state["buddy_yt_text"]=pending_txt
        st.session_state["buddy_file_text"]=pending_txt
        st.session_state["buddy_paste_text"]=pending_txt

    lecture_text=st.session_state.get("buddy_lecture_text","")
    if source_mode=="📺 Video Lecture Link (YouTube)":
        yt_col1,yt_col2=st.columns([1.6,.4])
        with yt_col1:
            yt_url=st.text_input("YouTube lecture URL",placeholder="https://www.youtube.com/watch?v=...",key="buddy_yt_url")
        with yt_col2:
            st.write("")
            if st.button("Fetch Transcript",use_container_width=True):
                transcript,err=fetch_youtube_transcript(yt_url)
                if transcript:
                    st.session_state["buddy_lecture_text"]=transcript
                    st.session_state["buddy_yt_text"]=transcript
                    lecture_text=transcript
                    st.success("Transcript loaded! Review or click Generate below.")
                else:
                    st.warning(err)
        lecture_text=st.text_area("Lecture transcript / captions",value=lecture_text,height=190,placeholder="Fetched transcript appears here — or paste the video transcript/captions directly.",key="buddy_yt_text")
    elif source_mode=="📄 Upload Lecture File (PDF / TXT / SRT / VTT)":
        up=st.file_uploader("Upload lecture slides, notes, or subtitle transcript",type=["pdf","txt","srt","vtt"],key="buddy_lecture_file")
        if up is not None:
            try:
                pages=engine.extract(up.name,up.getvalue())
                extracted="\n\n".join(txt for _,txt in pages if txt.strip())
                st.session_state["buddy_lecture_text"]=extracted
                st.session_state["buddy_file_text"]=extracted
                lecture_text=extracted
                st.success(f"Loaded {up.name} ({len(extracted.split())} words).")
            except Exception as exc:
                st.error(f"Could not read file: {exc}")
        lecture_text=st.text_area("Extracted lecture text (editable)",value=lecture_text,height=170,key="buddy_file_text")
    else:
        lecture_text=st.text_area("Paste live class notes or lecture transcript",value=lecture_text,height=200,placeholder="Paste what the teacher explained in class, live captions, or your rough lecture notes...",key="buddy_paste_text")

    st.session_state["buddy_lecture_text"]=lecture_text

    lt1,lt2,lt3=st.columns([1,1,1.6])
    with lt1:
        if st.button("🔄  Convert to Hinglish",use_container_width=True,help="Convert Hindi/mixed transcript into easy Roman-script Hinglish"):
            with st.spinner("Converting lecture text to Hinglish..."):
                conv,cerr=convert_lecture_text(lecture_text,"Hinglish")
                if conv:
                    st.session_state["pending_lecture_text"]=conv
                    st.rerun()
                else:
                    st.warning(cerr)
    with lt2:
        if st.button("🌐  Translate to English",use_container_width=True,help="Translate lecture transcript into clear English"):
            with st.spinner("Translating lecture text to English..."):
                conv,cerr=convert_lecture_text(lecture_text,"English")
                if conv:
                    st.session_state["pending_lecture_text"]=conv
                    st.rerun()
                else:
                    st.warning(cerr)
    with lt3:
        st.caption("Tip: Convert your transcript to Hinglish or English first, or choose your output language below.")

    o1,o2,o3,o4,o5=st.columns([.9,.9,.9,.95,1.15])
    with o1:
        num_cards=st.slider("Flashcards",3,12,6,key="buddy_num_cards")
    with o2:
        num_qs=st.slider("Quiz questions",3,10,5,key="buddy_num_qs")
    with o3:
        diff=st.selectbox("Quiz difficulty",["Mixed","Easy","Medium","Hard"],key="buddy_diff")
    with o4:
        out_lang=st.selectbox("Output language",["English","Hinglish","Same as lecture"],key="buddy_out_lang")
    with o5:
        st.write("")
        save_to_lib=st.checkbox("Save to My Library",value=bool(save_subject.strip()),key="buddy_save_lib")

    if st.button("🧸  Generate Short Notes, Summary, Flashcards & Quiz",type="primary",use_container_width=True):
        if not lecture_text.strip():
            st.warning("Please paste your live class text, fetch a video transcript, or upload a lecture file first.")
        else:
            with st.spinner("🧸 Study Buddy is creating your simplified short notes, summary, flashcards, and quiz..."):
                bundle,warn=generate_lecture_bundle(lecture_text,lecture_title,num_cards,num_qs,diff,out_lang)
                if bundle:
                    st.session_state["lecture_bundle"]=bundle
                    st.session_state["lecture_bundle_warn"]=warn
                    st.session_state["lecture_quiz_submitted"]=False
                    st.session_state["lecture_quiz_answers"]={}
                    if save_to_lib and save_subject.strip():
                        try:
                            fname=f"{re.sub(r'[^A-Za-z0-9_.-]+','_',lecture_title.strip() or 'lecture')}.txt"
                            engine.ingest(fname,lecture_text.encode("utf-8"),safe_subject_key(username,save_subject.strip()))
                            st.toast(f"Saved to My Library under {save_subject.strip()}")
                        except Exception as exc:
                            st.warning(f"Generated study pack, but could not save to library: {exc}")
                else:
                    st.error(warn or "Could not generate study pack.")

    bundle=st.session_state.get("lecture_bundle")
    if bundle:
        if st.session_state.get("lecture_bundle_warn"):
            st.info(st.session_state["lecture_bundle_warn"])
        t_notes,t_sum,t_cards,t_quiz=st.tabs(["📝 Short Notes","📋 Summary","🗂️ Flashcards","🧠 Quiz"])
        with t_notes:
            with st.container(border=True):
                st.markdown(bundle["short_notes"])
            st.download_button(
                "⬇ Download Short Notes (.md)",
                data=bundle["short_notes"],
                file_name=f"{re.sub(r'[^A-Za-z0-9_-]+','_',bundle['title'])}_short_notes.md",
                mime="text/markdown"
            )
        with t_sum:
            st.markdown(f"### {html.escape(bundle['title'])} — Summary")
            st.markdown(f'<div class="panel">{html.escape(bundle["summary"])}</div>',unsafe_allow_html=True)
            if bundle.get("key_takeaways"):
                st.markdown("#### Key Takeaways")
                for tk in bundle["key_takeaways"]:
                    st.markdown(f"- {tk}")
        with t_cards:
            st.markdown(f"### Active-Recall Flashcards ({len(bundle['flashcards'])})")
            for idx,card in enumerate(bundle["flashcards"],1):
                st.markdown(f'<div class="flashcard-box"><div class="eyebrow">{html.escape(str(card.get("tag",f"Card {idx}")))}</div><b>Q{idx}: {html.escape(card["question"])}</b></div>',unsafe_allow_html=True)
                with st.expander(f"Reveal answer for Card {idx}"):
                    st.write(card["answer"])
        with t_quiz:
            qdata=bundle["quiz"]
            st.markdown(f"### {qdata.get('title','Study Buddy Quiz')}")
            with st.form("buddy_lecture_quiz_form"):
                lchosen={}
                for i,item in enumerate(qdata["questions"],1):
                    st.markdown(f"**Q{i}. {item['question']}**")
                    st.caption(item.get("skill","Comprehension"))
                    labels=[f"{ltr}. {item['options'][ltr]}" for ltr in ["A","B","C","D"]]
                    sel=st.radio(f"Lecture Answer {i}",labels,index=None,key=f"buddy_q_{i}",label_visibility="collapsed")
                    lchosen[i]=sel[:1] if sel else None
                    st.divider()
                lsub=st.form_submit_button("Submit Quiz & Check Score",type="primary")
            if lsub:
                total_q=len(qdata["questions"])
                lscore=sum(1 for i,item in enumerate(qdata["questions"],1) if lchosen.get(i)==item["correct_answer"])
                st.session_state["lecture_quiz_answers"]=lchosen
                st.session_state["lecture_quiz_score"]=lscore
                st.session_state["lecture_quiz_submitted"]=True
                save_attempt(username,save_subject.strip() or "Live & Video Lectures",qdata.get("title","Study Buddy Quiz"),lscore,total_q)
            if st.session_state.get("lecture_quiz_submitted"):
                lscore=st.session_state.get("lecture_quiz_score",0)
                ltotal=len(qdata["questions"])
                pct=(lscore/ltotal*100) if ltotal else 0
                st.success(f"🧸 Study Buddy Score: {lscore}/{ltotal} ({pct:.0f}%)")
                for i,item in enumerate(qdata["questions"],1):
                    sel=st.session_state.get("lecture_quiz_answers",{}).get(i)
                    corr=item["correct_answer"]
                    st.markdown(f"**Q{i} · {'✅ Correct' if sel==corr else '❌ Review'}**")
                    if sel!=corr:
                        st.write(f"Your answer: {sel or 'Not answered'} · Correct: {corr}. {item['options'].get(corr,'')}")
                    st.write(item.get("explanation",""))

# ---------------------------- Library ----------------------------
elif active=="My Library":
    page_header("YOUR MATERIALS","My Library","Keep your lecture PDFs and notes organized by subject.")
    with st.container(border=True):
        st.markdown("### Add study material")
        col1,col2=st.columns([.7,1.3])
        with col1:
            subject_new=st.text_input("Subject name",placeholder="e.g. Universal Human Values",key="library_subject")
        with col2:
            uploads=st.file_uploader("Select PDF, TXT, SRT, or VTT files",type=["pdf","txt","srt","vtt"],accept_multiple_files=True,key="library_uploads")
        if st.button("＋  Index selected files",type="primary"):
            if not subject_new.strip():
                st.error("Enter a subject name.")
            elif not uploads:
                st.warning("Choose at least one file.")
            else:
                key=safe_subject_key(username,subject_new.strip())
                progress=st.progress(0)
                completed=0
                for i,f in enumerate(uploads):
                    try:
                        n=engine.ingest(f.name,f.getvalue(),key)
                        completed+=1
                        st.write(f"✓ {f.name}: {n} new passages indexed.")
                    except Exception as exc:
                        st.error(f"{f.name}: {exc}")
                    progress.progress((i+1)/len(uploads))
                if completed:
                    st.success(f"Indexed {completed} file(s) under {subject_new.strip()}.")
                    st.rerun()
    st.markdown("### Your document collection")
    if user_subjects:
        for s in user_subjects:
            ds=user_docs(s)
            with st.expander(f"📁 {s}  ·  {len(ds)} document(s)",expanded=True):
                for d in ds:
                    st.markdown(f"**📄 {html.escape(d['filename'])}**  \n<span class='small-muted'>{d['chunks']} passages indexed</span>",unsafe_allow_html=True)
    else:
        st.info("No study materials yet. Upload your first PDF or TXT above.")

# ---------------------------- AI Tutor ----------------------------
elif active=="AI Tutor":
    page_header("ASK YOUR NOTES","AI Tutor","Get explanations grounded in your uploaded study materials, with source pages.")
    subject=subject_picker("Study subject","tutor_subject")
    if subject:
        st.markdown(f'<div class="panel"><b>Current workspace:</b> {html.escape(subject)} <span class="small-muted">· Document-grounded answers</span></div>',unsafe_allow_html=True)
        question=st.text_area("What would you like to understand?",placeholder="e.g. Explain the meaning of harmony in the family with an example.",height=110)
        a,b=st.columns([1,1])
        with a: topk=st.slider("Evidence passages",1,8,4,key="tutor_topk")
        with b: threshold=st.slider("Minimum relevance",0.0,.8,.15,.05,key="tutor_threshold")
        if st.button("✨  Ask Study Buddy",type="primary"):
            if not question.strip():
                st.warning("Enter a question.")
            else:
                with st.spinner("Searching your notes and preparing an explanation..."):
                    t0=time.perf_counter()
                    passages=retrieve(engine,safe_subject_key(username,subject),question,topk,threshold)
                    elapsed=time.perf_counter()-t0
                    if not passages:
                        st.warning("I couldn't find supporting material in this subject. Try rephrasing or check the uploaded notes.")
                    else:
                        answer,mode=ask_llm(question,passages)
                        st.markdown("### Study Buddy's answer")
                        st.markdown(answer)
                        st.caption("AI-generated from retrieved passages." if mode=="llm" else "Extractive fallback: configure Gemini to receive generated explanations.")
                        st.caption(f"Retrieved {len(passages)} passages in {elapsed:.2f}s.")
                        st.markdown("### Sources")
                        show_sources(passages)

# ---------------------------- Smart Quiz ----------------------------
elif active=="Smart Quiz":
    page_header("PRACTISE & IMPROVE","Smart Quiz","Build an exam-style quiz from your own notes and review your performance.")
    subject=subject_picker("Quiz subject","quiz_subject_picker")
    if subject:
        q1,q2,q3=st.columns([1.2,.8,1])
        with q1: topic=st.text_input("Topic (optional)",placeholder="Leave blank to cover the full subject",key="quiz_topic")
        with q2: count=st.selectbox("Questions",[5,10,15],key="quiz_count")
        with q3: difficulty=st.selectbox("Difficulty",["Mixed","Easy","Medium","Hard"],key="quiz_difficulty")
        style=st.selectbox("Question style",["Mixed","Conceptual","Application / scenario"],key="quiz_style")
        st.markdown('<div class="panel"><b>Quiz design</b><p class="small-muted">Questions are generated from retrieved notes, with four options, one correct answer, explanations and source references.</p></div>',unsafe_allow_html=True)
        if not os.getenv("GEMINI_API_KEY","").strip():
            st.warning("Add your Gemini API key to .env to generate conceptual AI quizzes.")
        if st.button("⚡  Generate my quiz",type="primary"):
            with st.spinner("Reading your notes and creating questions..."):
                passages=retrieve_for_quiz(engine,safe_subject_key(username,subject),topic,limit=30)
                if not passages:
                    st.error("No indexed passages found. Add the relevant notes in My Library.")
                else:
                    quiz_data,error=generate_mcq_quiz(topic or subject,passages,count,difficulty,style)
                    if error:
                        st.error(error)
                    else:
                        st.session_state["generated_quiz"]=quiz_data
                        st.session_state["quiz_sources"]=passages
                        st.session_state["quiz_owner"]=username
                        st.session_state["quiz_subject_name"]=subject
                        st.session_state["quiz_submitted"]=False
                        st.session_state["quiz_answers"]={}
        quiz_data=st.session_state.get("generated_quiz")
        if quiz_data and st.session_state.get("quiz_owner")==username and st.session_state.get("quiz_subject_name")==subject:
            st.markdown(f"### {quiz_data.get('title','Your practice quiz')}")
            st.caption(f"{len(quiz_data['questions'])} questions · {difficulty} · {style}")
            with st.form("premium_quiz_form"):
                chosen={}
                for i,item in enumerate(quiz_data["questions"],1):
                    st.markdown(f"**Question {i} of {len(quiz_data['questions'])}**")
                    st.markdown(f"#### {item['question']}")
                    st.caption(item.get("skill","Understanding"))
                    labels=[f"{letter}. {item['options'][letter]}" for letter in ["A","B","C","D"]]
                    selected=st.radio(f"Answer {i}",labels,index=None,key=f"premium_answer_{i}",label_visibility="collapsed")
                    chosen[i]=selected[:1] if selected else None
                    st.divider()
                submitted=st.form_submit_button("Submit answers & see result",type="primary")
            if submitted:
                score=sum(1 for i,item in enumerate(quiz_data["questions"],1) if chosen.get(i)==item["correct_answer"])
                st.session_state["quiz_answers"]=chosen
                st.session_state["quiz_score"]=score
                st.session_state["quiz_submitted"]=True
                save_attempt(username,subject,quiz_data.get("title","Study quiz"),score,len(quiz_data["questions"]))
            if st.session_state.get("quiz_submitted"):
                score=st.session_state.get("quiz_score",0); total=len(quiz_data["questions"])
                pct=(score/total*100) if total else 0
                st.success(f"Your score: {score}/{total} · {pct:.0f}%")
                for i,item in enumerate(quiz_data["questions"],1):
                    selected=st.session_state["quiz_answers"].get(i); correct=item["correct_answer"]
                    st.markdown(f"**Q{i} · {'Correct' if selected==correct else 'Review this answer'}**")
                    if selected!=correct:
                        st.write(f"Your answer: {selected or 'Not answered'} · Correct answer: {correct}. {item['options'].get(correct,'')}")
                    st.write(item["explanation"])
                    st.caption("Sources: "+", ".join(item.get("source_ids",[])))
                    with st.expander("View supporting note passages"):
                        for source_id in item.get("source_ids",[]):
                            match=re.fullmatch(r"S(\d+)",str(source_id))
                            if match:
                                idx=int(match.group(1))-1
                                passages=st.session_state.get("quiz_sources",[])
                                if 0<=idx<len(passages):
                                    p=passages[idx]
                                    st.write(f"{p['filename']} · page {p['page']}")
                                    st.write(p["text"])
                if st.button("Create another quiz"):
                    for k in ["generated_quiz","quiz_submitted","quiz_answers"]:
                        st.session_state.pop(k,None)
                    st.rerun()

# ---------------------------- Flashcards ----------------------------
elif active=="Flashcards":
    page_header("ACTIVE RECALL","Flashcards","Turn important ideas from your lecture notes into revision prompts.")
    subject=subject_picker("Flashcard subject","flash_subject")
    if subject:
        topic=st.text_input("Topic (optional)",placeholder="e.g. Values in human relationships",key="flash_topic")
        count=st.slider("Number of cards",3,15,6,key="flash_count")
        if st.button("🗂️  Create flashcards",type="primary"):
            with st.spinner("Preparing revision cards from your notes..."):
                passages=retrieve_for_quiz(engine,safe_subject_key(username,subject),topic,limit=24)
                if not passages:
                    st.warning("No indexed passages found for this subject.")
                else:
                    result,mode=make_study_material("flashcards",topic or subject,passages,count)
                    st.session_state["cards_result"]=result
                    st.session_state["cards_mode"]=mode
                    st.session_state["cards_subject"]=subject
        if st.session_state.get("cards_result") and st.session_state.get("cards_subject")==subject:
            st.markdown(st.session_state["cards_result"])
            st.caption("AI-generated from retrieved notes." if st.session_state["cards_mode"]!="fallback" else "Extractive fallback; verify cards against your notes.")

# ---------------------------- Progress ----------------------------
elif active=="My Progress":
    page_header("YOUR LEARNING JOURNEY","My Progress","Review your completed quizzes and track your practice over time.")
    attempts=get_attempts(username)
    if attempts:
        valid_attempts=[a for a in attempts if a["total"]]
        avg=(sum((a["score"]/a["total"])*100 for a in valid_attempts)/len(valid_attempts)) if valid_attempts else 0
        total_q=sum(a["total"] for a in attempts)
        total_correct=sum(a["score"] for a in attempts)
        c1,c2,c3=st.columns(3)
        c1.metric("Quizzes completed",len(attempts))
        c2.metric("Average score",f"{avg:.1f}%")
        c3.metric("Questions answered",total_q)
        st.markdown("### Recent attempts")
        st.dataframe([{
            "Subject":a["subject"],"Quiz":a["quiz_title"],"Score":f"{a['score']}/{a['total']}",
            "Percentage":f"{(100*a['score']/a['total']) if a['total'] else 0:.0f}%","Completed":a["created_at"]
        } for a in attempts],use_container_width=True,hide_index=True)
    else:
        st.markdown('<div class="panel"><h3>Your progress starts here</h3><p class="small-muted">Complete a Smart Quiz and your scores will be recorded here.</p></div>',unsafe_allow_html=True)

# ---------------------------- Account ----------------------------
elif active=="Account":
    page_header("PROFILE SETTINGS","Account","Manage your profile and sign-in credentials.")
    st.markdown(f'<div class="panel"><div class="eyebrow">SIGNED IN AS</div><h2>{html.escape(display_name)}</h2><p class="small-muted">@{html.escape(username)}</p></div>',unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown("### Change password")
        with st.form("password_form"):
            current=st.text_input("Current password",type="password")
            new=st.text_input("New password",type="password")
            confirm=st.text_input("Confirm new password",type="password")
            change=st.form_submit_button("Update password",type="primary")
        if change:
            if new!=confirm:
                st.error("New passwords do not match.")
            else:
                ok,msg=update_password(username,current,new)
                st.success(msg) if ok else st.error(msg)
    st.info("This is a local academic prototype. Account records and indexed documents are stored on this computer. Do not use a reused or sensitive password.")

st.markdown("<br><hr><div class='small-muted' style='text-align:center'>🧸 Study Buddy · Learn from live classes, video lectures & your own notes · Verify important AI-generated content against original sources.</div>",unsafe_allow_html=True)
